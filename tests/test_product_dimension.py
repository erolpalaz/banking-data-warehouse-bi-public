import json
import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psycopg
import yaml

from banking_dw.catalogue import CatalogueLoadError, load_catalogue, product_periods
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
JAN = date(2025, 1, 1)
FEB = date(2025, 2, 1)
MAR = date(2025, 3, 1)
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def labels():
    return {"product_name": "Synthetic deposit", "hierarchy": {
        JAN: {"group": "DEMAND", "category": "DEPOSITS"},
        FEB: {"group": "SAVINGS", "category": "RETAIL"},
    }}


class ProductPeriodsTest(unittest.TestCase):
    def test_uses_last_applicable_label_and_skips_redundant_changes(self):
        mapping = labels()
        mapping["hierarchy"][MAR] = mapping["hierarchy"][FEB]
        start, end = date(2025, 1, 5), date(2025, 4, 1)
        periods = list(product_periods(mapping, "DEPOSIT", start, end, MAR))
        self.assertEqual([(a, b, attrs[2]) for a, b, attrs in periods],
                         [(start, FEB, "DEMAND"), (FEB, end, "SAVINGS")])
        self.assertEqual(len(list(product_periods(mapping, "DEPOSIT", JAN, FEB, FEB))), 1)

    def test_requires_covered_start_valid_family_and_nonempty_labels(self):
        for mapping, family, start in ((labels(), "DEPOSIT", date(2024, 12, 31)),
                                       (labels(), "OTHER", JAN), ({}, "LOAN", JAN),
                                       (dict(labels(), hierarchy={JAN: {"group": ""}}), "LOAN", JAN)):
            with self.subTest(mapping=mapping, family=family), self.assertRaises(CatalogueLoadError):
                list(product_periods(mapping, family, start, date.max, FEB))


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class ProductIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-PRODUCT-" + uuid4().hex
        self.meta = Path(self.enterContext(TemporaryDirectory()))
        self.labels = labels()
        self.update_metadata()

    def update_metadata(self):
        dimension = {"name": "dim_product", "attributes_by_code": {"SYN-DEMAND": self.labels}}
        (self.meta / "dimensional_model.yml").write_text(yaml.safe_dump({"dimensions": [dimension]}),
                                                         encoding="utf-8")

    def stage(self, day):
        row = dict(product_code="SYN-DEMAND", product_family="DEPOSIT", valid_from=JAN.isoformat(), valid_to=None)
        result = ingest_snapshot(self.conn, source=self.source, dataset="src_product",
                                 allowed_datasets={"src_product"}, extract_date=day, revision=1,
                                 content=(json.dumps(row) + "\n").encode())
        snapshot = result["snapshot_id"]
        stage_snapshot(self.conn, snapshot, ROOT / "metadata")
        return snapshot

    def load(self, snapshot):
        return load_catalogue(self.conn, snapshot, self.meta, "product")

    def versions(self):
        return self.conn.execute("""
            SELECT product_key, effective_from, effective_to, product_group, product_category,
                   product_name, record_hash, load_batch_id::text, last_batch_id::text, product_status
            FROM dw.dim_product WHERE source_system=%s ORDER BY effective_from
        """, (self.source,)).fetchall()

    def test_boundary_lineage_and_type_one_rename_preserve_published_keys(self):
        first = self.stage(JAN)
        self.assertEqual(self.load(first)["inserted"], 1)
        old, = self.versions()
        self.assertEqual(old[1:5], (JAN, date.max, "DEMAND", "DEPOSITS"))
        second = self.stage(FEB)
        result = self.load(second)
        self.assertEqual((result["matched"], result["inserted"], result["closed"]), (2, 1, 1))
        before, after = self.versions()
        self.assertEqual(before[:5], (old[0], JAN, FEB, "DEMAND", "DEPOSITS"))
        self.assertNotEqual(after[0], old[0])
        self.assertEqual(after[1:5], (FEB, date.max, "SAVINGS", "RETAIL"))
        self.assertEqual(before[6], old[6])
        self.assertNotEqual(after[6], old[6])

        self.labels["product_name"] = "Corrected deposit"
        self.update_metadata()
        third = self.stage(MAR)
        result = self.load(third)
        self.assertEqual((result["inserted"], result["closed"]), (0, 0))
        renamed = self.versions()
        for previous, current in zip((before, after), renamed, strict=True):
            self.assertEqual(current[:5], previous[:5])
            self.assertEqual(current[5:], ("Corrected deposit", previous[6], previous[7], str(third), None))
        for snapshot in (third, second, first):
            self.assertEqual(self.load(snapshot)["status"], "REPLAYED")
        self.assertEqual(self.versions(), renamed)

    def test_backdated_hierarchy_rejected_without_audit_or_partial_history(self):
        self.load(self.stage(FEB))
        prior = self.versions()
        self.labels["hierarchy"][date(2025, 1, 15)] = {"group": "OTHER", "category": "OTHER"}
        self.update_metadata()
        snapshot = self.stage(MAR)
        with self.assertRaisesRegex(CatalogueLoadError, "restatement|Retroactive"):
            self.load(snapshot)
        self.assertEqual(self.versions(), prior)
        self.assertIsNone(self.conn.execute("SELECT 1 FROM audit.product_dimension_load WHERE snapshot_id=%s",
                                            (snapshot,)).fetchone())
