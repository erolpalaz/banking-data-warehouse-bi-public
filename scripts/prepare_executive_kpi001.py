"""Prepare and verify the synthetic REC-007 KPI-001 cases in postgres-test."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.types.json import Jsonb

from banking_dw.account import load_account
from banking_dw.account_balance import load_account_balances
from banking_dw.catalogue import load_catalogue
from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.customer import load_customer
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot

ROOT = Path(__file__).resolve().parents[1]
METADATA = ROOT / "metadata"
BANK = "SYN-REC007-KPI001-DEPOSITS"
FIRST = "SYN-KPI001-FX-FIRST"
PRIOR = "SYN-KPI001-FX-PRIOR"
TRUSTED_DATE = date(2025, 9, 30)
BLOCKED_DATE = date(2025, 10, 31)
BALANCES = "src_daily_account_balance"


def stage(conn, dataset, rows, day=TRUSTED_DATE, revision=1):
    content = "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8")
    snapshot = ingest_snapshot(
        conn, source=BANK, dataset=dataset, extract_date=day,
        revision=revision, content=content, allowed_datasets={dataset},
    )["snapshot_id"]
    stage_snapshot(conn, snapshot, METADATA)
    return snapshot


def seed_dimensions(conn):
    start = TRUSTED_DATE.isoformat()
    load_currency(conn, stage(conn, "src_currency", [
        {"currency_code": "TRY", "iso_numeric_code": "949"},
    ]), METADATA)
    for name, attributes in (
        ("product", {"product_code": "SYN-DEMAND", "product_family": "DEPOSIT"}),
        ("branch", {"branch_code": "SYN-B01", "region_code": "SYN-R1"}),
    ):
        snapshot = stage(conn, f"src_{name}", [dict(attributes, valid_from=start, valid_to=None)])
        load_catalogue(conn, snapshot, METADATA, name)
    load_customer(
        conn,
        stage(conn, "src_customer", [
            dict(customer_id="SYN-C", acquisition_date=start, customer_type="INDIVIDUAL",
                 city_code="34", customer_status="ACTIVE"),
        ]),
        stage(conn, "src_customer_segment_history", [
            dict(customer_id="SYN-C", valid_from=start, valid_to=None, segment_code="MASS"),
        ]),
    )
    accounts = [
        dict(account_id=account, customer_id="SYN-C", currency_code="TRY", product_code="SYN-DEMAND",
             opened_at=start, closed_at=None, account_status="ACTIVE", is_technical=technical)
        for account, technical in (("SYN-KEEP", False), ("SYN-OTHER", False), ("SYN-TECH", True))
    ]
    load_account(
        conn,
        stage(conn, "src_account", accounts),
        stage(conn, "src_account_branch_history", [
            dict(account_id=row["account_id"], branch_code="SYN-B01", valid_from=start, valid_to=None)
            for row in accounts
        ]),
    )


def seed_balances(conn):
    trusted = [
        dict(account_id="SYN-KEEP", currency_code="TRY", balance_date=TRUSTED_DATE.isoformat(),
             ledger_balance=125.10, available_balance=125.10),
        dict(account_id="SYN-TECH", currency_code="TRY", balance_date=TRUSTED_DATE.isoformat(),
             ledger_balance=500, available_balance=500),
    ]
    other_account = dict(trusted[0], account_id="SYN-OTHER", ledger_balance=900, available_balance=900)
    later_balance = dict(trusted[0], balance_date=BLOCKED_DATE.isoformat(),
                         ledger_balance=10000, available_balance=10000)
    earlier = stage(conn, BALANCES, [*trusted, other_account])
    selected = stage(conn, BALANCES, trusted, revision=2)
    later = stage(conn, BALANCES, [later_balance], day=BLOCKED_DATE)
    results = [load_account_balances(conn, snapshot) for snapshot in (earlier, selected, later)]
    if (results[1]["matched"], results[1]["inserted"]) != (2, 0):
        raise RuntimeError("Expected the trusted revision to reuse both earlier fact rows")
    return selected, sum(result["inserted"] for result in results)


def seed_decisions(conn, selected):
    inserted = 0
    with conn.transaction():
        for fx_source, day, decision in (
            (PRIOR, TRUSTED_DATE, "PASS"), (PRIOR, BLOCKED_DATE, "BLOCKED"),
            (FIRST, BLOCKED_DATE, "BLOCKED"),
        ):
            evidence = {"fixture": BANK}
            if decision == "PASS":
                evidence[BALANCES] = {"snapshot": selected}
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
                (uuid5(NAMESPACE_URL, f"banking-dw/rec007-kpi001/{fx_source}/{day}"), day,
                 Jsonb({"src_loan": [BANK], "src_fx_rate": [fx_source]}), Jsonb(evidence), decision,
                 ["SOURCE_LOAD"] if decision == "BLOCKED" else []),
            ).rowcount
    return inserted


def main():
    cluster = test_cluster_id(ROOT)
    with (
        psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn,
        conn.transaction(),
    ):
        verify_test_connection(conn, cluster)
        if conn.info.host != "localhost" or conn.info.port != 55432:
            raise SystemExit("REC-007 requires localhost:55432")
        migrate(conn, ROOT / "sql/migrations")
        seed_dimensions(conn)
        selected, fact_inserts = seed_balances(conn)
        decision_inserts = seed_decisions(conn, selected)
        rows = conn.execute(
            """
            SELECT bank_source, fx_source, latest_decision, trusted_as_of_date, total_deposits_try
            FROM audit.executive_trusted_deposits
            WHERE bank_source = %s ORDER BY fx_source
            """,
            (BANK,),
        ).fetchall()
        expected = [
            (BANK, FIRST, "BLOCKED", None, None),
            (BANK, PRIOR, "BLOCKED", TRUSTED_DATE, Decimal("125.10")),
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 KPI-001 SQL fixture mismatch: {rows!r}")
    print(f"fact_inserts={fact_inserts} decision_inserts={decision_inserts}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
