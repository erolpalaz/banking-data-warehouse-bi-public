"""Prepare and verify the synthetic REC-007 KPI-008 cases in postgres-test."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.account import load_account
from banking_dw.account_balance import load_account_balances
from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.loan import load_loan
from banking_dw.loan_monthly import load_loan_monthly
from banking_dw.migrations import migrate
from prepare_executive_kpi002 import BLOCKED_DATE, ROOT, TRUSTED_DATE, seed_loan_dimensions, stage


BANK = "SYN-REC007-KPI008-GROWTH"
FX_PREFIX = "SYN-KPI008-FX-"
PREVIOUS = date(2025, 10, 31)
OLDER = date(2025, 9, 30)


def seed_loans(conn):
    contracts = (("SYN-BASE", PREVIOUS, 200), ("SYN-NEW", TRUSTED_DATE, 50))
    maturity = "2026-12-31"
    snapshots = {}
    inserted = 0
    for offset in range((TRUSTED_DATE - PREVIOUS).days + 1):
        day = PREVIOUS + timedelta(days=offset)
        loan = stage(conn, "loan", [
            dict(loan_id=key, customer_id="SYN-C", product_code="SYN-PERSONAL", branch_code="SYN-B01",
                 currency_code="TRY", disbursement_date=start.isoformat(), disbursed_principal=principal,
                 maturity_date=maturity, loan_status="ACTIVE")
            for key, start, principal in contracts if start <= day
        ], bank=BANK, day=day)
        event = stage(conn, "loan_status_event", [
            dict(loan_id=key, event_timestamp=f"{start}T09:00:00+03:00",
                 event_type="DISBURSED", principal_writeoff=0)
            for key, start, _ in contracts if start == day
        ], bank=BANK, day=day)
        load_loan(conn, loan, event)
        stage(conn, "loan_installment", [
            dict(loan_id=key, installment_no=1, due_date=maturity,
                 scheduled_principal=principal, scheduled_interest=0)
            for key, start, principal in contracts if start == day
        ], bank=BANK, day=day)
        for dataset in ("loan_payment", "loan_payment_allocation"):
            stage(conn, dataset, [], bank=BANK, day=day)
        if day in (PREVIOUS, TRUSTED_DATE):
            snapshots[day] = loan
            inserted += load_loan_monthly(conn, loan)["inserted"]
    return snapshots, inserted


def seed_deposits(conn):
    accounts = ("SYN-POSITIVE", "SYN-ZERO", "SYN-REVISION")
    day = PREVIOUS.isoformat()
    load_account(
        conn,
        stage(conn, "account", [
            dict(account_id=key, customer_id="SYN-C", currency_code="TRY",
                 product_code="SYN-DEMAND", opened_at=day, closed_at=None,
                 account_status="ACTIVE", is_technical=False) for key in accounts
        ], bank=BANK, day=PREVIOUS),
        stage(conn, "account_branch_history", [
            dict(account_id=key, branch_code="SYN-B01", valid_from=day, valid_to=None) for key in accounts
        ], bank=BANK, day=PREVIOUS),
    )
    snapshots = {}
    inserted = 0
    for label, day, revision, account, amount in (
        ("previous", PREVIOUS, 1, "SYN-POSITIVE", 100),
        ("previous-zero", PREVIOUS, 2, "SYN-ZERO", 0),
        ("previous-revision", PREVIOUS, 3, "SYN-REVISION", 50),
        ("current", TRUSTED_DATE, 1, "SYN-POSITIVE", 150),
        ("current-zero", TRUSTED_DATE, 2, "SYN-ZERO", 0),
        ("blocked", BLOCKED_DATE, 1, "SYN-POSITIVE", 999),
    ):
        snapshot = stage(conn, "daily_account_balance", [
            dict(account_id=account, currency_code="TRY", balance_date=day.isoformat(),
                 ledger_balance=amount, available_balance=amount),
        ], bank=BANK, day=day, revision=revision)
        inserted += load_account_balances(conn, snapshot)["inserted"]
        snapshots[label] = snapshot
    return snapshots, inserted


def seed_decisions(conn, loans, deposits):
    cases = {
        "FIRST": [],
        "GAP": [(OLDER, "PASS", None), (PREVIOUS, "BLOCKED", None), (TRUSTED_DATE, "PASS", "current")],
        "LATE-CLOSE": [(PREVIOUS, "PASS", "previous"), (PREVIOUS, "BLOCKED", "previous-zero"),
                       (TRUSTED_DATE, "PASS", "current")],
        "MISSING-CURRENT": [(PREVIOUS, "PASS", "previous"), (TRUSTED_DATE, "PASS", None)],
        "RETAINED": [(PREVIOUS, "PASS", "previous-zero"), (PREVIOUS, "WARN", "previous"),
                     (TRUSTED_DATE, "PASS", "current"), (PREVIOUS, "PASS", "previous-revision")],
        "ZERO-CURRENT": [(PREVIOUS, "PASS", "previous"), (TRUSTED_DATE, "PASS", "current-zero")],
        "ZERO-PREVIOUS": [(PREVIOUS, "PASS", "previous-zero"), (TRUSTED_DATE, "PASS", "current")],
    }
    inserted = 0
    for case, history in cases.items():
        fx_source = FX_PREFIX + case
        for order, (day, decision, deposit) in enumerate([*history, (BLOCKED_DATE, "BLOCKED", "blocked")]):
            as_of = day
            request = {"src_loan": [BANK], "src_fx_rate": [fx_source]}
            if case == "LATE-CLOSE":
                request = {"src_loan": [BANK, day.isoformat()],
                           "src_daily_account_balance": [BANK, day.isoformat()],
                           "src_fx_rate": [fx_source, day.isoformat()]}
                if day != BLOCKED_DATE:
                    as_of = day + timedelta(days=2)
            evidence = {"fixture": BANK}
            if deposit is not None:
                evidence["src_daily_account_balance"] = {"snapshot": deposits[deposit]}
            if decision != "BLOCKED" and day in loans:
                evidence["src_loan"] = {"snapshot": loans[day]}
            inserted += conn.execute(
                """
                INSERT INTO audit.publish_decision (
                    decision_id, data_product_code, as_of_date, request, evidence,
                    decision, blocking_rule_codes, warning_rule_codes,
                    reconciliation_status, freshness_status, decided_at
                )
                VALUES (%s, 'mart_executive_kpi_monthly', %s, %s, %s, %s, %s, '{}', 'TEST', 'TEST',
                        timestamptz '2026-01-01 00:00:00+00' + %s * interval '1 second')
                ON CONFLICT (decision_id) DO NOTHING
                """,
                (uuid5(NAMESPACE_URL, f"banking-dw/rec007-kpi008/{fx_source}/{order}"), as_of,
                 Jsonb(request), Jsonb(evidence),
                 decision, ["SOURCE_LOAD"] if decision == "BLOCKED" else [], order),
            ).rowcount
    return inserted


def main():
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn, conn.transaction():
        verify_test_connection(conn, cluster)
        if conn.info.host != "localhost" or conn.info.port != 55432:
            raise SystemExit("REC-007 requires localhost:55432")
        migrate(conn, ROOT / "sql/migrations")
        seed_loan_dimensions(conn, bank=BANK, day=PREVIOUS, extra_products=(
            {"product_code": "SYN-DEMAND", "product_family": "DEPOSIT"},
        ))
        loans, loan_inserts = seed_loans(conn)
        deposits, deposit_inserts = seed_deposits(conn)
        decision_inserts = seed_decisions(conn, loans, deposits)
        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, trusted_as_of_date, previous_trusted_as_of_date,
                   total_deposits_try, previous_deposits_try,
                   total_deposits_try - previous_deposits_try AS deposits_change_try,
                   (total_deposits_try - previous_deposits_try) / NULLIF(previous_deposits_try, 0) AS deposit_growth,
                   current_growth_loan_balance_try, previous_growth_loan_balance_try,
                   current_growth_loan_balance_try - previous_growth_loan_balance_try AS loan_change_try,
                   (current_growth_loan_balance_try - previous_growth_loan_balance_try)
                       / NULLIF(previous_growth_loan_balance_try, 0) AS loan_growth
            FROM audit.executive_trusted_kpis
            WHERE bank_source = %s ORDER BY fx_source
            """,
            (BANK,),
        ).fetchall()
        loan_growth = (250, 200, 50, Decimal("0.25"))
        expected = [
            ("FIRST", *(None,) * 10),
            ("GAP", TRUSTED_DATE, None, 150, None, None, None, 250, None, None, None),
            ("LATE-CLOSE", TRUSTED_DATE + timedelta(days=2), PREVIOUS,
             150, 100, 50, Decimal("0.5"), *loan_growth),
            ("MISSING-CURRENT", TRUSTED_DATE, PREVIOUS, None, 100, None, None, *loan_growth),
            ("RETAINED", TRUSTED_DATE, PREVIOUS, 150, 100, 50, Decimal("0.5"), *loan_growth),
            ("ZERO-CURRENT", TRUSTED_DATE, PREVIOUS, 0, 100, -100, -1, *loan_growth),
            ("ZERO-PREVIOUS", TRUSTED_DATE, PREVIOUS, 150, 0, 150, None, *loan_growth),
        ]
        if rows != [(BANK, FX_PREFIX + case, "BLOCKED", *values) for case, *values in expected]:
            raise RuntimeError(f"REC-007 KPI-008 SQL fixture mismatch: {rows!r}")
    print(f"fact_inserts={loan_inserts + deposit_inserts} decision_inserts={decision_inserts}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
