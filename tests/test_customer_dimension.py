import json
import os
import unittest
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.customer import CustomerLoadError, load_customer, segment_state
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
DAY = date(2025, 1, 5)
NEXT = DAY + timedelta(days=1)
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def master():
    return dict(customer_id="SYN-C", acquisition_date=DAY.isoformat(), customer_type="INDIVIDUAL",
                city_code="34", customer_status="ACTIVE")


def period(start=DAY, end=None, segment="MASS"):
    return dict(customer_id="SYN-C", valid_from=start.isoformat(), valid_to=end.isoformat() if end else None,
                segment_code=segment)


class SegmentTest(unittest.TestCase):
    def test_continuity_coverage_and_knowledge_cutoff(self):
        customers = {"C": (DAY,)}
        for periods in ([], [("D", DAY, None, "A")], [("C", NEXT, None, "A")],
                        [("C", DAY, NEXT, "A"), ("C", DAY, None, "B")],
                        [("C", DAY, NEXT + timedelta(days=1), "A")]):
            with self.subTest(periods=periods), self.assertRaises(CustomerLoadError):
                segment_state(customers, periods, NEXT)

    def test_today_can_extend_but_not_rewrite_the_previous_fingerprint(self):
        customers = {"C": (DAY,)}
        _, previous, _ = segment_state(customers, [("C", DAY, None, "A")], DAY)
        for prior_label, unchanged in (("A", True), ("B", False)):
            current, _, projected = segment_state(customers, [("C", DAY, NEXT, prior_label), ("C", NEXT, None, "C")], NEXT)
            self.assertEqual(current, {"C": "C"})
            self.assertEqual(projected == previous, unchanged)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class CustomerIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-CUSTOMER-" + uuid4().hex

    def stage(self, day, rows, dataset, revision=1, source=None):
        content = b"".join(json.dumps(r).encode() + b"\n" for r in rows)
        snap = ingest_snapshot(self.conn, source=source or self.source, dataset=dataset, allowed_datasets={dataset},
                               extract_date=day, revision=revision, content=content)["snapshot_id"]
        stage_snapshot(self.conn, snap, ROOT / "metadata")
        return snap

    def pair(self, day, customers, segments, revision=1):
        return (self.stage(day, customers, "src_customer", revision),
                self.stage(day, segments, "src_customer_segment_history", revision))

    def test_snapshot_attributes_and_history_change_at_day_boundary(self):
        # The first observation postdates acquisition. Current attributes cannot be backdated.
        first = self.pair(NEXT, [master()], [period()])
        self.assertEqual(load_customer(self.conn, *first)["inserted"], 1)
        day = NEXT + timedelta(days=1)
        second = self.pair(day, [dict(master(), city_code="06", customer_status="INACTIVE")], [period()])
        self.assertEqual(load_customer(self.conn, *second)["closed"], 1)
        last_day = day + timedelta(days=1)
        third = self.pair(last_day, [dict(master(), city_code="06", customer_status="INACTIVE")],
                          [period(end=last_day), period(last_day, segment="AFFLUENT")])
        self.assertEqual(load_customer(self.conn, *third)["inserted"], 1)
        query = """SELECT customer_key,effective_from,effective_to,customer_status,city_code,segment_code,
                          load_batch_id::text,last_batch_id::text FROM dw.dim_customer
                   WHERE source_system=%s ORDER BY effective_from"""
        versions = self.conn.execute(query, (self.source,)).fetchall()
        self.assertEqual([v[1:] for v in versions], [
            (NEXT, day, "ACTIVE", "34", "MASS", str(first[0]), str(second[0])),
            (day, last_day, "INACTIVE", "06", "MASS", str(second[0]), str(third[0])),
            (last_day, date.max, "INACTIVE", "06", "AFFLUENT", str(third[0]), str(third[0])),
        ])
        for pair in (second, first, third):
            self.assertEqual(load_customer(self.conn, *pair)["status"], "REPLAYED")
        self.assertEqual(self.conn.execute(query, (self.source,)).fetchall(), versions)

    def test_mismatched_pairs_gap_and_quarantine_cannot_advance_load(self):
        first = self.pair(DAY, [master()], [period()])
        load_customer(self.conn, *first)
        second = self.pair(NEXT, [master()], [period()])
        other = self.stage(NEXT, [period()], "src_customer_segment_history", source=self.source + "-other")
        later = self.pair(NEXT + timedelta(days=1), [master()], [period()])
        quarantined = self.stage(NEXT, [master(), master()], "src_customer", revision=2)
        for pair in ((second[0], first[1]), (second[0], other), later, (quarantined, second[1])):
            with self.assertRaises(CustomerLoadError):
                load_customer(self.conn, *pair)
        self.assertEqual(load_customer(self.conn, *second)["inserted"], 0)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM audit.customer_dimension_load WHERE source_system=%s",
                                          (self.source,)).fetchone()[0], 2)

    def test_restatements_and_dropped_customers_rejected_without_partial_updates(self):
        first = self.pair(DAY, [master()], [period()])
        load_customer(self.conn, *first)
        attempts = [([master()], [period(segment="OTHER")]),
                    ([dict(master(), customer_type="CORPORATE")], [period()]), ([], [])]
        for revision, (customers, periods) in enumerate(attempts, 1):
            pair = self.pair(NEXT, customers, periods, revision)
            with self.assertRaises(CustomerLoadError):
                load_customer(self.conn, *pair)
        self.assertEqual(self.conn.execute("SELECT last_batch_id::text,effective_to FROM dw.dim_customer "
                                          "WHERE source_system=%s", (self.source,)).fetchall(), [(str(first[0]), date.max)])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM audit.customer_dimension_load WHERE source_system=%s",
                                          (self.source,)).fetchone(), (1,))
