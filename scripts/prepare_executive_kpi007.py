"""Prepare and verify the shared REC-007 KPI-007 and KPI-009 cases in postgres-test."""

import argparse
from datetime import timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.migrations import migrate
from banking_dw.transaction import load_transactions
from prepare_executive_kpi002 import BLOCKED_DATE, ROOT, TRUSTED_DATE, stage
from prepare_executive_kpi006 import event, seed_dimensions


BANK_PREFIX = "SYN-REC007-KPI007-"
FX_PREFIX = "SYN-KPI007-FX-"
MONTH_START = TRUSTED_DATE.replace(day=1)
CASES = (
    ("FRACTIONAL", "CENTS", TRUSTED_DATE, 1, 2, Decimal("0.5"), Decimal("17.28")),
    ("MIXED", "FIRST", None, None, None, None, None),
    ("MIXED", "PRIOR", TRUSTED_DATE, 1, 2, Decimal("0.5"), Decimal("20.00")),
    ("NON-DIGITAL", "ZERO-RATIO", TRUSTED_DATE, 0, 1, Decimal("0"), Decimal("10.00")),
    ("ZERO", "ZERO-DENOMINATOR", TRUSTED_DATE, 0, 0, None, Decimal("0.00")),
)


def seed_transactions(conn, bank, case):
    seed_dimensions(conn, bank, ("SYN-C",), additional_channels=(
        dict(channel_code="BRANCH", channel_class="BRANCH", is_digital=False),
    ))
    previous_month = MONTH_START - timedelta(days=1)
    opening = [event("REVERSED", "SYN-C", MONTH_START)]
    closing = [event("UNDO", "SYN-C", TRUSTED_DATE, original="REVERSED")]
    if case == "MIXED":
        opening.append(event("RETAINED", "SYN-C", MONTH_START))
    if case == "FRACTIONAL":
        opening.append(dict(event("FRACTIONAL-DEBIT", "SYN-C", MONTH_START), amount=7.25))
        closing.append(dict(event("FRACTIONAL-CREDIT", "SYN-C", TRUSTED_DATE),
                            channel_code="BRANCH", direction="CREDIT", amount=10.03))
    elif case != "ZERO":
        closing.append(dict(event("ASSISTED", "SYN-C", TRUSTED_DATE), channel_code="BRANCH"))
    late = [event("LATE-UNDO", "SYN-C", TRUSTED_DATE, original="RETAINED")] if case == "MIXED" else []

    inserted = 0
    pinned = None
    for day, rows, revision in (
        (previous_month, [event("PREVIOUS-MONTH", "SYN-C", previous_month)], 1),
        (MONTH_START, opening, 1),
        (TRUSTED_DATE, closing, 1),
        (TRUSTED_DATE, late, 2),
    ):
        if rows:
            snapshot = stage(conn, "transaction", rows, bank=bank, day=day, revision=revision)
            inserted += load_transactions(conn, snapshot)["inserted"]
            if day == TRUSTED_DATE and revision == 1:
                pinned = snapshot
    return pinned, inserted


def seed_decision(conn, bank, fx, day, snapshot=None):
    return conn.execute(
        """
        INSERT INTO audit.publish_decision (
            decision_id, data_product_code, as_of_date, request, evidence,
            decision, blocking_rule_codes, warning_rule_codes, reconciliation_status, freshness_status
        )
        VALUES (%s, 'mart_channel_adoption_monthly', %s, %s, %s, %s, %s, '{}', 'TEST', 'TEST')
        ON CONFLICT (decision_id) DO NOTHING
        """,
        (uuid5(NAMESPACE_URL, f"banking-dw/rec007-kpi007/{bank}/{fx}/{day}"), day,
         Jsonb({"src_transaction": [bank, day.isoformat()], "src_fx_rate": [fx, day.isoformat()]}),
         Jsonb({"fixture": bank, "src_transaction": {"snapshot": snapshot}}),
         "PASS" if snapshot else "BLOCKED", [] if snapshot else ["SOURCE_LOAD"]),
    ).rowcount


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-amount", action="store_true", help="Print the KPI-009 TRY amount")
    args = parser.parse_args()
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn, conn.transaction():
        verify_test_connection(conn, cluster)
        migrate(conn, ROOT / "sql/migrations")
        fact_inserts = decision_inserts = 0
        for case, fx_case, trusted, *_ in CASES:
            bank, fx = BANK_PREFIX + case, FX_PREFIX + fx_case
            if trusted is not None:
                pinned, inserted = seed_transactions(conn, bank, case)
                fact_inserts += inserted
                decision_inserts += seed_decision(conn, bank, fx, trusted, pinned)
            decision_inserts += seed_decision(conn, bank, fx, BLOCKED_DATE)
        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, latest_as_of_date, trusted_as_of_date,
                   freshness_warning, digital_transaction_count, eligible_transaction_count,
                   digital_transaction_count::numeric / NULLIF(eligible_transaction_count, 0) AS digital_ratio,
                   eligible_transaction_amount_try
            FROM audit.channel_trusted_kpi
            WHERE bank_source LIKE %s ORDER BY bank_source, fx_source
            """,
            (BANK_PREFIX + "%",),
        ).fetchall()
        expected = [
            (BANK_PREFIX + bank, FX_PREFIX + fx, "BLOCKED", BLOCKED_DATE, trusted, True, digital, total, ratio, amount)
            for bank, fx, trusted, digital, total, ratio, amount in CASES
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 KPI-007/KPI-009 SQL fixture mismatch: {rows!r}")
    print(f"fact_inserts={fact_inserts} decision_inserts={decision_inserts}")
    for row in rows:
        print(row if args.include_amount else row[:-1])


if __name__ == "__main__":
    main()
