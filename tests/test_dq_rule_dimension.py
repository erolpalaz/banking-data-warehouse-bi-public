import os
import tempfile
import unittest
from pathlib import Path

import psycopg
import yaml

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.dq_rule import RuleCatalogueError, load_dq_rules, rule_rows
from banking_dw.migrations import migrate

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "metadata/data_quality_rules.yml"
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


class RuleCatalogueTest(unittest.TestCase):
    def test_all_codes_and_blocking_policies(self):
        rows = rule_rows(yaml.safe_load(CATALOGUE.read_text(encoding="utf-8")))
        self.assertEqual(len({r[0] for r in rows}), 66)
        self.assertEqual({(r[6], r[7], r[8]) for r in rows},
                         {("Critical", 5, True), ("High", 3, None), ("Medium", 1, False)})

    def test_duplicate_rule_rejected(self):
        catalogue = yaml.safe_load(CATALOGUE.read_text(encoding="utf-8"))
        catalogue["rules"].append(catalogue["rules"][0])
        with self.assertRaises(RuleCatalogueError):
            rule_rows(catalogue)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class RuleDimensionTest(unittest.TestCase):
    def test_catalogue_replay_conflict_rollback_and_version_history(self):
        with psycopg.connect(os.environ["BANKING_TEST_DSN"], autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")
            with conn.transaction(force_rollback=True), tempfile.TemporaryDirectory() as tmp:
                catalogue = yaml.safe_load(CATALOGUE.read_text(encoding="utf-8"))
                first = load_dq_rules(conn, CATALOGUE)
                self.assertEqual(first["matched"], len(catalogue["rules"]))
                query = "SELECT * FROM dw.dim_dq_rule ORDER BY dq_rule_key"
                before = conn.execute(query).fetchall()
                self.assertEqual(load_dq_rules(conn, CATALOGUE), {"matched": 66, "inserted": 0})
                self.assertEqual(conn.execute(query).fetchall(), before)
                self.assertEqual([r[:2] for r in before[:2]], [(-1, "NOT_APPLICABLE"), (0, "UNKNOWN")])
                path = Path(tmp) / "rules.yml"
                # The second row conflicts after the first insert. Both must roll back.
                catalogue["rules"] = catalogue["rules"][:2]
                catalogue["rules"][0]["rule_version"] = 2
                catalogue["threshold_profiles"]["zero_failures"]["value"] = 1
                path.write_text(yaml.safe_dump(catalogue), encoding="utf-8")
                with self.assertRaises(RuleCatalogueError):
                    load_dq_rules(conn, path)
                self.assertEqual(conn.execute(query).fetchall(), before)
                catalogue["rules"][1]["rule_version"] = 2
                path.write_text(yaml.safe_dump(catalogue), encoding="utf-8")
                self.assertEqual(load_dq_rules(conn, path)["inserted"], 2)
                after = conn.execute(query).fetchall()
                self.assertEqual(after[:-2], before)
                self.assertEqual(conn.execute("""
                    SELECT rule_version, threshold_definition->>'value' FROM dw.dim_dq_rule
                    WHERE rule_code='CON-001' ORDER BY rule_version
                """).fetchall(), [(1, "0"), (2, "1")])
