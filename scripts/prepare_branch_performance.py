"""Prepare the synthetic Branch Performance REC-007 cases in postgres-test."""

import json
from datetime import date
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import psycopg

from banking_dw.account import load_account
from banking_dw.account_balance import load_account_balances
from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.dq_result import load_dq_results
from banking_dw.dq_rule import load_dq_rules
from banking_dw.fx_rate import load_fx_rates
from banking_dw.migrations import migrate
from banking_dw.publication import BRANCH_FEEDS, decide_branch
from prepare_executive_kpi002 import METADATA, ROOT, TRUSTED_DATE, seed_loans, stage


BANK = "SYN-REC007-BRANCH"
FIRST_FX = f"{BANK}-FIRST"
TRUSTED_FX = f"{BANK}-FX"
TRUSTED_DECISION_DATE = date(2025, 12, 1)
BLOCKED_DATE = date(2025, 12, 31)


def seed_financials(conn):
    loan, loan_inserts = seed_loans(
        conn, bank=BANK, extra_products=({"product_code": "SYN-DEMAND", "product_family": "DEPOSIT"},),
        extra_branches=({"branch_code": "SYN-B02", "region_code": "SYN-R2"},),
    )
    start = TRUSTED_DATE.isoformat()
    branches = stage(conn, "branch", [
        dict(branch_code=code, region_code=region, valid_from=start, valid_to=None)
        for code, region in (("SYN-B01", "SYN-R1"), ("SYN-B02", "SYN-R2"))
    ], bank=BANK)
    accounts = stage(conn, "account", [
        dict(account_id=code, customer_id="SYN-C", product_code="SYN-DEMAND", currency_code="TRY",
             opened_at=start, closed_at=None, account_status="ACTIVE", is_technical=technical)
        for code, technical in (("SYN-DEP-A", False), ("SYN-DEP-B", False), ("SYN-TECH", True))
    ], bank=BANK)
    history = stage(conn, "account_branch_history", [
        dict(account_id=code, branch_code=branch, valid_from=start, valid_to=None)
        for code, branch in (("SYN-DEP-A", "SYN-B01"), ("SYN-DEP-B", "SYN-B02"), ("SYN-TECH", "SYN-B01"))
    ], bank=BANK)
    load_account(conn, accounts, history)
    balances = [
        dict(account_id=code, balance_date=start, currency_code="TRY",
             ledger_balance=amount, available_balance=amount)
        for code, amount in (("SYN-DEP-A", 125.10), ("SYN-DEP-B", 88.40), ("SYN-TECH", 500))
    ]
    original = stage(conn, "daily_account_balance", balances, bank=BANK)
    selected = stage(conn, "daily_account_balance", balances, bank=BANK, revision=2)
    balance_inserts = load_account_balances(conn, original)["inserted"]
    reused = load_account_balances(conn, selected)
    if (reused["matched"], reused["inserted"]) != (3, 0):
        raise RuntimeError("Expected the selected revision to reuse all three balance facts")
    fx = stage(conn, "fx_rate", [
        dict(rate_date=start, currency_code="TRY", rate_type_code="MID", rate_to_try=1,
             source_published_at=f"{start}T09:00:00+03:00")
    ], bank=TRUSTED_FX)
    fx_inserts = load_fx_rates(conn, fx)["inserted"]
    snapshots = dict(loan=loan, branch=branches, account=accounts, account_branch_history=history,
                     daily_account_balance=selected, fx_rate=fx)
    return snapshots, loan_inserts + balance_inserts + fx_inserts


def seed_decisions(conn, snapshots):
    load_dq_rules(conn, METADATA / "data_quality_rules.yml")
    for feed, rules in BRANCH_FEEDS.items():
        if feed == "daily_account_balance":
            rules = (*rules, "ACC-004")
        run, = conn.execute("SELECT pipeline_run_id FROM raw.snapshot WHERE snapshot_id = %s",
                            (snapshots[feed],)).fetchone()
        load_dq_results(conn, run, TRUSTED_DATE, [
            dict(rule_code=code, rule_version=1, records_evaluated=1, records_failed=0) for code in rules
        ])
    inserted = 0
    for fx, decision_date, extract_date, expected in (
        (FIRST_FX, BLOCKED_DATE, BLOCKED_DATE, "BLOCKED"),
        (TRUSTED_FX, TRUSTED_DECISION_DATE, TRUSTED_DATE, "PASS"),
        (TRUSTED_FX, BLOCKED_DATE, BLOCKED_DATE, "BLOCKED"),
    ):
        identity = uuid5(NAMESPACE_URL, f"banking-dw/rec007-branch/{fx}/{decision_date}")
        result = decide_branch(conn, identity, decision_date, BANK, fx, dict.fromkeys(BRANCH_FEEDS, extract_date))
        if result["decision"] != expected:
            raise RuntimeError(f"Expected {expected} for {fx} / {decision_date}: {result['blocking_rule_codes']}")
        inserted += result["inserted"]
    return inserted


def main():
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn, conn.transaction():
        verify_test_connection(conn, cluster)
        migrate(conn, ROOT / "sql/migrations")
        snapshots, fact_inserts = seed_financials(conn)
        decision_inserts = seed_decisions(conn, snapshots)
        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, latest_as_of_date, freshness_warning,
                   financial_month_end, branch_code, region_code, total_deposits_try, gross_loan_balance_try,
                   financial_data_warning
            FROM audit.branch_trusted_financials WHERE bank_source = %s
            ORDER BY bank_source, fx_source, branch_code
            """, (BANK,),
        ).fetchall()
        first = (BANK, FIRST_FX, "BLOCKED", BLOCKED_DATE, True)
        retained = (BANK, TRUSTED_FX, "BLOCKED", BLOCKED_DATE, True, TRUSTED_DATE)
        expected = [
            (*first, None, None, None, None, None, None),
            (*retained, "SYN-B01", "SYN-R1", Decimal("125.10"), Decimal("275.25"), False),
            (*retained, "SYN-B02", "SYN-R2", Decimal("88.40"), None, False),
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 Branch Performance SQL fixture mismatch: {rows!r}")
        with conn.transaction(force_rollback=True):
            conn.execute(
                """
                UPDATE dw.fact_loan_snapshot_monthly
                SET branch_key = (SELECT branch_key FROM dw.dim_branch WHERE source_system = %s
                                  AND branch_code = 'SYN-B02' AND effective_from = %s)
                WHERE load_batch_id = %s
                """, (BANK, TRUSTED_DATE, snapshots["loan"]),
            )
            mismatched = conn.execute(
                """
                SELECT branch_code, total_deposits_try, gross_loan_balance_try, financial_data_warning
                FROM audit.branch_trusted_financials WHERE bank_source = %s AND fx_source = %s
                ORDER BY branch_code
                """, (BANK, TRUSTED_FX),
            ).fetchall()
            if mismatched != [("SYN-B01", Decimal("125.10"), None, True),
                              ("SYN-B02", Decimal("88.40"), None, True)]:
                raise RuntimeError(f"Expected a visible warning and no loan balance on mismatch: {mismatched!r}")
    print(json.dumps({"fact_inserts": fact_inserts, "decision_inserts": decision_inserts, "rows": rows}, default=str))


if __name__ == "__main__":
    main()
