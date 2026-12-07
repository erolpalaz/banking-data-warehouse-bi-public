import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import psycopg
import yaml

from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot, _write_rows
from banking_dw.staging_rules import StagingRow


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
SCHEMAS = yaml.safe_load((META / "source_contracts.yml").read_text(encoding="utf-8"))["datasets"]
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))
BALANCE = b'{"account_id":"SYN-A","balance_date":"2025-02-01","currency_code":"TRY",' \
          b'"ledger_balance":9999999999999999.99,"available_balance":12.34}'


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class StagingIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            target = conn.execute("SELECT current_database(), current_user").fetchone()
            if target != ("banking_dw_test", "banking_test"):
                raise RuntimeError("Expected the dedicated test database and role.")
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = psycopg.connect(self.dsn, autocommit=True)
        self.addCleanup(self.conn.close)
        self.source = "SYN-STG-" + uuid4().hex

    def ingest(self, content, revision=1):
        return ingest_snapshot(self.conn, source=self.source, dataset="src_daily_account_balance",
                               extract_date=date(2025, 2, 1), revision=revision, content=content,
                               allowed_datasets=set(SCHEMAS))["snapshot_id"]

    def test_typed_schema_matches_all_source_contracts(self):
        actual = self.conn.execute("""
            SELECT table_name, column_name, data_type, is_nullable, numeric_precision, numeric_scale
            FROM information_schema.columns WHERE table_schema='stg'
              AND column_name NOT IN ('snapshot_id','record_no')
        """).fetchall()
        types = {"date": "date", "string": "text", "boolean": "boolean", "integer": "integer",
                 "timestamp_tz": "timestamp with time zone", "decimal_18_2": "numeric", "decimal_20_10": "numeric"}
        columns = {(table, column): (kind, nullable, precision, scale)
                   for table, column, kind, nullable, precision, scale in actual}
        for dataset, schema in SCHEMAS.items():
            for column, declared in schema["fields"].items():
                with self.subTest(dataset=dataset, field=column):
                    kind = declared.removesuffix("_nullable")
                    dbtype, nullable, precision, scale = columns.pop((dataset[4:], column))
                    self.assertEqual(dbtype, types[kind])
                    self.assertEqual(nullable == "YES", declared.endswith("_nullable"))
                    if kind.startswith("decimal"):
                        self.assertEqual((precision, scale), tuple(map(int, kind.split("_")[1:])))
        self.assertFalse(columns)

    def test_faults_quarantine_and_new_revision(self):
        content = b"\n".join([BALANCE, BALANCE, BALANCE.replace(b"SYN-A", b"SYN-B"),
                              BALANCE.replace(b"SYN-A", b"SYN-C").replace(b"12.34", b"12.345")])
        snapshot = self.ingest(content)
        result = stage_snapshot(self.conn, snapshot, META)
        self.assertEqual((result["raw"], result["accepted"], result["quarantined"]), (4, 1, 3))
        amount, day = self.conn.execute("""
            SELECT ledger_balance, balance_date FROM stg.daily_account_balance WHERE snapshot_id=%s
        """, (snapshot,)).fetchone()
        self.assertEqual((amount, day), (Decimal("9999999999999999.99"), date(2025, 2, 1)))
        failures = self.conn.execute("""
            SELECT record_no, failed_rule_codes, highest_severity, status FROM audit.quarantine_inventory
            WHERE snapshot_id=%s AND source_system=%s AND length(payload_hash)=64 ORDER BY record_no
        """, (snapshot, self.source)).fetchall()
        self.assertEqual(failures, [(1, ["ACC-004"], "Critical", "OPEN"), (2, ["ACC-004"], "Critical", "OPEN"),
                                    (4, ["CON-002"], "Critical", "OPEN")])
        corrected = self.ingest(BALANCE, revision=2)
        self.assertEqual(stage_snapshot(self.conn, corrected, META)["quarantined"], 0)
        self.assertEqual(stage_snapshot(self.conn, snapshot, META)["quarantined"], 3)
        self.assertEqual(bytes(self.conn.execute(
            "SELECT source_bytes FROM raw.snapshot WHERE snapshot_id=%s", (snapshot,)).fetchone()[0]), content)

    def test_empty_snapshot_and_unknown_id(self):
        snapshot = self.ingest(b"")
        self.assertEqual(stage_snapshot(self.conn, snapshot, META)["raw"], 0)
        self.assertEqual(stage_snapshot(self.conn, snapshot, META)["status"], "REPLAYED")
        with self.assertRaisesRegex(ValueError, "completed raw snapshot"):
            stage_snapshot(self.conn, uuid4(), META)

    def test_rec001_rolls_back_both_destinations(self):
        snapshot = self.ingest(b"\n".join([BALANCE, BALANCE.replace(b"SYN-A", b"SYN-B"), b'{}']))
        def omit_one(conn, snapshot, table, fields, rows, severity):
            _write_rows(conn, snapshot, table, fields, rows[1:], severity)
        def double_count_another(conn, snapshot, table, fields, rows, severity):
            duplicate = StagingRow(rows[0].number, {}, {"CON-001"})
            _write_rows(conn, snapshot, table, fields, [rows[0], duplicate, rows[2]], severity)
        for inject in (omit_one, double_count_another):
            with self.subTest(fault=inject.__name__), patch("banking_dw.staging._write_rows", side_effect=inject):
                with self.assertRaisesRegex(RuntimeError, "REC-001"):
                    stage_snapshot(self.conn, snapshot, META)
        for table in ("stg.daily_account_balance", "audit.quarantine_record", "audit.staging_run"):
            self.assertEqual(self.conn.execute(f"SELECT count(*) FROM {table} WHERE snapshot_id=%s",
                                               (snapshot,)).fetchone()[0], 0)
        recovered = stage_snapshot(self.conn, snapshot, META)
        self.assertEqual((recovered["accepted"], recovered["quarantined"]), (2, 1))

    def test_concurrent_stage_replays_once(self):
        snapshot = self.ingest(BALANCE)
        def run(_):
            with psycopg.connect(self.dsn, autocommit=True) as conn:
                return stage_snapshot(conn, snapshot, META)["status"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(run, range(2))), ["REPLAYED", "STAGED"])
