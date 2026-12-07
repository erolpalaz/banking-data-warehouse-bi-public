import json
import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psycopg
import yaml

from banking_dw.catalogue import CatalogueLoadError, branch_attributes, load_catalogue
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
JAN = date(2025, 1, 1)
FEB = date(2025, 2, 1)
MAR = date(2025, 3, 1)
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def branch(region, start=JAN, end=None):
    return {"branch_code": "SYN-B01", "region_code": region, "valid_from": start.isoformat(),
            "valid_to": end.isoformat() if end else None}


class BranchAttributesTest(unittest.TestCase):
    def test_requires_both_synthetic_name_and_source_region(self):
        for labels, region in (({}, "SYN-R1"), ({"branch_name": "Branch"}, " ")):
            with self.subTest(region=region), self.assertRaises(CatalogueLoadError):
                branch_attributes(labels, region)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class BranchIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-BRANCH-" + uuid4().hex
        self.meta = ROOT / "metadata"

    def stage(self, day, rows, dataset="src_branch"):
        content = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        result = ingest_snapshot(self.conn, source=self.source, dataset=dataset, allowed_datasets={dataset},
                                 extract_date=day, revision=1, content=content)
        snapshot = result["snapshot_id"]
        stage_snapshot(self.conn, snapshot, ROOT / "metadata")
        return snapshot

    def load(self, snapshot):
        return load_catalogue(self.conn, snapshot, self.meta, "branch")

    def test_region_boundary_rename_and_replay(self):
        first = self.stage(JAN, [branch("R1")])
        self.assertEqual(self.load(first)["inserted"], 1)
        key = self.conn.execute("SELECT branch_key FROM dw.dim_branch WHERE source_system=%s", (self.source,)).fetchone()[0]
        rows = [branch("R1", end=FEB), branch("R2", FEB)]
        second = self.stage(FEB, rows)
        result = self.load(second)
        self.assertEqual((result["matched"], result["closed"], result["inserted"]), (2, 1, 1))
        query = """SELECT branch_key, region_code FROM dw.dim_branch WHERE source_system=%s
                   AND %s <@ daterange(effective_from, effective_to, '[)')"""
        self.assertEqual(self.conn.execute(query, (self.source, date(2025, 1, 31))).fetchall(), [(key, "R1")])
        new, = self.conn.execute(query, (self.source, FEB)).fetchall()
        self.assertNotEqual(key, new[0])
        self.assertEqual(new[1], "R2")

        self.meta = Path(self.enterContext(TemporaryDirectory()))
        dimension = {"name": "dim_branch", "attributes_by_code": {"SYN-B01": {"branch_name": "Corrected name"}}}
        (self.meta / "dimensional_model.yml").write_text(yaml.safe_dump({"dimensions": [dimension]}), encoding="utf-8")
        third = self.stage(MAR, rows)
        self.assertEqual(self.load(third)["inserted"], 0)
        for snapshot in (first, second, third):
            self.assertEqual(self.load(snapshot)["status"], "REPLAYED")
        actual = self.conn.execute("""
            SELECT branch_key,branch_name,load_batch_id::text,last_batch_id::text,
                   city_code,branch_status,open_date,close_date FROM dw.dim_branch
            WHERE source_system=%s ORDER BY effective_from""", (self.source,)).fetchall()
        self.assertEqual(actual, [(k, "Corrected name", str(batch), str(third), None, None, None, None)
                                  for k, batch in ((key, first), (new[0], second))])

    def test_historical_region_change_rolls_back(self):
        self.load(self.stage(FEB, [branch("R1")]))
        snapshot = self.stage(MAR, [branch("R2")])
        with self.assertRaisesRegex(CatalogueLoadError, "restatement"):
            self.load(snapshot)
        self.assertEqual(self.conn.execute("SELECT region_code FROM dw.dim_branch WHERE source_system=%s",
                                           (self.source,)).fetchall(), [("R1",)])
        self.assertIsNone(self.conn.execute("SELECT 1 FROM audit.branch_dimension_load WHERE snapshot_id=%s",
                                            (snapshot,)).fetchone())

    def test_coverage_distinguishes_missing_assignment_from_unknown_branch_and_closure(self):
        self.load(self.stage(JAN, [branch("R1")]))
        accounts = [dict(account_id=code, customer_id="C1", product_code="SYN-DEMAND", currency_code="TRY",
                         opened_at=JAN.isoformat(), closed_at=FEB.isoformat() if code == "A3" else None,
                         account_status="CLOSED" if code == "A3" else "ACTIVE", is_technical=False)
                    for code in ("A1", "A2", "A3")]
        self.stage(FEB, accounts, "src_account")
        self.stage(FEB, [dict(account_id="A2", branch_code="UNKNOWN-CODE", valid_from=JAN.isoformat(), valid_to=None),
                         dict(account_id="A3", branch_code="SYN-B01", valid_from=JAN.isoformat(), valid_to=FEB.isoformat())],
                   "src_account_branch_history")
        sql = (ROOT / "sql/examples/branch_as_of.sql").read_text().replace(":'fixture_source'", "%s")
        self.assertCountEqual(self.conn.execute(sql, (self.source,)).fetchall(), [
            ("src_account", "ACTIVE", None, None, 1, 1, 1, 1, 0),
            ("src_account", "ACTIVE", "UNKNOWN-CODE", None, 1, 0, 1, 1, 0),
            ("src_account", "CLOSED", None, None, 1, 0, 0, 0, 0),
        ])
