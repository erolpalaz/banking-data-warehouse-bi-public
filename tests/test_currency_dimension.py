import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from uuid import uuid4

import psycopg
import yaml

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.currency import CurrencyLoadError, currency_attributes, load_currency
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
MODEL = yaml.safe_load((META / "dimensional_model.yml").read_text(encoding="utf-8"))
CURRENCY = next(d for d in MODEL["dimensions"] if d["name"] == "dim_currency")
REFERENCE = dict(CURRENCY, reporting_currency=MODEL["reporting_currency"])
CATALOGUE = [("EUR", "978"), ("TRY", "949"), ("USD", "840")]
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


class CurrencyContractTest(unittest.TestCase):
    def test_metadata_defines_all_three_currencies_and_one_reporting_member(self):
        self.assertEqual(set(REFERENCE["attributes_by_code"]), {code for code, _ in CATALOGUE})
        for code, numeric in CATALOGUE:
            with self.subTest(code=code):
                attrs = currency_attributes(code, numeric, REFERENCE)
                self.assertEqual((attrs[0], attrs[1], attrs[3], attrs[4]), (code, numeric, 2, code == "TRY"))
                self.assertRegex(attrs[5], "^[a-f0-9]{64}$")

    def test_wrong_iso_and_unmapped_code_are_rejected(self):
        for code, number in (("TRY", "978"), ("OTHER", "999")):
            with self.subTest(code=code), self.assertRaises(CurrencyLoadError):
                currency_attributes(code, number, REFERENCE)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class CurrencyIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))

    def snapshot(self, pairs, stage=True, dataset="src_currency"):
        content = b"".join(json.dumps(dict(currency_code=c, iso_numeric_code=n)).encode() + b"\n" for c, n in pairs)
        result = ingest_snapshot(self.conn, source="SYN-CURRENCY-" + uuid4().hex, dataset=dataset,
                                 extract_date=date(2025, 1, 1), revision=1, content=content, allowed_datasets={dataset})
        if stage:
            stage_snapshot(self.conn, result["snapshot_id"], META)
        return result["snapshot_id"]

    def members(self):
        return self.conn.execute("SELECT * FROM dw.dim_currency ORDER BY currency_key").fetchall()

    def test_replay_and_other_batch_keep_keys_attributes_and_first_lineage(self):
        with self.conn.transaction(force_rollback=True):
            first, second = self.snapshot(CATALOGUE), self.snapshot(reversed(CATALOGUE))
            before = self.members()
            result = load_currency(self.conn, first, META)
            after = self.members()
            self.assertEqual((result["status"], result["matched"], result["inserted"]),
                             ("LOADED", 3, len(after) - len(before)))
            self.assertEqual({r[0]: r[1] for r in after if r[0] <= 0}, {-1: "NOT_APPLICABLE", 0: "UNKNOWN"})
            self.assertEqual({r[1] for r in after if r[0] > 0}, {"TRY", "USD", "EUR"})
            for snapshot, status in ((first, "REPLAYED"), (second, "LOADED")):
                replay = load_currency(self.conn, snapshot, META)
                self.assertEqual((replay["status"], replay["inserted"], replay["matched"]), (status, 0, 3))
                self.assertEqual(after, self.members())
            audits = self.conn.execute("SELECT matched_count, inserted_count FROM audit.currency_dimension_load "
                                       "WHERE snapshot_id IN (%s,%s)", (first, second)).fetchall()
            self.assertCountEqual(audits, [(3, result["inserted"]), (3, 0)])

    def test_quarantine_invalid_iso_and_unstaged_or_wrong_dataset_leave_no_load(self):
        with self.conn.transaction(force_rollback=True):
            wrong = self.snapshot([("EUR", "978"), ("USD", "949")])
            duplicate = self.snapshot([("TRY", "949"), ("EUR", "978"), ("EUR", "978")])
            pending = self.snapshot(CATALOGUE, stage=False)
            other = self.snapshot([], dataset="src_channel")
            before = self.members()
            for snapshot, reason in ((wrong, "ISO"), (duplicate, "quarantined"),
                                     (pending, "completed staging"), (other, "completed staging")):
                with self.subTest(reason=reason), self.assertRaisesRegex(CurrencyLoadError, reason):
                    load_currency(self.conn, snapshot, META)
                self.assertEqual(self.members(), before)
                self.assertIsNone(self.conn.execute("SELECT 1 FROM audit.currency_dimension_load WHERE snapshot_id=%s",
                                                    (snapshot,)).fetchone())

    def test_type_zero_rejects_changed_metadata_and_direct_update(self):
        with self.conn.transaction(force_rollback=True), tempfile.TemporaryDirectory() as folder:
            first, later = self.snapshot(CATALOGUE), self.snapshot(CATALOGUE)
            load_currency(self.conn, first, META)
            before = self.members()
            model = yaml.safe_load((META / "dimensional_model.yml").read_text(encoding="utf-8"))
            currency = next(d for d in model["dimensions"] if d["name"] == "dim_currency")
            currency["attributes_by_code"]["USD"]["minor_unit"] = 3
            (Path(folder) / "dimensional_model.yml").write_text(yaml.safe_dump(model), encoding="utf-8")
            with self.assertRaisesRegex(CurrencyLoadError, "Type 0"):
                load_currency(self.conn, later, Path(folder))
            with self.assertRaises(psycopg.Error), self.conn.transaction():
                self.conn.execute("UPDATE dw.dim_currency SET minor_unit=3 WHERE currency_code='USD'")
            self.assertEqual(self.members(), before)
            self.assertIsNone(self.conn.execute("SELECT 1 FROM audit.currency_dimension_load WHERE snapshot_id=%s",
                                                (later,)).fetchone())

    def test_concurrent_empty_catalogue_has_one_audit_and_no_new_member(self):
        snapshot = self.snapshot([])
        def run(_):
            with psycopg.connect(self.dsn, autocommit=True) as conn:
                return load_currency(conn, snapshot, META)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, range(2)))
        self.assertCountEqual([r["status"] for r in results], ["LOADED", "REPLAYED"])
        self.assertTrue(all((r["matched"], r["inserted"]) == (0, 0) for r in results))
        self.assertEqual(self.conn.execute("SELECT matched_count, inserted_count FROM audit.currency_dimension_load "
                                          "WHERE snapshot_id=%s", (snapshot,)).fetchall(), [(0, 0)])
