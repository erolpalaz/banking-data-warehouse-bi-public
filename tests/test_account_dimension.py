import json
import os
import unittest
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg

from banking_dw.account import load_account
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.daily import DailyLoadError, assignment_state
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
START = date(2025, 1, 5)
TRANSFER = START + timedelta(days=1)
CLOSE = TRANSFER + timedelta(days=1)
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def account(**changes):
    row = dict(account_id="SYN-A1", customer_id="SYN-C1", currency_code="TRY", product_code="SYN-DEMAND",
               opened_at=START.isoformat(), closed_at=None, account_status="ACTIVE", is_technical=False)
    return {**row, **changes}


def assignment(start=START, end=None, branch="SYN-B01"):
    return dict(account_id="SYN-A1", valid_from=start.isoformat(), valid_to=end.isoformat() if end else None,
                branch_code=branch)


class BranchHistoryTest(unittest.TestCase):
    def test_closed_history_requires_exact_terminal_boundary_and_has_no_current_branch(self):
        bounds = {"A": (START, CLOSE)}
        self.assertEqual(assignment_state(bounds, [("A", START, CLOSE, "B")], CLOSE)[0], {})
        for rows in ([], [("A", START, None, "B")], [("A", START, TRANSFER, "B")],
                     [("A", START, CLOSE, "B"), ("A", CLOSE, None, "B")]):
            with self.subTest(rows=rows), self.assertRaises(DailyLoadError):
                assignment_state(bounds, rows, CLOSE)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class AccountIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-ACCOUNT-" + uuid4().hex

    def stage(self, day, dataset, rows, revision):
        data = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        snap = ingest_snapshot(self.conn, source=self.source, dataset=dataset, extract_date=day, revision=revision,
                               allowed_datasets={dataset}, content=data)["snapshot_id"]
        stage_snapshot(self.conn, snap, ROOT / "metadata")
        return snap

    def pair(self, day, rows, periods, revision=1):
        return (self.stage(day, "src_account", rows, revision),
                self.stage(day, "src_account_branch_history", periods, revision))

    def versions(self):
        return self.conn.execute("""
            SELECT account_key,effective_from,effective_to,product_code,servicing_branch_code,close_date,
                   is_technical_account,load_batch_id::text,last_batch_id::text,record_hash
            FROM dw.dim_account WHERE source_system=%s ORDER BY effective_from
        """, (self.source,)).fetchall()

    def test_transfer_closure_historical_flag_correction_and_replay(self):
        first = self.pair(START, [account()], [assignment()])
        old_period = assignment(end=TRANSFER)
        second = self.pair(TRANSFER, [account(product_code="SYN-TERM")],
                           [old_period, assignment(TRANSFER, branch="SYN-B02")])
        closed = account(product_code="SYN-TERM", account_status="CLOSED", closed_at=CLOSE.isoformat())
        history = [old_period, assignment(TRANSFER, CLOSE, "SYN-B02")]
        third = self.pair(CLOSE, [closed], history)
        for pair in (first, second, third):
            self.assertEqual(load_account(self.conn, *pair)["inserted"], 1)
        before = self.versions()
        self.assertEqual([v[1:7] for v in before], [
            (START, TRANSFER, "SYN-DEMAND", "SYN-B01", None, False),
            (TRANSFER, CLOSE, "SYN-TERM", "SYN-B02", None, False),
            (CLOSE, date.max, "SYN-TERM", None, CLOSE, False)])
        self.assertEqual([v[7] for v in before], [str(pair[0]) for pair in (first, second, third)])
        fourth = self.pair(CLOSE + timedelta(days=1), [dict(closed, is_technical=True)], history)
        result = load_account(self.conn, *fourth)
        self.assertEqual((result["inserted"], result["closed"], result["corrected_accounts"]), (0, 0, 1))
        for prior in (fourth, second, first):
            self.assertEqual(load_account(self.conn, *prior)["status"], "REPLAYED")
        self.assertEqual(self.versions(), [(*v[:6], True, v[7], str(fourth[0]), v[9]) for v in before])

    def test_fixed_fields_rewritten_assignments_and_missing_days_cannot_advance_history(self):
        first = self.pair(START, [account()], [assignment()])
        load_account(self.conn, *first)
        before = self.versions()
        invalid = [
            self.pair(TRANSFER, [account(currency_code="EUR")], [assignment()]),
            self.pair(TRANSFER, [account()], [assignment(branch="SYN-B03")], revision=2),
            self.pair(TRANSFER, [], [], revision=3),
            self.pair(CLOSE, [account()], [assignment()]),
        ]
        for pair in invalid:
            with self.assertRaises(DailyLoadError):
                load_account(self.conn, *pair)
        with self.assertRaises(DailyLoadError):
            load_account(self.conn, first[0], invalid[0][1])
        self.assertEqual(self.versions(), before)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM audit.account_dimension_load WHERE source_system=%s",
                                          (self.source,)).fetchone(), (1,))

    def test_product_and_owner_change_without_branch_change(self):
        first = self.pair(START, [account()], [assignment()])
        load_account(self.conn, *first)
        for day, owner in ((TRANSFER, "SYN-C1"), (CLOSE, "SYN-C2")):
            pair = self.pair(day, [account(product_code="SYN-TERM", customer_id=owner)], [assignment()])
            result = load_account(self.conn, *pair)
            self.assertEqual((result["inserted"], result["closed"]), (1, 1))
        actual = self.conn.execute("""
            SELECT customer_id,product_code,servicing_branch_code FROM dw.dim_account
            WHERE source_system=%s ORDER BY effective_from""", (self.source,)).fetchall()
        self.assertEqual(actual, [("SYN-C1", "SYN-DEMAND", "SYN-B01"), ("SYN-C1", "SYN-TERM", "SYN-B01"),
                                  ("SYN-C2", "SYN-TERM", "SYN-B01")])
