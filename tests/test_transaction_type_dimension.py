import json
import os
import unittest
from datetime import date
from pathlib import Path
from uuid import uuid4

import psycopg

from banking_dw.catalogue import CatalogueLoadError, load_catalogue
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def transfer(start="2025-01-01", end=None, eligible=True):
    return dict(transaction_type_code="SYN-TRANSFER", is_financial=True, is_kpi_eligible=eligible,
                valid_from=start, valid_to=end)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class TransactionTypeIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-TYPE-" + uuid4().hex

    def stage(self, day, rows, revision=1):
        content = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        result = ingest_snapshot(self.conn, source=self.source, dataset="src_transaction_type",
                                 allowed_datasets={"src_transaction_type"}, extract_date=date.fromisoformat(day),
                                 revision=revision, content=content)
        snapshot = result["snapshot_id"]
        stage_snapshot(self.conn, snapshot, META)
        return snapshot

    def load(self, snapshot):
        return load_catalogue(self.conn, snapshot, META, "transaction_type")

    def test_eligibility_changes_at_istanbul_midnight_and_replay_retains_both_keys(self):
        first = self.stage("2025-01-01", [transfer()])
        self.assertEqual(self.load(first)["inserted"], 1)
        first_key = self.conn.execute("SELECT transaction_type_key FROM dw.dim_transaction_type WHERE source_system=%s",
                                      (self.source,)).fetchone()[0]
        second = self.stage("2025-02-01", [transfer(end="2025-02-01"), transfer("2025-02-01", eligible=False)])
        result = self.load(second)
        self.assertEqual((result["matched"], result["inserted"], result["closed"]), (2, 1, 1))
        query = """SELECT transaction_type_key,rule_version,is_financial,is_active_customer_eligible
                   FROM dw.dim_transaction_type WHERE source_system=%s AND transaction_type_code='SYN-TRANSFER'
                   AND (%s::timestamptz AT TIME ZONE 'Europe/Istanbul')::date <@
                       daterange(effective_from,effective_to,'[)')"""
        times = ("2025-01-31 20:59:59+00", "2025-01-31 21:00:00+00")
        before, after = [self.conn.execute(query, (self.source, instant)).fetchall() for instant in times]
        self.assertEqual(before, [(first_key, date(2025, 1, 1), True, True)])
        self.assertEqual(len(after), 1)
        self.assertNotEqual(after[0][0], first_key)
        self.assertEqual(after[0][1:], (date(2025, 2, 1), True, False))
        for snapshot in (second, first):
            self.assertEqual(self.load(snapshot)["status"], "REPLAYED")
        self.assertEqual([self.conn.execute(query, (self.source, t)).fetchall() for t in times], [before, after])

    def test_catalogue_maps_independent_flags_and_special_members(self):
        snapshot = self.stage("2025-01-01", [transfer(), dict(transfer(eligible=False), transaction_type_code="SYN-FEE"),
                              dict(transfer(eligible=False), transaction_type_code="SYN-INQUIRY", is_financial=False)])
        self.assertEqual(self.load(snapshot)["inserted"], 3)
        self.assertEqual(self.conn.execute("""
            SELECT transaction_group,is_financial,is_active_customer_eligible FROM dw.dim_transaction_type
            WHERE source_system=%s ORDER BY transaction_group""", (self.source,)).fetchall(),
                         [("FEE", True, False), ("INQUIRY", False, False), ("TRANSFER", True, True)])
        self.assertEqual(self.conn.execute("SELECT transaction_type_key,transaction_type_code "
                                          "FROM dw.dim_transaction_type WHERE transaction_type_key<=0 ORDER BY 1").fetchall(),
                         [(-1, "NOT_APPLICABLE"), (0, "UNKNOWN")])

    def test_historical_correction_and_quarantine_leave_no_partial_load(self):
        self.load(self.stage("2025-01-01", [transfer()]))
        correction = self.stage("2025-01-01", [dict(transfer(), transaction_type_code="SYN-FEE"),
                                                transfer(eligible=False)], revision=2)
        overlap = self.stage("2025-01-02", [transfer(), transfer("2025-01-02")])
        for snapshot, reason in ((correction, "restatement"), (overlap, "quarantined")):
            with self.assertRaisesRegex(CatalogueLoadError, reason):
                self.load(snapshot)
            self.assertIsNone(self.conn.execute("SELECT 1 FROM audit.transaction_type_dimension_load WHERE snapshot_id=%s",
                                                (snapshot,)).fetchone())
            self.assertEqual(self.conn.execute("SELECT transaction_type_code,is_active_customer_eligible "
                                               "FROM dw.dim_transaction_type WHERE source_system=%s",
                                               (self.source,)).fetchall(), [("SYN-TRANSFER", True)])
