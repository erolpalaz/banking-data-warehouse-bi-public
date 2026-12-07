"""Prepare and verify the synthetic REC-007 KPI-002 cases in postgres-test."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.catalogue import load_catalogue
from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.customer import load_customer
from banking_dw.ingestion import ingest_snapshot
from banking_dw.loan import load_loan
from banking_dw.loan_monthly import load_loan_monthly
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot

ROOT = Path(__file__).resolve().parents[1]
METADATA = ROOT / "metadata"
BANK = "SYN-REC007-KPI002-LOANS"
FIRST = "SYN-KPI002-FX-FIRST"
PRIOR = "SYN-KPI002-FX-PRIOR"
TRUSTED_DATE = date(2025, 11, 30)
BLOCKED_DATE = date(2025, 12, 31)


def stage(conn, name, rows, *, bank=BANK, day=TRUSTED_DATE, revision=1):
    dataset = f"src_{name}"
    content = "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8")
    snapshot = ingest_snapshot(
        conn, source=bank, dataset=dataset, extract_date=day,
        revision=revision, content=content, allowed_datasets={dataset},
    )["snapshot_id"]
    stage_snapshot(conn, snapshot, METADATA)
    return snapshot


def seed_loan_dimensions(conn, *, bank, day, extra_products=(), extra_branches=()):
    start = day.isoformat()
    load_currency(conn, stage(conn, "currency", [
        {"currency_code": "TRY", "iso_numeric_code": "949"},
    ], bank=bank, day=day), METADATA)
    for name, rows in (
        ("product", [{"product_code": "SYN-PERSONAL", "product_family": "LOAN"}, *extra_products]),
        ("branch", [{"branch_code": "SYN-B01", "region_code": "SYN-R1"}, *extra_branches]),
    ):
        snapshot = stage(conn, name, [dict(row, valid_from=start, valid_to=None) for row in rows], bank=bank, day=day)
        load_catalogue(conn, snapshot, METADATA, name)
    load_customer(
        conn,
        stage(conn, "customer", [
            dict(customer_id="SYN-C", acquisition_date=start, customer_type="INDIVIDUAL",
                 city_code="34", customer_status="ACTIVE"),
        ], bank=bank, day=day),
        stage(conn, "customer_segment_history", [
            dict(customer_id="SYN-C", valid_from=start, valid_to=None, segment_code="MASS"),
        ], bank=bank, day=day),
    )


def seed_loans(conn, *, bank=BANK, extra_products=(), extra_branches=()):
    seed_loan_dimensions(conn, bank=bank, day=TRUSTED_DATE,
                         extra_products=extra_products, extra_branches=extra_branches)
    start = TRUSTED_DATE.isoformat()
    loan = stage(conn, "loan", [
        dict(loan_id="SYN-L", customer_id="SYN-C", product_code="SYN-PERSONAL",
             branch_code="SYN-B01", currency_code="TRY", disbursement_date=start,
             disbursed_principal=275.25, maturity_date="2026-11-30", loan_status="ACTIVE"),
    ], bank=bank)
    events = stage(conn, "loan_status_event", [
        dict(loan_id="SYN-L", event_timestamp=f"{start}T09:00:00+03:00",
             event_type="DISBURSED", principal_writeoff=0),
    ], bank=bank)
    load_loan(conn, loan, events)
    stage(conn, "loan_installment", [
        dict(loan_id="SYN-L", installment_no=1, due_date="2026-11-30",
             scheduled_principal=275.25, scheduled_interest=0),
    ], bank=bank)
    stage(conn, "loan_payment", [], bank=bank)
    stage(conn, "loan_payment_allocation", [], bank=bank)
    return loan, load_loan_monthly(conn, loan)["inserted"]


def seed_decisions(conn, loan):
    inserted = 0
    for fx_source, day, decision in (
        (PRIOR, TRUSTED_DATE, "PASS"), (PRIOR, BLOCKED_DATE, "BLOCKED"),
        (FIRST, BLOCKED_DATE, "BLOCKED"),
    ):
        evidence = {"fixture": BANK}
        if decision == "PASS":
            evidence["src_loan"] = {"snapshot": loan}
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
            (uuid5(NAMESPACE_URL, f"banking-dw/rec007-kpi002/{fx_source}/{day}"), day,
             Jsonb({"src_loan": [BANK], "src_fx_rate": [fx_source]}), Jsonb(evidence), decision,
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
        loan, fact_inserts = seed_loans(conn)
        decision_inserts = seed_decisions(conn, loan)
        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, trusted_as_of_date, gross_loan_balance_try
            FROM audit.executive_trusted_kpis
            WHERE bank_source = %s ORDER BY fx_source
            """,
            (BANK,),
        ).fetchall()
        expected = [
            (BANK, FIRST, "BLOCKED", None, None),
            (BANK, PRIOR, "BLOCKED", TRUSTED_DATE, Decimal("275.25")),
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 KPI-002 SQL fixture mismatch: {rows!r}")
    print(f"fact_inserts={fact_inserts} decision_inserts={decision_inserts}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
