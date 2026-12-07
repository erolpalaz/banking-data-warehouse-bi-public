"""Prepare and verify the synthetic REC-007 KPI-005 cases in postgres-test."""

from datetime import timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.loan import load_loan
from banking_dw.loan_monthly import load_loan_monthly
from banking_dw.migrations import migrate
from prepare_executive_kpi002 import BLOCKED_DATE, ROOT, TRUSTED_DATE, seed_loan_dimensions, stage


BANK = "SYN-REC007-KPI005-NPL"
FX_PREFIX = "SYN-KPI005-FX-"
HEALTHY_DATE = TRUSTED_DATE - timedelta(days=30)
NPL_DUE_DATE = TRUSTED_DATE - timedelta(days=90)
ORIGIN = NPL_DUE_DATE - timedelta(days=1)
MATURITY = (TRUSTED_DATE + timedelta(days=62)).isoformat()


def seed_portfolio(conn):
    seed_loan_dimensions(conn, bank=BANK, day=ORIGIN)
    contracts = (("SYN-90", 100), ("SYN-89", 300))
    loans = [
        dict(loan_id=key, customer_id="SYN-C", product_code="SYN-PERSONAL", branch_code="SYN-B01",
             currency_code="TRY", disbursement_date=ORIGIN.isoformat(), disbursed_principal=principal,
             maturity_date=MATURITY, loan_status="ACTIVE")
        for key, principal in contracts
    ]
    events = [
        dict(loan_id=key, event_timestamp=f"{ORIGIN}T09:00:00+03:00",
             event_type="DISBURSED", principal_writeoff=0)
        for key, _ in contracts
    ]
    installments = [
        dict(loan_id=key, installment_no=number, due_date=due, scheduled_principal=principal,
             scheduled_interest=0)
        for key, number, due, principal in (
            ("SYN-90", 1, NPL_DUE_DATE.isoformat(), 25), ("SYN-90", 2, MATURITY, 75),
            ("SYN-89", 1, (NPL_DUE_DATE + timedelta(days=1)).isoformat(), 300),
        )
    ]
    snapshots = {}
    inserted = 0
    for offset in range((TRUSTED_DATE - ORIGIN).days + 1):
        day = ORIGIN + timedelta(days=offset)
        loan = stage(conn, "loan", loans, bank=BANK, day=day)
        event = stage(conn, "loan_status_event", events if day == ORIGIN else [], bank=BANK, day=day)
        load_loan(conn, loan, event)
        stage(conn, "loan_installment", installments if day == ORIGIN else [], bank=BANK, day=day)
        for dataset in ("loan_payment", "loan_payment_allocation"):
            stage(conn, dataset, [], bank=BANK, day=day)
        if day in (HEALTHY_DATE, TRUSTED_DATE):
            snapshots[day] = loan
            inserted += load_loan_monthly(conn, loan)["inserted"]
    return snapshots, inserted


def seed_decisions(conn, snapshots):
    inserted = 0
    for case, pinned_day in (("FIRST", None), ("HEALTHY", HEALTHY_DATE), ("PRIOR", TRUSTED_DATE)):
        fx_source = FX_PREFIX + case
        decisions = [(BLOCKED_DATE, "BLOCKED", {})]
        if pinned_day is not None:
            decisions.insert(0, (pinned_day, "PASS", {"src_loan": {"snapshot": snapshots[pinned_day]}}))
        for day, decision, evidence in decisions:
            inserted += conn.execute(
                """
                INSERT INTO audit.publish_decision (
                    decision_id, data_product_code, as_of_date, request, evidence,
                    decision, blocking_rule_codes, warning_rule_codes,
                    reconciliation_status, freshness_status
                )
                VALUES (%s, 'mart_executive_kpi_monthly', %s, %s, %s, %s, %s, '{}', 'TEST', 'TEST')
                ON CONFLICT (decision_id) DO NOTHING
                """,
                (uuid5(NAMESPACE_URL, f"banking-dw/rec007-kpi005/{fx_source}/{day}"), day,
                 Jsonb({"src_loan": [BANK], "src_fx_rate": [fx_source]}),
                 Jsonb({"fixture": BANK, **evidence}), decision,
                 ["SOURCE_LOAD"] if decision == "BLOCKED" else []),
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
            SELECT bank_source, fx_source, latest_decision, trusted_as_of_date,
                   gross_loan_balance_try, npl_balance_try,
                   npl_balance_try / NULLIF(gross_loan_balance_try, 0) AS reference_npl_ratio
            FROM audit.executive_trusted_kpis
            WHERE bank_source = %s ORDER BY fx_source
            """,
            (BANK,),
        ).fetchall()
        expected = [
            (BANK, FX_PREFIX + "FIRST", "BLOCKED", None, None, None, None),
            (BANK, FX_PREFIX + "HEALTHY", "BLOCKED", HEALTHY_DATE, 400, 0, 0),
            (BANK, FX_PREFIX + "PRIOR", "BLOCKED", TRUSTED_DATE, 400, 100, Decimal("0.25")),
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 KPI-005 SQL fixture mismatch: {rows!r}")
    print(f"fact_inserts={fact_inserts} decision_inserts={decision_inserts}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
