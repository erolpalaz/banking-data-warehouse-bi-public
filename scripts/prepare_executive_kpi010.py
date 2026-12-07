"""Prepare and verify five synthetic REC-007 quality runs in postgres-test."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.dq_result import load_dq_results
from banking_dw.dq_rule import load_dq_rules
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate


ROOT = Path(__file__).resolve().parents[1]
EXTRACT_DATE = date(2025, 11, 30)
BRANCH = "SYN-REC007-KPI010-BRANCH"
CUSTOMER = "SYN-REC007-KPI010-CUSTOMER"
CASES = (
    (BRANCH, "src_branch", 1, (("REF-002", 2, 1), ("REC-001", 1, 1)),
     (2, 10, Decimal("25.00"), "BLOCKED", ["REC-001", "REF-002"])),
    (CUSTOMER, "src_customer", 1, (("CUS-002", 1000, 2), ("CUS-003", 1000, 1), ("MET-001", 100, 5)),
     (3, 9, Decimal("99.30"), "BLOCKED", ["CUS-002"])),
    (CUSTOMER, "src_customer", 2, (("CUS-002", 1000, 0), ("CUS-003", 1000, 1), ("MET-001", 100, 6)),
     (3, 9, Decimal("99.30"), "WARN", None)),
    (CUSTOMER, "src_customer", 3, (("CUS-002", 1000, 0), ("REC-001", 1, 0)),
     (2, 10, Decimal("100.00"), "PASS", None)),
    (CUSTOMER, "src_customer", 4, (("CUS-002", 0, 0),),
     (0, 0, None, None, None)),
)


def main():
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn, conn.transaction():
        verify_test_connection(conn, cluster)
        migrate(conn, ROOT / "sql/migrations")
        load_dq_rules(conn, ROOT / "metadata/data_quality_rules.yml")
        inserted = 0
        expected = []
        for source, dataset, revision, results, score in CASES:
            run = ingest_snapshot(
                conn, source=source, dataset=dataset, extract_date=EXTRACT_DATE,
                revision=revision, content=b"", allowed_datasets={dataset},
            )
            # Replay has its own audit run. Evaluations belong to the original snapshot run.
            run_id, = conn.execute(
                "SELECT pipeline_run_id FROM raw.snapshot WHERE snapshot_id=%s",
                (run["snapshot_id"],),
            ).fetchone()
            evaluations = [
                dict(rule_code=code, rule_version=1, records_evaluated=evaluated, records_failed=failed)
                for code, evaluated, failed in results
            ]
            inserted += load_dq_results(conn, run_id, EXTRACT_DATE, evaluations)["inserted"]
            expected.append((source, dataset, EXTRACT_DATE, revision, str(run_id), *score))
        rows = conn.execute(
            """
            SELECT run.source_system, score.dataset_code, run.source_extract_date, run.revision,
                   score.pipeline_run_id::text, score.evaluated_rule_count, score.evaluated_weight,
                   score.quality_score_pct, score.publish_decision, score.blocking_rule_codes
            FROM analytics_test.kpi_010_data_quality_score score
            JOIN audit.pipeline_run run USING (pipeline_run_id, dataset_code)
            WHERE score.is_synthetic AND run.source_system IN (%s, %s)
            ORDER BY run.source_system, score.dataset_code, run.source_extract_date, run.revision, score.pipeline_run_id
            """,
            (BRANCH, CUSTOMER),
        ).fetchall()
        if rows != expected:
            raise RuntimeError(f"REC-007 KPI-010 SQL fixture mismatch: {rows!r}")
    print(json.dumps({"fact_inserts": inserted, "rows": rows}, default=str))


if __name__ == "__main__":
    main()
