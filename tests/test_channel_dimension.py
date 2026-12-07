import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from uuid import uuid4

import psycopg

from banking_dw.channel import ChannelLoadError, load_channel
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def mobile(start="2025-01-01", end=None, digital=True):
    return dict(channel_code="MOBILE", channel_class="DIGITAL" if digital else "ASSISTED",
                is_digital=digital, valid_from=start, valid_to=end)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class ChannelIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.system = "SYN-CHANNEL-" + uuid4().hex

    def snapshot(self, day, rows, revision=1):
        content = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        result = ingest_snapshot(self.conn, source=self.system, dataset="src_channel", revision=revision,
                                 extract_date=date.fromisoformat(day), content=content, allowed_datasets={"src_channel"})
        snapshot = result["snapshot_id"]
        stage_snapshot(self.conn, snapshot, META)
        return snapshot

    def versions(self):
        return self.conn.execute("""
            SELECT channel_key,effective_from,effective_to,is_current,is_digital,load_batch_id,last_batch_id
            FROM dw.dim_channel WHERE source_system=%s ORDER BY effective_from
        """, (self.system,)).fetchall()

    def test_change_boundary_and_historical_replay(self):
        first = self.snapshot("2025-01-01", [mobile()])
        self.assertEqual(load_channel(self.conn, first, META)["inserted"], 1)
        initial_key = self.versions()[0][0]
        second = self.snapshot("2025-02-01", [mobile(end="2025-02-01"), mobile("2025-02-01", digital=False)])
        result = load_channel(self.conn, second, META)
        self.assertEqual((result["matched"], result["inserted"], result["closed"]), (2, 1, 1))
        old, new = self.versions()
        self.assertEqual((old[0], old[2], old[3], str(old[5]), str(old[6])),
                         (initial_key, new[1], False, first, second))
        self.assertNotEqual(old[0], new[0])
        self.assertTrue(new[3])
        for day, expected in (("2024-12-31", []), ("2025-01-31", [(old[0], True)]),
                              ("2025-02-01", [(new[0], False)])):
            actual = self.conn.execute("SELECT channel_key,is_digital FROM dw.dim_channel WHERE source_system=%s "
                                       "AND channel_code='MOBILE' AND %s::date <@ daterange(effective_from,effective_to,'[)')",
                                       (self.system, day)).fetchall()
            self.assertEqual(actual, expected)
        for snapshot in (second, first):
            self.assertEqual(load_channel(self.conn, snapshot, META)["status"], "REPLAYED")
            self.assertEqual(self.versions(), [old, new])

    def test_conflicting_revision_rolls_back_and_stale_unloaded_input_is_rejected(self):
        stale = self.snapshot("2025-01-01", [mobile()])
        first = self.snapshot("2025-01-02", [mobile()])
        load_channel(self.conn, first, META)
        before = self.versions()
        # ATM sorts first and would be inserted before the MOBILE conflict.
        bad = self.snapshot("2025-01-02", [dict(mobile(), channel_code="ATM"), mobile(digital=False)], revision=2)
        for snapshot, reason in ((bad, "restatement"), (stale, "older")):
            with self.assertRaisesRegex(ChannelLoadError, reason):
                load_channel(self.conn, snapshot, META)
            self.assertEqual(self.versions(), before)
            self.assertIsNone(self.conn.execute("SELECT 1 FROM audit.channel_dimension_load WHERE snapshot_id=%s",
                                                (snapshot,)).fetchone())

    def test_quarantine_omission_and_future_version_are_rejected(self):
        load_channel(self.conn, self.snapshot("2025-01-01", [mobile()]), META)
        before = self.versions()
        for day, rows, reason in (("2025-01-02", [mobile(), mobile("2025-01-02")], "quarantined"),
                                  ("2025-01-03", [], "omitted"),
                                  ("2025-01-04", [mobile(), dict(mobile("2025-01-05"), channel_code="ATM")], "boundary")):
            snapshot = self.snapshot(day, rows)
            with self.assertRaisesRegex(ChannelLoadError, reason):
                load_channel(self.conn, snapshot, META)
            self.assertEqual(self.versions(), before)

    def test_concurrent_load_publishes_one_version(self):
        snapshot = self.snapshot("2025-01-01", [mobile()])
        def run(_):
            with psycopg.connect(self.dsn, autocommit=True) as conn:
                return load_channel(conn, snapshot, META)["status"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(run, range(2)), ["LOADED", "REPLAYED"])
        self.assertEqual(len(self.versions()), 1)
