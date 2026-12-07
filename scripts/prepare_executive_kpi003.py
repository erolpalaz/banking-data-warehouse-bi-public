"""Prepare and verify the synthetic REC-007 KPI-003 cases in postgres-test."""

from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.account import load_account
from banking_dw.account_balance import load_account_balances
from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.migrations import migrate
from prepare_executive_kpi002 import BLOCKED_DATE, ROOT, TRUSTED_DATE, seed_loans, stage


BANK = "SYN-REC007-KPI003-RATIO"
FX_PREFIX = "SYN-KPI003-FX-"


def seed_deposits(conn):
    day = TRUSTED_DATE.isoformat()
    amounts = (("SYN-POSITIVE", 200), ("SYN-ZERO", 0))
    load_account(
        conn,
        stage(conn, "account", [
            dict(account_id=account, customer_id="SYN-C", currency_code="TRY",
                 product_code="SYN-DEMAND", opened_at=day, closed_at=None,
                 account_status="ACTIVE", is_technical=False)
            for account, _ in amounts
        ], bank=BANK),
        stage(conn, "account_branch_history", [
            dict(account_id=account, branch_code="SYN-B01", valid_from=day, valid_to=None)
            for account, _ in amounts
        ], bank=BANK),
    )
    snapshots = []
    inserted = 0
    # Each selected revision represents a different set of reporting accounts.
    # The PRIOR decision deliberately keeps revision 1 after revision 2 is loaded.
    for revision, (account, amount) in enumerate(amounts, start=1):
        snapshot = stage(conn, "daily_account_balance", [
            dict(account_id=account, currency_code="TRY", balance_date=day,
                 ledger_balance=amount, available_balance=amount),
        ], bank=BANK, revision=revision)
        inserted += load_account_balances(conn, snapshot)["inserted"]
        snapshots.append(snapshot)
    later = stage(conn, "daily_account_balance", [
        dict(account_id="SYN-POSITIVE", currency_code="TRY", balance_date=BLOCKED_DATE.isoformat(),
             ledger_balance=500, available_balance=450),
    ], bank=BANK, day=BLOCKED_DATE)
    inserted += load_account_balances(conn, later)["inserted"]
    positive, zero = snapshots
    return positive, zero, later, inserted


def seed_decisions(conn, loan, positive, zero, later):
    inserted = 0
    for case, evidence in (
        ("FIRST", None),
        # Deliberately inconsistent evidence to exercise the trusted month-end check.
        ("MISMATCHED-MONTH", {"src_loan": {"snapshot": loan}, "src_daily_account_balance": {"snapshot": later}}),
        ("MISSING-DEPOSIT", {"src_loan": {"snapshot": loan}}),
        ("MISSING-LOAN", {"src_daily_account_balance": {"snapshot": positive}}),
        ("PRIOR", {"src_loan": {"snapshot": loan}, "src_daily_account_balance": {"snapshot": positive}}),
        ("ZERO", {"src_loan": {"snapshot": loan}, "src_daily_account_balance": {"snapshot": zero}}),
    ):
        fx_source = FX_PREFIX + case
        decisions = [(BLOCKED_DATE, "BLOCKED", {})]
        if evidence is not None:
            decisions.insert(0, (TRUSTED_DATE, "PASS", evidence))
        for day, decision, snapshots in decisions:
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
                (uuid5(NAMESPACE_URL, f"banking-dw/rec007-kpi003/{fx_source}/{day}"), day,
                 Jsonb({"src_loan": [BANK], "src_fx_rate": [fx_source]}),
                 Jsonb({"fixture": BANK, **snapshots}), decision,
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
        loan, loan_inserts = seed_loans(
            conn, bank=BANK, extra_products=({"product_code": "SYN-DEMAND", "product_family": "DEPOSIT"},),
        )
        positive, zero, later, deposit_inserts = seed_deposits(conn)
        decision_inserts = seed_decisions(conn, loan, positive, zero, later)
        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, trusted_as_of_date,
                   gross_loan_balance_try, total_deposits_try,
                   gross_loan_balance_try / NULLIF(total_deposits_try, 0) AS reference_loan_to_deposit_ratio
            FROM audit.executive_trusted_kpis
            WHERE bank_source = %s ORDER BY fx_source
            """,
            (BANK,),
        ).fetchall()
        gross = Decimal("275.25")
        expected = [
            ("FIRST", None, None, None, None),
            ("MISMATCHED-MONTH", TRUSTED_DATE, gross, None, None),
            ("MISSING-DEPOSIT", TRUSTED_DATE, gross, None, None),
            ("MISSING-LOAN", TRUSTED_DATE, None, Decimal("200"), None),
            ("PRIOR", TRUSTED_DATE, gross, Decimal("200"), Decimal("1.37625")),
            ("ZERO", TRUSTED_DATE, gross, Decimal("0"), None),
        ]
        if rows != [(BANK, FX_PREFIX + case, "BLOCKED", *values) for case, *values in expected]:
            raise RuntimeError(f"REC-007 KPI-003 SQL fixture mismatch: {rows!r}")
    print(f"fact_inserts={loan_inserts + deposit_inserts} decision_inserts={decision_inserts}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
