import json
import os
import unittest
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.daily import DailyLoadError
from banking_dw.ingestion import ingest_snapshot
from banking_dw.loan import load_loan, original_months, restructure_events
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
DAY = date(2025, 1, 31)
NEXT = DAY + timedelta(days=1)
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def loan(**changes):
    row = dict(loan_id="L1", customer_id="C1", currency_code="TRY", disbursement_date=DAY.isoformat(),
               disbursed_principal=2000, product_code="P1", branch_code="B1", maturity_date="2025-04-30",
               loan_status="ACTIVE")
    return {**row, **changes}


def event(kind, stamp, loss=0):
    return dict(loan_id="L1", event_type=kind, event_timestamp=stamp, principal_writeoff=loss)


class LoanContractTest(unittest.TestCase):
    def test_original_term_preserves_month_end_and_leaves_irregular_terms_unknown(self):
        self.assertEqual(original_months(DAY, date(2025, 2, 28)), 1)
        self.assertIsNone(original_months(DAY, date(2025, 3, 1)))

    def test_missing_ambiguous_and_post_terminal_events_are_rejected(self):
        for events, previous, observed in [
            ([], {}, {"L1": "ACTIVE"}),
            ([("L1", 1, "RESTRUCTURED", 0)], {"L1": "CLOSED"}, {"L1": "CLOSED"}),
            ([("L1", 1, "RESTRUCTURED", 0), ("L1", 1, "CLOSED", 0)], {"L1": "ACTIVE"}, {"L1": "CLOSED"}),
            ([("L1", 1, "WRITE_OFF", 0)], {"L1": "ACTIVE"}, {"L1": "WRITTEN_OFF"}),
        ]:
            with self.subTest(events=events), self.assertRaises(DailyLoadError):
                restructure_events(events, previous, observed)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class LoanIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-LOAN-" + uuid4().hex

    def stage(self, day, name, rows, revision):
        data = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        snap = ingest_snapshot(self.conn, source=self.source, dataset=name, extract_date=day, revision=revision,
                               allowed_datasets={name}, content=data)["snapshot_id"]
        stage_snapshot(self.conn, snap, ROOT / "metadata")
        return snap

    def pair(self, day, masters, events, revision=1):
        return (self.stage(day, "src_loan", masters, revision),
                self.stage(day, "src_loan_status_event", events, revision))

    def originate(self):
        pair = self.pair(DAY, [loan()], [event("DISBURSED", "2025-01-31T12:00:00+03:00")])
        self.assertEqual(load_loan(self.conn, *pair)["inserted"], 1)
        return pair

    def test_restructure_boundary_initial_term_and_terminal_status_replay(self):
        first = self.originate()
        updated = loan(maturity_date="2025-07-31", branch_code="B2", product_code="P2")
        # The first event is already February in Istanbul.
        second = self.pair(NEXT, [updated], [event("RESTRUCTURED", "2025-01-31T21:00:00Z"),
                                             event("RESTRUCTURED", "2025-02-01T09:00:00+03:00")])
        result = load_loan(self.conn, *second)
        self.assertEqual((result["inserted"], result["closed"]), (1, 1))
        query = """SELECT loan_key,effective_from,effective_to,maturity_date,original_term_months,
                          restructure_count,is_restructured,product_code,servicing_branch_code,contractual_rate
                   FROM dw.dim_loan WHERE source_system=%s ORDER BY effective_from"""
        versions = self.conn.execute(query, (self.source,)).fetchall()
        self.assertEqual([v[1:] for v in versions], [
            (DAY, NEXT, date(2025, 4, 30), 3, 0, False, "P1", "B1", None),
            (NEXT, date.max, date(2025, 7, 31), 3, 2, True, "P2", "B2", None)])
        third = self.pair(NEXT + timedelta(days=1), [updated], [event("RESTRUCTURED", "2025-02-02T10:00:00+03:00")])
        self.assertEqual(load_loan(self.conn, *third)["inserted"], 1)
        versions = self.conn.execute(query, (self.source,)).fetchall()
        self.assertEqual([row[5] for row in versions], [0, 2, 3])
        terminal = self.pair(NEXT + timedelta(days=2), [dict(updated, loan_status="WRITTEN_OFF")],
                             [event("WRITE_OFF", "2025-02-03T09:00:00+03:00", loss=500)])
        self.assertEqual(load_loan(self.conn, *terminal)["inserted"], 0)
        for pair in (terminal, third, first, second):
            self.assertEqual(load_loan(self.conn, *pair)["status"], "REPLAYED")
        self.assertEqual(self.conn.execute(query, (self.source,)).fetchall(), versions)

    def test_invalid_pair_gap_fixed_terms_and_wrong_business_date_are_atomic(self):
        first = self.originate()
        invalid = [
            self.pair(NEXT, [loan(customer_id="OTHER")], []),
            self.pair(NEXT, [loan(disbursed_principal=2001)], [], 2),
            self.pair(NEXT, [loan()], [event("RESTRUCTURED", "2025-01-31T20:59:59Z")], 3),
            self.pair(NEXT, [], [], 4),
            self.pair(NEXT + timedelta(days=1), [loan()], []),
        ]
        for pair in [*invalid, (first[0], invalid[0][1])]:
            with self.assertRaises(DailyLoadError):
                load_loan(self.conn, *pair)
        self.assertEqual(self.conn.execute("SELECT last_batch_id::text,effective_to FROM dw.dim_loan "
                                          "WHERE source_system=%s", (self.source,)).fetchall(), [(str(first[0]), date.max)])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM audit.loan_dimension_load WHERE source_system=%s",
                                          (self.source,)).fetchone(), (1,))
