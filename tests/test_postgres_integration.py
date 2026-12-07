"""Requires an explicit disposable database whose name ends in _test.

Never points to the normal project database by default. Raw test records remain
in the disposable test database; this suite does not drop tables or databases.
"""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from uuid import uuid4

import psycopg

from banking_dw.ingestion import ingest_snapshot, snapshot_records
from banking_dw.migrations import migrate

ROOT = Path(__file__).resolve().parents[1]
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(
    os.environ.get("BANKING_TEST_DSN")
)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class PostgresTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            dbname = conn.execute("SELECT current_database()").fetchone()[0]
            if not dbname.endswith("_test"):
                raise RuntimeError("Integration database name must end in _test.")
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = psycopg.connect(self.dsn, autocommit=True)
        self.addCleanup(self.conn.close)
        self.source = "SYN-TEST-" + uuid4().hex
        self.day = date(2025, 1, 1)

    def load(self, content=b'{"customer_id":"SYN-C1","city_code":"20"}\n',
             revision=1, day=None, conn=None):
        return ingest_snapshot(
            conn or self.conn, source=self.source, dataset="src_customer",
            extract_date=day or self.day, revision=revision, content=content,
            allowed_datasets={"src_customer"},
        )

    def test_replay_does_not_duplicate_records(self):
        first, again = self.load(), self.load()
        self.assertEqual(first["snapshot_id"], again["snapshot_id"])
        self.assertEqual(again["status"], "REPLAYED")
        self.assertEqual(again["rows_loaded"], 0)

    def test_daily_history_is_preserved(self):
        self.load()
        self.load(b'{"customer_id":"SYN-C1","city_code":"35"}', day=date(2025, 1, 2))
        old = snapshot_records(self.conn, self.source, "src_customer", self.day)
        self.assertEqual(old[0]["city_code"], "20")

    def test_correction_is_versioned_and_knowledge_cutoff_works(self):
        first = self.load()
        cutoff = self.conn.execute("SELECT clock_timestamp()").fetchone()[0]
        self.load(b'{"customer_id":"SYN-C1","city_code":"06"}', revision=2)
        old = snapshot_records(self.conn, self.source, "src_customer", self.day, cutoff)
        new = snapshot_records(self.conn, self.source, "src_customer", self.day)
        self.assertEqual(old[0]["city_code"], "20")
        self.assertEqual(new[0]["city_code"], "06")
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM raw.source_record WHERE snapshot_id=%s",
            (first["snapshot_id"],),
        ).fetchone()[0], 1)

    def test_changed_payload_cannot_overwrite_same_revision(self):
        self.load()
        with self.assertRaises(ValueError):
            self.load(b'{"customer_id":"DIFFERENT"}')
        status = self.conn.execute(
            "SELECT status FROM audit.pipeline_run WHERE source_system=%s ORDER BY started_at DESC LIMIT 1",
            (self.source,),
        ).fetchone()[0]
        self.assertEqual(status, "FAILED")

    def test_revision_gap_is_rejected(self):
        with self.assertRaises(ValueError):
            self.load(revision=3)

    def test_bad_json_has_audit_failure_and_no_partial_raw(self):
        with self.assertRaises(ValueError):
            self.load(b'{"id":1}\ninvalid')
        count = self.conn.execute(
            "SELECT count(*) FROM raw.snapshot WHERE source_system=%s", (self.source,)
        ).fetchone()[0]
        self.assertEqual(count, 0)
        self.assertEqual(self.conn.execute(
            "SELECT status FROM audit.pipeline_run WHERE source_system=%s", (self.source,)
        ).fetchone()[0], "FAILED")

    def test_missing_day_fails_instead_of_forward_fill(self):
        self.load()
        with self.assertRaises(psycopg.Error):
            snapshot_records(self.conn, self.source, "src_customer", date(2025, 1, 2))

    def test_raw_update_delete_truncate_are_blocked(self):
        result = self.load()
        for statement in (
            "UPDATE raw.source_record SET payload_text=payload_text WHERE snapshot_id=%s",
            "DELETE FROM raw.source_record WHERE snapshot_id=%s",
        ):
            with self.assertRaises(psycopg.Error):
                self.conn.execute(statement, (result["snapshot_id"],))
        with self.assertRaises(psycopg.Error):
            self.conn.execute("TRUNCATE raw.source_record")

    def test_duplicate_business_rows_are_retained(self):
        result = self.load(b'{"customer_id":"DUP"}\n{"customer_id":"DUP"}')
        self.assertEqual(result["rows_loaded"], 2)

    def test_decimal_precision_and_exact_source_bytes(self):
        content = b'{"amount":9999999999999999.99}\n'
        result = self.load(content)
        value = self.conn.execute(
            "SELECT payload->>'amount' FROM raw.source_record WHERE snapshot_id=%s",
            (result["snapshot_id"],),
        ).fetchone()[0]
        self.assertEqual(value, "9999999999999999.99")
        self.assertEqual(bytes(self.conn.execute(
            "SELECT source_bytes FROM raw.snapshot WHERE snapshot_id=%s",
            (result["snapshot_id"],),
        ).fetchone()[0]), content)

    def test_migration_is_idempotent(self):
        self.assertEqual(migrate(self.conn, ROOT / "sql/migrations"), [])

    def test_applied_migration_tamper_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            original = ROOT / "sql/migrations/001_raw_audit.sql"
            (Path(folder) / original.name).write_bytes(original.read_bytes() + b"\n--changed")
            with self.assertRaises(ValueError):
                migrate(self.conn, Path(folder))

    def test_concurrent_replay_is_serialized(self):
        def worker(_):
            with psycopg.connect(self.dsn, autocommit=True) as connection:
                return self.load(conn=connection)["status"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(worker, range(2)))
        self.assertEqual(statuses, ["REPLAYED", "SUCCEEDED"])
