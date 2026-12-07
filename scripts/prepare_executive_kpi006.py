"""Prepare and verify the synthetic REC-007 KPI-006 cases in postgres-test."""

from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.account import load_account
from banking_dw.catalogue import load_catalogue
from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.customer import load_customer
from banking_dw.migrations import migrate
from banking_dw.transaction import load_transactions
from prepare_executive_kpi002 import BLOCKED_DATE, METADATA, ROOT, TRUSTED_DATE, stage


BANK_PREFIX = "SYN-REC007-KPI006-"
START = TRUSTED_DATE - timedelta(days=30)


def seed_dimensions(conn, bank, customers, *, additional_channels=()):
    day = START

    def snapshot(dataset, rows):
        return stage(conn, dataset, rows, bank=bank, day=day)

    load_currency(conn, snapshot("currency", [dict(currency_code="TRY", iso_numeric_code="949")]), METADATA)
    for kind, row in (
        ("product", dict(product_code="SYN-DEMAND", product_family="DEPOSIT")),
        ("branch", dict(branch_code="SYN-B01", region_code="TR-34")),
        ("channel", dict(channel_code="MOBILE", channel_class="DIGITAL", is_digital=True)),
        ("transaction_type", dict(transaction_type_code="SYN-TRANSFER", is_financial=True,
                                  is_kpi_eligible=True)),
    ):
        rows = (row, *additional_channels) if kind == "channel" else (row,)
        load_catalogue(conn, snapshot(kind, [
            dict(item, valid_from=str(day), valid_to=None) for item in rows
        ]), METADATA, kind)
    load_customer(conn, snapshot("customer", [
        dict(customer_id=key, acquisition_date=str(day), customer_type="INDIVIDUAL",
             city_code="34", customer_status="ACTIVE") for key in customers
    ]), snapshot("customer_segment_history", [
        dict(customer_id=key, valid_from=str(day), valid_to=None, segment_code="MASS")
        for key in customers
    ]))
    load_account(conn, snapshot("account", [
        dict(account_id=key, customer_id=key, currency_code="TRY", product_code="SYN-DEMAND",
             opened_at=str(day), closed_at=None, account_status="ACTIVE", is_technical=False)
        for key in customers
    ]), snapshot("account_branch_history", [
        dict(account_id=key, branch_code="SYN-B01", valid_from=str(day), valid_to=None)
        for key in customers
    ]))


def event(key, customer, day, *, original=None):
    return dict(transaction_id=key, account_id=customer, customer_id=customer,
                transaction_timestamp=f"{day}T{'10' if original else '09'}:00:00+03:00",
                transaction_type_code="SYN-TRANSFER", channel_code="MOBILE", currency_code="TRY",
                transaction_status="REVERSAL" if original else "SUCCESS",
                direction="CREDIT" if original else "DEBIT", amount=10,
                is_customer_initiated=True, original_transaction_id=original)


def seed_transactions(conn, bank, *, zero=False):
    seed_dimensions(conn, bank, ("ACTIVE", "OLD", "REVERSED", "LATE"))
    boundary = TRUSTED_DATE - timedelta(days=29)
    older = TRUSTED_DATE - timedelta(days=30)
    # Transaction extracts can carry earlier events. The close still pins the load cutoff.
    history = [event("ROLLED-BACK", "REVERSED", boundary)]
    close = [event("UNDO", "REVERSED", TRUSTED_DATE, original="ROLLED-BACK")]
    if not zero:
        history.extend(event(key, "ACTIVE", boundary) for key in ("AT-29", "DUPLICATE-CUSTOMER"))
    inserts = 0
    for day, rows, revision in (
        (older, [event("OLD", "OLD", older)], 1),
        (boundary, history, 1),
        (TRUSTED_DATE, close, 1),
        (TRUSTED_DATE, [event("LATE", "LATE", TRUSTED_DATE)], 2),
    ):
        snapshot = stage(conn, "transaction", rows, bank=bank, day=day, revision=revision)
        inserts += load_transactions(conn, snapshot)["inserted"]
        if day == TRUSTED_DATE and revision == 1:
            pinned = snapshot
    return pinned, inserts


def seed_decision(conn, bank, day, snapshot=None):
    return conn.execute(
        """
        INSERT INTO audit.publish_decision (
            decision_id, data_product_code, as_of_date, request, evidence,
            decision, blocking_rule_codes, warning_rule_codes, reconciliation_status, freshness_status
        )
        VALUES (%s, 'mart_customer_activity_monthly', %s, %s, %s, %s, %s, '{}', 'TEST', 'TEST')
        ON CONFLICT (decision_id) DO NOTHING
        """,
        (uuid5(NAMESPACE_URL, f"banking-dw/rec007-kpi006/{bank}/{day}"), day,
         Jsonb({"src_transaction": [bank, day.isoformat()]}),
         Jsonb({"fixture": bank, "src_transaction": {"snapshot": snapshot}}),
         "PASS" if snapshot else "BLOCKED", [] if snapshot else ["SOURCE_LOAD"]),
    ).rowcount


def main():
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn, conn.transaction():
        verify_test_connection(conn, cluster)
        migrate(conn, ROOT / "sql/migrations")
        fact_inserts = decision_inserts = 0
        for case in ("FIRST", "PRIOR", "ZERO"):
            bank = BANK_PREFIX + case
            if case != "FIRST":
                pinned, inserted = seed_transactions(conn, bank, zero=case == "ZERO")
                fact_inserts += inserted
                decision_inserts += seed_decision(conn, bank, TRUSTED_DATE, pinned)
            decision_inserts += seed_decision(conn, bank, BLOCKED_DATE)
        rows = conn.execute(
            """
            SELECT bank_source, latest_decision, latest_as_of_date, trusted_as_of_date,
                   freshness_warning, active_customer_count
            FROM audit.customer_activity_trusted_kpi
            WHERE bank_source LIKE %s ORDER BY bank_source
            """,
            (BANK_PREFIX + "%",),
        ).fetchall()
        expected = [
            (BANK_PREFIX + case, "BLOCKED", BLOCKED_DATE, day, True, count)
            for case, day, count in (("FIRST", None, None), ("PRIOR", TRUSTED_DATE, 1), ("ZERO", TRUSTED_DATE, 0))
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 KPI-006 SQL fixture mismatch: {rows!r}")
    print(f"fact_inserts={fact_inserts} decision_inserts={decision_inserts}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
