import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import psycopg
import yaml

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.dq_result import load_dq_results
from banking_dw.dq_rule import load_dq_rules
from banking_dw.external_indicator import load_external_indicators
from banking_dw.indicator import load_indicators
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.publication import MACRO, REQUIRED, SECTOR, decide_sector
from banking_dw.staging import stage_snapshot
from test_indicator_dimension import synthetic_definition


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"


@unittest.skipUnless(os.getenv("BANKING_ALLOW_DB_TESTS") == "1", "Requires isolated PostgreSQL")
class SectorPublicationTest(unittest.TestCase):
    def test_concurrent_request_records_one_decision(self):
        cluster = test_cluster_id(ROOT)
        dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(dsn, autocommit=True) as conn:
            verify_test_connection(conn, cluster)
            migrate(conn, ROOT / "sql/migrations")
        decision_id, day = uuid4(), date(2025, 5, 1)
        source = "SYN-MISSING-" + decision_id.hex
        barrier = Barrier(2)

        def record():
            with psycopg.connect(dsn, autocommit=True) as conn:
                verify_test_connection(conn, cluster)
                barrier.wait(timeout=10)
                return decide_sector(conn, decision_id, day, source, day, source, day)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(record) for _ in range(2)]
            outcomes = [future.result() for future in futures]
        self.assertEqual(sorted(row["status"] for row in outcomes), ["RECORDED", "REPLAYED"])
        self.assertEqual({row["decision"] for row in outcomes}, {"BLOCKED"})

    def test_two_synthetic_feeds_versions_warnings_blocks_and_replay(self):
        with psycopg.connect(os.environ["BANKING_TEST_DSN"], autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")
            with conn.transaction(force_rollback=True), tempfile.TemporaryDirectory() as directory:
                source = "SYN-GATE-" + uuid4().hex
                sector = source + "-sector"
                as_of, macro_day = date(2025, 5, 2), date(2025, 5, 1)
                args = (as_of, source, macro_day, sector, as_of)
                path = Path(directory) / "indicators.yml"
                code = source + ":RATE"
                path.write_text(yaml.safe_dump({"indicators": [
                    synthetic_definition(indicator_code=code, effective_from="2025-01-01")
                ]}), encoding="utf-8")
                load_indicators(conn, path)
                load_dq_rules(conn, META / "data_quality_rules.yml")

                def load(dataset, revision, *, warning=False, stale=False):
                    name, day = (source, macro_day) if dataset == MACRO else (sector, as_of)
                    content = json.dumps(dict(indicator_code=code, observation_date="2025-04-30",
                                         revision_number=revision, observation_value=3, unit_code="PERCENT",
                                         published_at="2025-05-01T12:00:00Z", source_label="Synthetic")).encode()
                    run = ingest_snapshot(conn, source=name, dataset=dataset, extract_date=day,
                                          revision=revision, content=content, allowed_datasets={dataset})
                    stage_snapshot(conn, run["snapshot_id"], META)
                    load_external_indicators(conn, run["snapshot_id"])
                    results = [dict(rule_code=r, rule_version=1, records_evaluated=1000,
                                    records_failed=int(warning and r == "REF-009" or stale and r == "FRE-004"))
                               for r in REQUIRED]
                    if stale:
                        next(row for row in results if row["rule_code"] == "FRE-004")["threshold_exceeded"] = False
                    load_dq_results(conn, run["pipeline_run_id"], day, results)
                    return UUID(run["snapshot_id"])

                def pointer():
                    return conn.execute("""
                        SELECT latest_decision, freshness_warning, trusted_decision_id,
                               macro_snapshot_id, sector_snapshot_id
                        FROM audit.sector_publication_pointer WHERE macro_source=%s AND sector_source=%s
                    """, (source, sector)).fetchall()

                def observations():
                    return conn.execute("""
                        SELECT latest_decision, freshness_warning, observation_data_warning,
                               dataset_code, revision_number, observation_value
                        FROM audit.sector_trusted_observations WHERE macro_source=%s AND sector_source=%s
                        ORDER BY dataset_code
                    """, (source, sector)).fetchall()

                first = uuid4()
                macro_v1 = load(MACRO, 1)
                self.assertEqual(observations(), [])
                self.assertEqual(decide_sector(conn, first, *args)["decision"], "BLOCKED")
                self.assertEqual(pointer(), [("BLOCKED", True, None, None, None)])
                self.assertEqual(observations(), [("BLOCKED", True, False, None, None, None)])
                sector_v1 = load(SECTOR, 1)
                passed = uuid4()
                self.assertEqual(decide_sector(conn, passed, *args)["decision"], "PASS")
                self.assertEqual(pointer(), [("PASS", False, passed, macro_v1, sector_v1)])
                self.assertEqual(observations(), [("PASS", False, False, feed, 1, 3) for feed in (MACRO, SECTOR)])
                wrong_day = decide_sector(conn, uuid4(), as_of, source, as_of, sector, as_of)
                self.assertIn("FRE-004", wrong_day["blocking_rule_codes"])
                replay = decide_sector(conn, first, *args)
                self.assertEqual((replay["decision"], replay["status"], replay["inserted"]),
                                 ("BLOCKED", "REPLAYED", 0))
                with self.assertRaisesRegex(ValueError, "different request"):
                    decide_sector(conn, first, as_of, sector, macro_day, sector, as_of)
                self.assertEqual(pointer(), [("BLOCKED", True, passed, macro_v1, sector_v1)])
                sector_v2 = load(SECTOR, 2, warning=True)
                warn = decide_sector(conn, uuid4(), *args)
                self.assertEqual((warn["decision"], warn["warning_rule_codes"]), ("WARN", ["REF-009"]))
                trusted = (UUID(warn["decision_id"]), macro_v1, sector_v2)
                self.assertEqual(pointer(), [("WARN", False, *trusted)])
                decide_sector(conn, uuid4(), as_of, source, macro_day, sector + "-other", as_of)
                decide_sector(conn, uuid4(), macro_day, source, macro_day, sector, macro_day)
                self.assertEqual(pointer(), [("WARN", False, *trusted)])
                load(MACRO, 2, stale=True)
                failure = decide_sector(conn, uuid4(), *args)
                self.assertEqual((failure["decision"], failure["blocking_rule_codes"]), ("BLOCKED", ["FRE-004"]))
                self.assertEqual(pointer(), [("BLOCKED", True, *trusted)])
                self.assertEqual(observations(), [
                    ("BLOCKED", True, False, MACRO, 1, 3),
                    ("BLOCKED", True, False, SECTOR, 2, 3),
                ])
                with conn.transaction(force_rollback=True):
                    conn.execute("""
                        UPDATE dw.fact_external_indicator_observation SET observation_value=9
                        WHERE source_system=%s AND dataset_code=%s AND revision_number=2
                    """, (sector, SECTOR))
                    self.assertEqual(observations(), [("BLOCKED", True, True, None, None, None)])
                evidence, score = conn.execute("""
                    SELECT evidence,dq_score FROM audit.publish_decision WHERE decision_id=%s
                """, (failure["decision_id"],)).fetchone()
                self.assertGreater(score, 99)
                self.assertEqual((evidence[MACRO]["revision"], evidence[SECTOR]["revision"]), (2, 2))

                # A catalogue revision cannot silently remove a mandatory check from one feed.
                catalogue = yaml.safe_load((META / "data_quality_rules.yml").read_text(encoding="utf-8"))
                rule = next(row for row in catalogue["rules"] if row["id"] == "REF-009")
                catalogue["rules"] = [dict(rule, rule_version=2, target=SECTOR)]
                revised_path = Path(directory) / "revised_rules.yml"
                revised_path.write_text(yaml.safe_dump(catalogue), encoding="utf-8")
                load_dq_rules(conn, revised_path)
                revised = decide_sector(conn, uuid4(), *args)
                self.assertIn("REF-009", revised["blocking_rule_codes"])
                evidence, = conn.execute(
                    "SELECT evidence FROM audit.publish_decision WHERE decision_id=%s",
                    (revised["decision_id"],)
                ).fetchone()
                for dataset in (MACRO, SECTOR):
                    self.assertEqual(evidence[dataset]["rules"]["REF-009"][:2], [2, None])
