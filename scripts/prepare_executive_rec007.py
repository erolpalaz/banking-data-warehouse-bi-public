"""Seed the repeatable Desktop publication-status fixture in postgres-test only."""

from datetime import date
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.migrations import migrate

ROOT = Path(__file__).resolve().parents[1]
BANK = "SYN-REC007-BANK"
TRUSTED = "SYN-REC007-FX-PRIOR"
FIRST_BLOCK = "SYN-REC007-FX-FIRST"
JANUARY = date(2099, 1, 31)
FEBRUARY = date(2099, 2, 28)


def main() -> None:
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn:
        verify_test_connection(conn, cluster)
        if conn.info.host != "localhost" or conn.info.port != 55432:
            raise SystemExit("REC-007 requires localhost:55432")
        migrate(conn, ROOT / "sql/migrations")
        conn.autocommit = False
        inserted = 0
        for fx, day, decision in (
            (TRUSTED, JANUARY, "PASS"),
            (TRUSTED, FEBRUARY, "BLOCKED"),
            (FIRST_BLOCK, FEBRUARY, "BLOCKED"),
        ):
            decision_id = uuid5(NAMESPACE_URL, f"banking-dw/rec007/{fx}/{day}")
            inserted += conn.execute(
                """
                INSERT INTO audit.publish_decision (
                    decision_id, data_product_code, as_of_date, request, evidence,
                    decision, blocking_rule_codes, warning_rule_codes,
                    reconciliation_status, freshness_status
                )
                VALUES (%s, 'mart_executive_kpi_monthly', %s, %s,
                        '{"fixture":"SYN-REC007"}', %s, %s, '{}', 'TEST', 'TEST')
                ON CONFLICT (decision_id) DO NOTHING
                """,
                (
                    decision_id, day, Jsonb({"src_loan": [BANK], "src_fx_rate": [fx]}),
                    decision, ["SOURCE_LOAD"] if decision == "BLOCKED" else [],
                ),
            ).rowcount

        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, latest_as_of_date,
                   trusted_as_of_date, freshness_warning
            FROM audit.executive_publication_pointer
            WHERE bank_source = %s ORDER BY fx_source
            """,
            (BANK,),
        ).fetchall()
        expected = [
            (BANK, FIRST_BLOCK, "BLOCKED", FEBRUARY, None, True),
            (BANK, TRUSTED, "BLOCKED", FEBRUARY, JANUARY, True),
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 SQL fixture mismatch: {rows!r}")
    print(f"inserted={inserted}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
