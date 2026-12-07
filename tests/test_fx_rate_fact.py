import io
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

import psycopg

from banking_dw.cli import main
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.fx_rate import FxRateLoadError, load_fx_rates
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def observation(day="2025-01-06", code="USD", kind="MID", rate="35.1234567891",
                published="2025-01-06T12:30:00+03:00"):
    # Emit a JSON number directly to keep all decimal digits through ingestion.
    return (f'{{"rate_date":"{day}","currency_code":"{code}","rate_type_code":"{kind}",'
            f'"rate_to_try":{rate},"source_published_at":"{published}"}}\n').encode()


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class FxRateFactIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.source = "SYN-FX-" + uuid4().hex

    def snapshot(self, content, *, dataset="src_fx_rate", revision=1, stage=True):
        result = ingest_snapshot(self.conn, source=self.source, dataset=dataset, extract_date=date(2025, 1, 6),
                                 revision=revision, content=content, allowed_datasets={dataset})
        snapshot = result["snapshot_id"]
        if stage:
            stage_snapshot(self.conn, snapshot, META)
        return snapshot

    def currencies(self):
        content = b'{"currency_code":"USD","iso_numeric_code":"840"}\n' \
                  b'{"currency_code":"TRY","iso_numeric_code":"949"}\n'
        load_currency(self.conn, self.snapshot(content, dataset="src_currency"), META)

    def audit(self, snapshot):
        return self.conn.execute("SELECT matched_count, inserted_count FROM audit.fx_rate_fact_load "
                                 "WHERE snapshot_id=%s", (snapshot,)).fetchone()

    def cli(self, snapshot):
        stdout, stderr = io.StringIO(), io.StringIO()
        args = ["banking_dw", "--root", str(ROOT), "load-fx-rates", "--test-db", "--snapshot-id", str(snapshot)]
        with patch("sys.argv", args), redirect_stdout(stdout), redirect_stderr(stderr):
            code = main()
        self.assertEqual(code, 0, stderr.getvalue())
        return json.loads(stdout.getvalue())

    def test_cli_concurrent_load_and_replay_preserve_first_lineage(self):
        self.currencies()
        kind = "SYN_" + uuid4().hex
        content = observation(kind=kind)
        first = self.snapshot(content)
        duplicate = self.snapshot(content, revision=2)
        cli_snapshot = self.snapshot(observation(kind="SYN_" + uuid4().hex), revision=3)
        cli_load = self.cli(cli_snapshot)
        self.assertEqual((cli_load["status"], cli_load["matched"], cli_load["inserted"]), ("LOADED", 1, 1))

        def run():
            with psycopg.connect(self.dsn, autocommit=True) as conn:
                return load_fx_rates(conn, first)

        with ThreadPoolExecutor(max_workers=2) as pool:
            with self.conn.transaction():
                self.conn.execute("SELECT pg_advisory_xact_lock(610316)")
                futures = [pool.submit(run) for _ in range(2)]
                deadline = monotonic() + 10
                while monotonic() < deadline:
                    waiting = self.conn.execute("""
                        SELECT count(*) FROM pg_locks
                        WHERE locktype='advisory' AND classid=0 AND objid=610316 AND objsubid=1 AND NOT granted
                    """).fetchone()[0]
                    if waiting >= 2:
                        break
                    sleep(0.05)
                else:
                    self.fail("Both workers must wait for the same FX publication lock")
            results = [future.result(timeout=10) for future in futures]
        self.assertCountEqual([(r["status"], r["matched"], r["inserted"]) for r in results],
                              [("LOADED", 1, 1), ("REPLAYED", 1, 0)])
        before = self.conn.execute("SELECT * FROM dw.fact_fx_rate_daily WHERE rate_type_code=%s", (kind,)).fetchone()
        lineage = self.conn.execute("SELECT load_batch_id::text, source_record_no FROM dw.fact_fx_rate_daily "
                                    "WHERE rate_type_code=%s", (kind,)).fetchone()
        self.assertEqual(lineage, (first, 1))
        for snapshot, status in ((first, "REPLAYED"), (duplicate, "LOADED")):
            result = self.cli(snapshot)
            self.assertEqual((result["status"], result["matched"], result["inserted"]), (status, 1, 0))
        after = self.conn.execute("SELECT * FROM dw.fact_fx_rate_daily WHERE rate_type_code=%s", (kind,)).fetchone()
        self.assertEqual(before, after)
        self.assertEqual((self.audit(first), self.audit(duplicate)), ((1, 1), (1, 0)))

    def test_exact_amounts_dimension_keys_and_fallback_eligibility(self):
        with self.conn.transaction(force_rollback=True):
            self.currencies()
            snapshot = self.snapshot(observation() + observation(day="2025-01-04") +
                                     observation(code="TRY", rate="1") + observation(kind="SELL"))
            result = load_fx_rates(self.conn, snapshot)
            self.assertEqual((result["matched"], result["inserted"]), (4, 4))
            rows = self.conn.execute("""
                SELECT f.rate_date_key, c.currency_code, f.rate_type_code, f.rate_to_try,
                       f.is_fallback_eligible, f.publication_timestamp, f.source_record_no
                FROM dw.fact_fx_rate_daily f JOIN dw.dim_currency c USING (currency_key)
                WHERE f.load_batch_id=%s ORDER BY f.source_record_no
            """, (snapshot,)).fetchall()
            published = datetime(2025, 1, 6, 9, 30, tzinfo=timezone.utc)
            rate = Decimal("35.1234567891")
            self.assertEqual(rows, [(20250106, "USD", "MID", rate, True, published, 1),
                                    (20250104, "USD", "MID", rate, False, published, 2),
                                    (20250106, "TRY", "MID", Decimal("1.0000000000"), True, published, 3),
                                    (20250106, "USD", "SELL", rate, False, published, 4)])

    def test_rejections_leave_no_new_fact_or_load_audit(self):
        with self.conn.transaction(force_rollback=True):
            self.currencies()
            good = observation(kind="SYN_ATOMIC")
            first = self.snapshot(good)
            load_fx_rates(self.conn, first)
            new = observation(kind="SYN_NEW")
            missing_date = self.conn.execute("SELECT max(full_date) + 1 FROM dw.dim_date").fetchone()[0]
            cases = ((new + observation(kind="SYN_ATOMIC", rate="35.1234567892"), "REF-005", None),
                     (new + observation(day=missing_date), "dimensions", None),
                     (new + observation(code="ABC"), "dimensions", None),
                     (new + new, "REC-001", "REF-005"),
                     (new + observation(rate="0"), "REC-001", "REF-006"),
                     (new + observation(code="TRY", rate="1.0000000001"), "REC-001", "REF-007"),
                     (new + observation(rate="35.12345678911"), "REC-001", "CON-002"),
                     (new + observation(published="2025-01-06T12:30:00"), "REC-001", "CON-002"))
            for revision, (content, error, quarantine_rule) in enumerate(cases, start=2):
                with self.subTest(revision=revision):
                    snapshot = self.snapshot(content, revision=revision)
                    if quarantine_rule:
                        codes = self.conn.execute("SELECT failed_rule_codes FROM audit.quarantine_record "
                                                  "WHERE snapshot_id=%s", (snapshot,)).fetchall()
                        self.assertTrue(codes)
                        self.assertTrue(all(quarantine_rule in row[0] for row in codes))
                    with self.assertRaisesRegex(FxRateLoadError, error):
                        load_fx_rates(self.conn, snapshot)
                    self.assertIsNone(self.audit(snapshot))
                    self.assertIsNone(self.conn.execute("SELECT 1 FROM dw.fact_fx_rate_daily "
                                                        "WHERE rate_type_code='SYN_NEW'").fetchone())
            unstaged = self.snapshot(new, revision=len(cases) + 2, stage=False)
            with self.assertRaisesRegex(FxRateLoadError, "completed staging"):
                load_fx_rates(self.conn, unstaged)

            self.conn.execute("DELETE FROM dw.fact_fx_rate_daily WHERE load_batch_id=%s", (first,))
            with self.assertRaisesRegex(FxRateLoadError, "REC-001: Previously loaded FX observation is missing"):
                load_fx_rates(self.conn, first)
            self.assertEqual(self.audit(first), (1, 1))

    def test_rejects_isolation_that_cannot_see_the_winning_load(self):
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            with self.assertRaisesRegex(FxRateLoadError, "require READ COMMITTED"):
                load_fx_rates(self.conn, uuid4())
