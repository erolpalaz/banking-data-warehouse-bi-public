"""Prepare and verify the synthetic REC-007 Portfolio Quality cases in postgres-test."""

import json
from datetime import timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.migrations import migrate
from banking_dw.publication import PORTFOLIO_PRODUCT
from prepare_executive_kpi005 import BANK, BLOCKED_DATE, HEALTHY_DATE, ROOT, TRUSTED_DATE, seed_portfolio


FX_PREFIX = "SYN-PORTFOLIO-FX-"
PASS_DATE = HEALTHY_DATE + timedelta(days=1)
WARN_DATE = TRUSTED_DATE + timedelta(days=1)


def seed_decisions(conn, snapshots):
    inserted = 0
    for case, decision_date, decision, close in (
        ("FIRST", BLOCKED_DATE, "BLOCKED", None),
        ("PASS", PASS_DATE, "PASS", HEALTHY_DATE),
        ("RETAINED", WARN_DATE, "WARN", TRUSTED_DATE),
        ("RETAINED", BLOCKED_DATE, "BLOCKED", None),
    ):
        fx_source = FX_PREFIX + case
        inserted += conn.execute(
            """
            INSERT INTO audit.publish_decision (
                decision_id, data_product_code, as_of_date, request, evidence,
                decision, blocking_rule_codes, warning_rule_codes,
                reconciliation_status, freshness_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'TEST', 'TEST')
            ON CONFLICT (decision_id) DO NOTHING
            """,
            (uuid5(NAMESPACE_URL, f"banking-dw/rec007-portfolio/{fx_source}/{decision_date}"),
             PORTFOLIO_PRODUCT, decision_date,
             Jsonb({"src_loan": [BANK, str(close or decision_date)],
                    "src_fx_rate": [fx_source, str(close or decision_date)]}),
             Jsonb({"fixture": "REC-007 Portfolio Quality",
                    "src_loan": {"snapshot": snapshots[close]} if close else {}}),
             decision, ["SOURCE_LOAD"] if decision == "BLOCKED" else [],
             ["SYNTHETIC_WARN"] if decision == "WARN" else []),
        ).rowcount
    return inserted


def main():
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn, conn.transaction():
        verify_test_connection(conn, cluster)
        if conn.info.host != "localhost" or conn.info.port != 55432:
            raise SystemExit("REC-007 requires localhost:55432")
        migrate(conn, ROOT / "sql/migrations")
        snapshots, fact_inserts = seed_portfolio(conn)
        decision_inserts = seed_decisions(conn, snapshots)
        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, latest_as_of_date, freshness_warning,
                   trusted_decision, trusted_as_of_date, portfolio_month_end, portfolio_data_warning,
                   gross_loan_balance_try, par30_balance_try, npl_balance_try,
                   par30_balance_try / NULLIF(gross_loan_balance_try, 0) AS par30_ratio,
                   npl_balance_try / NULLIF(gross_loan_balance_try, 0) AS npl_ratio
            FROM audit.portfolio_trusted_quality WHERE bank_source = %s
            ORDER BY bank_source, fx_source
            """, (BANK,),
        ).fetchall()
        expected = [
            (BANK, FX_PREFIX + "FIRST", "BLOCKED", BLOCKED_DATE, True,
             None, None, None, False, None, None, None, None, None),
            (BANK, FX_PREFIX + "PASS", "PASS", PASS_DATE, False,
             "PASS", PASS_DATE, HEALTHY_DATE, False, 400, 400, 0, 1, 0),
            (BANK, FX_PREFIX + "RETAINED", "BLOCKED", BLOCKED_DATE, True,
             "WARN", WARN_DATE, TRUSTED_DATE, False, 400, 400, 100, 1, Decimal("0.25")),
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 Portfolio Quality SQL fixture mismatch: {rows!r}")
    print(json.dumps({"fact_inserts": fact_inserts, "decision_inserts": decision_inserts, "rows": rows}, default=str))


if __name__ == "__main__":
    main()
