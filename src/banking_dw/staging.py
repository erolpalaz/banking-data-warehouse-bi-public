"""Route one immutable raw revision to typed rows or quarantine in one transaction."""

import json
from decimal import Decimal
from uuid import UUID

import yaml
from psycopg import sql

from .staging_rules import classify


class ReconciliationError(RuntimeError):
    """The staged dispositions do not account for the immutable input."""


def _write_rows(conn, snapshot, table, fields, rows, severity):
    accepted, rejected = [], []
    for row in rows:
        if row.errors:
            codes = sorted(row.errors)
            level = min((severity[code] for code in codes), key=("Critical", "High", "Medium").index)
            rejected.append((snapshot, row.number, codes, level))
        else:
            accepted.append((snapshot, row.number, *(row.values[name] for name in fields)))
    with conn.cursor() as cursor:
        if accepted:
            columns = ["snapshot_id", "record_no", *fields]
            statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                table, sql.SQL(", ").join(map(sql.Identifier, columns)),
                sql.SQL(", ").join([sql.Placeholder()] * len(columns)))
            cursor.executemany(statement, accepted)
        if rejected:
            cursor.executemany("""
                INSERT INTO audit.quarantine_record
                    (snapshot_id, record_no, failed_rule_codes, highest_severity)
                VALUES (%s, %s, %s, %s)
            """, rejected)


def _reconcile(conn, snapshot, table, expected):
    counts = conn.execute(sql.SQL("""
        SELECT count(*), count(a.record_no), count(q.record_no),
               count(*) FILTER (WHERE (a.record_no IS NULL) = (q.record_no IS NULL))
        FROM raw.source_record r
        LEFT JOIN {} a USING (snapshot_id, record_no)
        LEFT JOIN audit.quarantine_record q USING (snapshot_id, record_no)
        WHERE r.snapshot_id = %s
    """).format(table), (snapshot,)).fetchone()
    raw, accepted, quarantined, ambiguous = counts
    if ambiguous or raw != expected or raw != accepted + quarantined:
        raise ReconciliationError("REC-001: staging must account for each raw row exactly once")
    return raw, accepted, quarantined


def staging_contracts(metadata):
    schemas = yaml.safe_load((metadata / "source_contracts.yml").read_text(encoding="utf-8"))["datasets"]
    rules = yaml.safe_load((metadata / "data_quality_rules.yml").read_text(encoding="utf-8"))["rules"]
    severity = {rule["id"]: rule["severity"] for rule in rules}
    severity.update({"STG-GRAIN": "Critical", "STG-ENUM": "Critical"})
    return schemas, severity


def stage_snapshot(conn, snapshot_id, metadata):
    return stage_with_contracts(conn, snapshot_id, *staging_contracts(metadata))


def stage_with_contracts(conn, snapshot_id, schemas, severity):
    if not conn.autocommit:
        raise ValueError("Use an autocommit connection.")
    snapshot = UUID(str(snapshot_id))
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,4))", (str(snapshot),))
        info = conn.execute("""
            SELECT dataset_code, source_extract_date, row_count,
                   (source_extract_date + 1)::timestamp AT TIME ZONE 'Europe/Istanbul'
            FROM raw.snapshot JOIN audit.pipeline_run USING (pipeline_run_id, dataset_code, source_extract_date)
            WHERE snapshot_id = %s AND status = 'SUCCEEDED'
        """, (snapshot,)).fetchone()
        if not info:
            raise ValueError("Expected a completed raw snapshot")
        dataset, day, expected, cutoff = info
        schema = schemas[dataset]
        table = sql.Identifier("stg", dataset.removeprefix("src_"))
        prior = conn.execute("""
            SELECT raw_count, accepted_count, quarantined_count FROM audit.staging_run WHERE snapshot_id = %s
        """, (snapshot,)).fetchone()
        if prior is None:
            records = conn.execute("""
                SELECT record_no, payload_text FROM raw.source_record WHERE snapshot_id = %s ORDER BY record_no
            """, (snapshot,))
            rows = classify(dataset, schema, ((n, json.loads(line, parse_float=Decimal)) for n, line in records),
                            day, cutoff)
            _write_rows(conn, snapshot, table, schema["fields"], rows, severity)
        raw, accepted, quarantined = _reconcile(conn, snapshot, table, expected)
        if prior is None:
            conn.execute("""
                INSERT INTO audit.staging_run (snapshot_id, raw_count, accepted_count, quarantined_count)
                VALUES (%s,%s,%s,%s)
            """, (snapshot, raw, accepted, quarantined))
        elif prior != (raw, accepted, quarantined):
            raise ReconciliationError("REC-001: persisted staging counts changed")
    return {"snapshot_id": str(snapshot), "dataset": dataset, "status": "REPLAYED" if prior else "STAGED",
            "raw": raw, "accepted": accepted, "quarantined": quarantined}
