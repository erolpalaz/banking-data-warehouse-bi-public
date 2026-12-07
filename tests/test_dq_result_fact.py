import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import psycopg
import yaml

from dbt_test_support import ensure_dbt_built

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.dq_result import QualityResultError, _row_is_blocking, load_dq_results
from banking_dw.dq_rule import load_dq_rules
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
CATALOGUE = META / "data_quality_rules.yml"
RUN_DATE = date(2025, 2, 1)
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def result(code, evaluated, failed, version=1):
    return dict(rule_code=code, rule_version=version, records_evaluated=evaluated, records_failed=failed)


class QualityResultPolicyTest(unittest.TestCase):
    def test_threshold_at_boundary_and_explicit_schedule_outcome(self):
        rate = dict(type="failure_rate", operator="lte", value=0.001)
        self.assertFalse(_row_is_blocking("High", None, rate, result("CUS-003", 1000, 1)))
        self.assertTrue(_row_is_blocking("High", None, rate, result("CUS-003", 999, 1)))
        with self.assertRaisesRegex(QualityResultError, "must be a number"):
            _row_is_blocking("High", None, dict(rate, value="invalid"), result("CUS-003", 999, 1))
        schedule = dict(type="schedule")
        row = result("FRE-002", 1, 1)
        with self.assertRaises(QualityResultError):
            _row_is_blocking("High", None, schedule, row)
        self.assertTrue(_row_is_blocking("High", None, schedule, dict(row, threshold_exceeded=True)))
        self.assertFalse(_row_is_blocking("High", None, schedule, dict(row, threshold_exceeded=False)))
        with self.assertRaisesRegex(QualityResultError, "conflicts with the rule policy"):
            _row_is_blocking("Critical", True, {}, dict(row, threshold_exceeded=False))
        self.assertFalse(_row_is_blocking("Medium", False, {}, row))


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class QualityResultFactTest(unittest.TestCase):
    def connect(self):
        conn = psycopg.connect(os.environ["BANKING_TEST_DSN"], autocommit=True)
        self.addCleanup(conn.close)
        verify_test_connection(conn, test_cluster_id(ROOT))
        return conn

    def ingest(self, conn, source, content=b"", revision=1):
        return ingest_snapshot(conn, source=source, dataset="src_customer", extract_date=RUN_DATE,
                               revision=revision, content=content, allowed_datasets={"src_customer"})

    def test_golden_kpi_010_synthetic_weighted_score_and_publish_gate(self):
        conn = self.connect()
        migrate(conn, ROOT / "sql/migrations")
        ensure_dbt_built()
        with conn.transaction(force_rollback=True):
            load_dq_rules(conn, CATALOGUE)
            source = "SYN-DQ-SCORE-" + uuid4().hex

            def publish(revision, duplicate, invalid_count, metadata_failures, *, evaluate_reconciliation=False):
                rows = [
                    dict(customer_id=f"SYN-{0 if duplicate and index == 1 else index}",
                         customer_type="INDIVIDUAL", acquisition_date=RUN_DATE.isoformat(), city_code="34",
                         customer_status="INVALID" if 2 <= index < 2 + invalid_count else "ACTIVE")
                    for index in range(1000)
                ]
                run = self.ingest(conn, source, "\n".join(map(json.dumps, rows)).encode(), revision=revision)
                snapshot_id, run_id = run["snapshot_id"], run["pipeline_run_id"]
                staged = stage_snapshot(conn, snapshot_id, META)
                quarantined = 2 * duplicate + invalid_count
                self.assertEqual((staged["raw"], staged["accepted"], staged["quarantined"]),
                                 (1000, 1000 - quarantined, quarantined))
                failures = dict(conn.execute("""
                    SELECT code, count(*) FROM audit.quarantine_record,
                        unnest(failed_rule_codes) AS code WHERE snapshot_id=%s GROUP BY code
                """, (snapshot_id,)).fetchall())
                self.assertEqual((failures.get("CUS-002", 0), failures.get("CUS-003", 0)),
                                 (2 * duplicate, invalid_count))
                batch = [result("CUS-002", 1000, failures.get("CUS-002", 0)),
                         result("CUS-003", 1000, failures.get("CUS-003", 0)),
                         result("MET-001", 100, metadata_failures), result("REC-001", int(evaluate_reconciliation), 0)]
                self.assertEqual(load_dq_results(conn, run_id, RUN_DATE, batch),
                                 dict(status="PUBLISHED", inserted=4, matched=4))
                return run_id, snapshot_id, batch

            blocked, quarantine, blocked_batch = publish(1, duplicate=True, invalid_count=1, metadata_failures=5)
            warned, _, warned_batch = publish(2, duplicate=False, invalid_count=1, metadata_failures=6)
            high_blocked, _, _ = publish(3, duplicate=False, invalid_count=2, metadata_failures=3)
            passed, _, _ = publish(4, duplicate=False, invalid_count=0, metadata_failures=0,
                                   evaluate_reconciliation=True)
            unevaluated = self.ingest(conn, source, revision=5)["pipeline_run_id"]
            self.assertEqual(load_dq_results(conn, unevaluated, RUN_DATE, [result("CUS-002", 0, 0)]),
                             dict(status="PUBLISHED", inserted=1, matched=1))

            # The score weights rule-level pass rates. The gate uses the recorded policy outcomes.
            reference = """
                WITH rules AS (
                    SELECT rule_code, severity_weight, is_blocking_failure, status,
                           (records_evaluated - records_failed)::numeric / nullif(records_evaluated, 0) AS rate
                    FROM dw.fact_data_quality_result WHERE pipeline_run_id=%s AND dataset_code=%s
                )
                SELECT count(rate), coalesce(sum(severity_weight) FILTER (WHERE rate IS NOT NULL), 0),
                       100 * sum(severity_weight * rate)
                           / nullif(sum(severity_weight) FILTER (WHERE rate IS NOT NULL), 0),
                       CASE WHEN bool_or(is_blocking_failure) THEN 'BLOCKED'
                            WHEN bool_or(status='WARN') THEN 'WARN'
                            WHEN count(rate)>0 THEN 'PASS' END,
                       array_agg(rule_code ORDER BY rule_code) FILTER (WHERE is_blocking_failure)
                FROM rules
            """

            def score(run_id, dataset="src_customer"):
                return conn.execute(reference, (run_id, dataset)).fetchone()

            report_sql = """
                SELECT evaluated_rule_count, evaluated_weight, quality_score_pct,
                       publish_decision, blocking_rule_codes
                FROM analytics_test.kpi_010_data_quality_score
                WHERE pipeline_run_id=%s AND dataset_code=%s AND is_synthetic
            """

            def view_score(run_id, dataset="src_customer"):
                return conn.execute(report_sql, (run_id, dataset)).fetchone()

            # The critical loss of 0.010 weight in revision 1 is offset by 0.010 more warning loss in revision 2.
            blocked_expected = (3, 9, Decimal("99.30"), "BLOCKED", ["CUS-002"])
            warned_expected = (3, 9, Decimal("99.30"), "WARN", None)
            self.assertEqual(score(blocked), blocked_expected)
            self.assertEqual(score(warned), warned_expected)
            self.assertEqual(score(high_blocked), (3, 9, Decimal("99.60"), "BLOCKED", ["CUS-003"]))
            self.assertEqual(score(passed), (4, 14, Decimal("100.00"), "PASS", None))
            self.assertEqual(score(unevaluated), (0, 0, None, None, None))
            self.assertEqual(score(blocked, "src_account"), (0, 0, None, None, None))
            for run_id in (blocked, warned, high_blocked, passed, unevaluated):
                with self.subTest(run_id=run_id):
                    self.assertEqual(view_score(run_id), score(run_id))
            self.assertIsNone(view_score(blocked, "src_account"))
            presentation_rows = conn.execute("""
                SELECT source_system, source_extract_date, revision, pipeline_run_key,
                       blocking_rule_codes_text
                FROM analytics_test.kpi_010_data_quality_score
                WHERE pipeline_run_id IN (%s, %s)
                ORDER BY revision
            """, (blocked, warned)).fetchall()
            self.assertEqual(presentation_rows, [
                (source, RUN_DATE, 1, blocked, "CUS-002"),
                (source, RUN_DATE, 2, warned, None),
            ])

            lineage_sql = """
                SELECT rule_code, status, pass_rate, severity_weight, quarantine_snapshot_id::text,
                       dq_rule_key, run_date_key, loaded_at
                FROM dw.fact_data_quality_result WHERE pipeline_run_id=%s ORDER BY rule_code
            """
            lineage = conn.execute(lineage_sql, (blocked,)).fetchall()
            warning_lineage = conn.execute(lineage_sql, (warned,)).fetchall()
            self.assertEqual([row[:5] for row in lineage], [
                ("CUS-002", "FAIL", Decimal("0.998"), 5, quarantine),
                ("CUS-003", "WARN", Decimal("0.999"), 3, quarantine),
                ("MET-001", "WARN", Decimal("0.95"), 1, None),
                ("REC-001", "NOT_EVALUATED", None, 5, None),
            ])
            self.assertEqual([row[:5] for row in conn.execute(lineage_sql, (unevaluated,)).fetchall()], [
                ("CUS-002", "NOT_EVALUATED", None, 5, None),
            ])
            for run_id, batch in ((blocked, blocked_batch), (warned, warned_batch)):
                self.assertEqual(load_dq_results(conn, run_id, RUN_DATE, batch),
                                 dict(status="REPLAYED", inserted=0, matched=4))
            self.assertEqual(conn.execute(lineage_sql, (blocked,)).fetchall(), lineage)
            self.assertEqual(conn.execute(lineage_sql, (warned,)).fetchall(), warning_lineage)
            self.assertEqual(score(blocked), blocked_expected)
            self.assertEqual(score(warned), warned_expected)
            self.assertEqual(view_score(blocked), blocked_expected)
            self.assertEqual(view_score(warned), warned_expected)

            compiled = (ROOT / "dbt/target/compiled/banking_dw/tests"
                        / "rec_006_kpi_010_quality_score_reconciliation.sql").read_text(encoding="utf-8")
            run_ids = [blocked, warned, high_blocked, passed, unevaluated]

            def differences():
                return conn.execute(f"""
                    SELECT dataset_code, mart_rows FROM ({compiled}) AS rec
                    WHERE pipeline_run_id = ANY(%s::uuid[]) ORDER BY dataset_code
                """, (run_ids,)).fetchall()

            self.assertEqual(differences(), [])
            view = "analytics_test.kpi_010_data_quality_score"
            original = conn.execute("SELECT pg_get_viewdef(%s::regclass)", (view,)).fetchone()[0].rstrip(";\n ")
            dataset = "src_customer"
            mismatch = [(dataset, 1)]
            for label, run_id, target, values, copies, expected in (
                ("ratio boundary", blocked, dataset, (3, 9, Decimal("99.300001"), "BLOCKED", ["CUS-002"]), 1, []),
                ("score", blocked, dataset, (3, 9, Decimal("99.300002"), "BLOCKED", ["CUS-002"]), 1, mismatch),
                ("rule count", blocked, dataset, (4, *blocked_expected[1:]), 1, mismatch),
                ("weight", blocked, dataset, (3, 10, *blocked_expected[2:]), 1, mismatch),
                ("decision", warned, dataset, (*warned_expected[:3], "PASS", None), 1, mismatch),
                ("blocking rule", blocked, dataset, (*blocked_expected[:4], ["CUS-003"]), 1, mismatch),
                ("missing score", passed, dataset, (4, 14, None, "PASS", None), 1, mismatch),
                ("unevaluated score", unevaluated, dataset, (0, 0, 0, None, None), 1, mismatch),
                ("duplicate", blocked, dataset, blocked_expected, 2, [(dataset, 2)] * 2),
                ("wrong dataset", blocked, "src_account", blocked_expected, 1, [("src_account", 1), (dataset, None)]),
            ):
                with self.subTest(label=label), conn.transaction(force_rollback=True):
                    with psycopg.ClientCursor(conn) as cursor:
                        cursor.execute(f"""
                            CREATE OR REPLACE VIEW {view} AS SELECT * FROM ({original}) AS v
                            WHERE (pipeline_run_id, dataset_code) <> (%s::uuid, %s)
                            UNION ALL
                            SELECT true, run.pipeline_run_id, %s::text, %s::bigint, %s::bigint,
                                   %s::numeric, %s::text, %s::text[], run.source_system,
                                   run.source_extract_date, run.revision, run.pipeline_run_id::text,
                                   array_to_string(%s::text[], ', ')
                            FROM audit.pipeline_run run CROSS JOIN generate_series(1, %s)
                            WHERE run.pipeline_run_id = %s::uuid
                        """, (run_id, dataset, target, *values, values[-1], copies, run_id))
                    self.assertEqual(differences(), expected)
            self.assertEqual(differences(), [])

    def test_staging_evidence_version_history_and_atomic_conflict(self):
        conn = self.connect()
        migrate(conn, ROOT / "sql/migrations")
        with conn.transaction(force_rollback=True), tempfile.TemporaryDirectory() as tmp:
            load_dq_rules(conn, CATALOGUE)
            source = "SYN-DQ-" + uuid4().hex
            rows = [
                dict(customer_id=code, customer_type="INDIVIDUAL", acquisition_date="2025-02-01",
                     customer_status=status, city_code="34")
                for code, status in [("SYN-A", "INVALID"), ("SYN-A", "ACTIVE"), ("SYN-B", "ACTIVE")]
            ]
            content = "\n".join(map(json.dumps, rows)).encode()
            run = self.ingest(conn, source, content)
            snapshot = UUID(run["snapshot_id"])
            staged = stage_snapshot(conn, snapshot, META)
            self.assertEqual((staged["raw"], staged["accepted"], staged["quarantined"]), (3, 1, 2))
            failures = dict(conn.execute("""
                SELECT code, count(*) FROM audit.quarantine_record,
                    unnest(failed_rule_codes) AS code WHERE snapshot_id=%s GROUP BY code
            """, (snapshot,)).fetchall())
            self.assertEqual(failures, {"CUS-002": 2, "CUS-003": 1})
            run_id = run["pipeline_run_id"]
            with self.assertRaisesRegex(QualityResultError, "matching quarantine"):
                load_dq_results(conn, run_id, RUN_DATE, [result("CUS-002", 3, 1)])
            with self.assertRaisesRegex(QualityResultError, "does not apply"):
                load_dq_results(conn, run_id, RUN_DATE, [result("ACC-001", 3, 0)])
            with self.assertRaisesRegex(QualityResultError, "precedes"):
                load_dq_results(conn, run_id, date(2025, 1, 31), [result("REC-001", 3, 0)])
            with self.assertRaises(psycopg.errors.CheckViolation), conn.transaction():
                conn.execute("""
                    INSERT INTO dw.fact_data_quality_result
                        (pipeline_run_id, dataset_code, rule_code, dq_rule_key, run_date_key, records_evaluated,
                         records_failed, severity_weight, is_blocking_failure)
                    SELECT %s, 'src_customer', rule_code, dq_rule_key, 20250201, 3, 2, severity_weight, false
                    FROM dw.dim_dq_rule WHERE rule_code='CUS-002' AND rule_version=1
                """, (run_id,))
            batch = [result("CUS-002", 3, failures["CUS-002"]), result("CUS-003", 3, failures["CUS-003"]),
                     result("REC-001", 3, 0)]
            query = """
                SELECT f.rule_code, d.rule_version, f.records_evaluated, f.records_failed,
                       f.severity_weight, f.is_blocking_failure, f.status, f.quarantine_snapshot_id,
                       f.pass_rate, f.loaded_at
                FROM dw.fact_data_quality_result f JOIN dw.dim_dq_rule d USING (dq_rule_key)
                WHERE f.pipeline_run_id=%s ORDER BY f.rule_code
            """
            self.assertEqual(load_dq_results(conn, run_id, RUN_DATE, batch)["inserted"], 3)
            before = conn.execute(query, (run_id,)).fetchall()
            self.assertEqual([row[:8] for row in before], [
                ("CUS-002", 1, 3, 2, 5, True, "FAIL", snapshot),
                ("CUS-003", 1, 3, 1, 3, True, "FAIL", snapshot),
                ("REC-001", 1, 3, 0, 5, False, "PASS", None),
            ])
            self.assertAlmostEqual(before[0][8], Decimal(1) / 3)
            with self.assertRaisesRegex(psycopg.errors.RaiseException, "immutable"), conn.transaction():
                conn.execute("DELETE FROM dw.fact_data_quality_result WHERE pipeline_run_id=%s", (run_id,))

            catalogue = yaml.safe_load(CATALOGUE.read_text(encoding="utf-8"))
            rule = next(r for r in catalogue["rules"] if r["id"] == "CUS-002")
            catalogue["rules"] = [dict(rule, rule_version=2, severity="Medium")]
            new_catalogue = Path(tmp) / "rules.yml"
            new_catalogue.write_text(yaml.safe_dump(catalogue), encoding="utf-8")
            load_dq_rules(conn, new_catalogue)
            self.assertEqual(load_dq_results(conn, run_id, RUN_DATE, batch),
                             dict(status="REPLAYED", inserted=0, matched=3))
            with self.assertRaisesRegex(QualityResultError, "differs"):
                load_dq_results(conn, run_id, RUN_DATE,
                                [result("CON-001", 3, 0), result("CUS-002", 3, 2, version=2)])
            with self.assertRaisesRegex(QualityResultError, "date differs"):
                load_dq_results(conn, run_id, date(2025, 2, 2), [result("CON-001", 3, 0)])
            self.assertEqual(conn.execute(query, (run_id,)).fetchall(), before)
            replay_id = self.ingest(conn, source, content)["pipeline_run_id"]
            with self.assertRaisesRegex(QualityResultError, "original pipeline run"):
                load_dq_results(conn, replay_id, RUN_DATE, batch)

            next_id = self.ingest(conn, source, revision=2)["pipeline_run_id"]
            load_dq_results(conn, next_id, RUN_DATE, [result("CUS-002", 0, 0, version=2),
                                                    result("MET-001", 1, 1)])
            empty, warn = conn.execute(query, (next_id,)).fetchall()
            self.assertEqual(empty[:-1], ("CUS-002", 2, 0, 0, 1, False, "NOT_EVALUATED", None, None))
            self.assertEqual(warn[:-1], ("MET-001", 1, 1, 1, 1, False, "WARN", None, Decimal(0)))

    def test_concurrent_publication_inserts_once(self):
        conn = self.connect()
        migrate(conn, ROOT / "sql/migrations")
        load_dq_rules(conn, CATALOGUE)
        run_id = self.ingest(conn, "SYN-DQ-" + uuid4().hex)["pipeline_run_id"]
        batch = [result("CUS-003", 1000, 1)]
        ready = Barrier(2, timeout=30)

        def publish(_):
            with psycopg.connect(os.environ["BANKING_TEST_DSN"], autocommit=True) as worker:
                verify_test_connection(worker, test_cluster_id(ROOT))
                ready.wait()
                return load_dq_results(worker, run_id, RUN_DATE, batch)

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(publish, range(2)))
        self.assertEqual(sorted((r["status"], r["inserted"]) for r in outcomes),
                         [("PUBLISHED", 1), ("REPLAYED", 0)])
        self.assertEqual(conn.execute("""
            SELECT status, is_blocking_failure, pass_rate
            FROM dw.fact_data_quality_result WHERE pipeline_run_id=%s
        """, (run_id,)).fetchall(), [("WARN", False, Decimal("0.999"))])
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "results.json"
            source.write_text(json.dumps(batch), encoding="utf-8")
            cli = subprocess.run([
                sys.executable, "-m", "banking_dw.cli", "load-data-quality-results",
                "--pipeline-run-id", run_id, "--run-date", RUN_DATE.isoformat(),
                "--results", str(source), "--test-db",
            ], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(cli.returncode, 0, cli.stderr)
            self.assertEqual(json.loads(cli.stdout), dict(status="REPLAYED", inserted=0, matched=1))
