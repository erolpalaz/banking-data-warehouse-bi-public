"""Prepare and check the synthetic REC-007 sector cases in postgres-test."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

import psycopg

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.dq_result import load_dq_results
from banking_dw.dq_rule import load_dq_rules
from banking_dw.external_indicator import load_external_indicators
from banking_dw.indicator import load_indicators
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.publication import MACRO, REQUIRED, SECTOR, decide_sector
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
MACRO_SOURCE = "SYN-REC007-SECTOR-MACRO"
FIRST_SOURCE = "SYN-REC007-SECTOR-FIRST"
RETAINED_SOURCE = "SYN-REC007-SECTOR-RETAINED"
OBSERVATION = date(2025, 9, 30)
MACRO_EXTRACT = date(2025, 10, 3)
TRUSTED = date(2025, 10, 6)
BLOCKED = date(2025, 10, 7)

INDICATORS = {
    MACRO: ("SYN_REC007:MACRO_RATE", "Sentetik makro oran"),
    SECTOR: ("SYN_REC007:SECTOR_RATE", "Sentetik sektör oranı"),
}


def seed_catalogue(conn):
    indicators = [
        dict(indicator_code=code, effective_from="2025-01-01", source_organization="SYN_REC007",
             source_series_code=code.split(":")[1], indicator_name_tr=name,
             indicator_name_en=f"Synthetic {dataset} rate", frequency_code="MONTHLY",
             unit_code="PERCENT", aggregation_semantics="AVERAGE")
        for dataset, (code, name) in INDICATORS.items()
    ]
    with TemporaryDirectory() as directory:
        path = Path(directory) / "indicators.json"
        path.write_text(json.dumps({"indicators": indicators}), encoding="utf-8")
        load_indicators(conn, path)
    load_dq_rules(conn, META / "data_quality_rules.yml")


def seed_extract(conn, dataset, source, extract_date, observations, *, stale=False):
    code, _ = INDICATORS[dataset]
    content = b"".join(
        json.dumps(dict(indicator_code=code, observation_date=str(OBSERVATION), revision_number=rev,
                        observation_value=value, unit_code="PERCENT", source_label="Synthetic REC-007",
                        published_at=f"{published}T12:00:00Z")).encode() + b"\n"
        for rev, value, published in observations
    )
    extract = ingest_snapshot(conn, source=source, dataset=dataset, extract_date=extract_date,
                              revision=1, content=content, allowed_datasets={dataset})
    snapshot = extract["snapshot_id"]
    stage_snapshot(conn, snapshot, META)
    result = load_external_indicators(conn, snapshot)
    original_run, = conn.execute(
        "SELECT pipeline_run_id FROM raw.snapshot WHERE snapshot_id = %s", (snapshot,),
    ).fetchone()
    checks = [dict(rule_code=rule, rule_version=1, records_evaluated=1, records_failed=0) for rule in REQUIRED]
    if stale:
        freshness = next(check for check in checks if check["rule_code"] == "FRE-004")
        freshness.update(records_failed=1, threshold_exceeded=True)
    load_dq_results(conn, original_run, extract_date, checks)
    return result["inserted"]


def seed_cases(conn):
    seed_catalogue(conn)
    macro_rows = [(1, 5.25, "2025-10-02")]
    facts = seed_extract(conn, MACRO, MACRO_SOURCE, date(2025, 10, 2), macro_rows)
    facts += seed_extract(conn, MACRO, MACRO_SOURCE, MACRO_EXTRACT, macro_rows)
    facts += seed_extract(conn, SECTOR, RETAINED_SOURCE, TRUSTED,
                          [(1, 3.5, "2025-10-03"), (2, 3.75, "2025-10-06")])
    decisions = 0
    for source, day, expected in (
        (FIRST_SOURCE, BLOCKED, "BLOCKED"), (RETAINED_SOURCE, TRUSTED, "PASS"),
        (RETAINED_SOURCE, BLOCKED, "BLOCKED"),
    ):
        if source == RETAINED_SOURCE and day == BLOCKED:
            facts += seed_extract(conn, SECTOR, source, day, [(3, 9.75, str(day))], stale=True)
        identity = uuid5(NAMESPACE_URL, f"banking-dw/rec007-sector/{source}/{day}")
        decision = decide_sector(conn, identity, day, MACRO_SOURCE, MACRO_EXTRACT, source, day)
        if decision["decision"] != expected:
            raise RuntimeError(f"REC-007 sector decision mismatch: {decision!r}")
        decisions += decision["inserted"]
    return facts, decisions


def main():
    cluster = test_cluster_id(ROOT)
    with psycopg.connect(test_connection_info(ROOT), autocommit=True) as conn, conn.transaction():
        verify_test_connection(conn, cluster)
        if conn.info.host != "localhost" or conn.info.port != 55432:
            raise SystemExit("REC-007 requires localhost:55432")
        migrate(conn, ROOT / "sql/migrations")
        facts, decisions = seed_cases(conn)
        rows = conn.execute("""
            SELECT * FROM audit.sector_trusted_observations WHERE macro_source = %s
            ORDER BY sector_source, dataset_code, indicator_code, observation_date
        """, (MACRO_SOURCE,)).fetchall()
        held = (MACRO_SOURCE, RETAINED_SOURCE, "BLOCKED", BLOCKED, True, "PASS", TRUSTED, False)
        expected = [
            (MACRO_SOURCE, FIRST_SOURCE, "BLOCKED", BLOCKED, True, None, None, False, *[None] * 9),
            (*held, MACRO, MACRO_EXTRACT, *INDICATORS[MACRO], OBSERVATION, 1,
             date(2025, 10, 2), "PERCENT", Decimal("5.25")),
            (*held, SECTOR, TRUSTED, *INDICATORS[SECTOR], OBSERVATION, 2, TRUSTED, "PERCENT", Decimal("3.75")),
        ]
        if rows != expected:
            raise RuntimeError(f"REC-007 sector SQL fixture mismatch: {rows!r}")
    print(json.dumps({"fact_inserts": facts, "decision_inserts": decisions, "rows": rows}, default=str))


if __name__ == "__main__":
    main()
