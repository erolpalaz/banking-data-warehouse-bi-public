"""Immutable full-extract ingestion, with idempotent replay and explicit revisions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

MAX_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class ParsedExtract:
    digest: str
    lines: tuple[str, ...]


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate JSON property.")
        obj[key] = value
    return obj


def _reject_constant(_value):
    raise ValueError("Non-finite JSON number.")


def parse_extract(content: bytes) -> ParsedExtract:
    """Validate transport only; do not remove business-invalid or duplicate rows."""
    if len(content) > MAX_BYTES:
        raise ValueError("Extract exceeds the 10 MiB MVP limit.")
    text = content.decode("utf-8")
    lines = tuple(text.splitlines())
    for line in lines:
        if not line.strip():
            raise ValueError("Blank JSONL record.")
        obj = json.loads(
            line, object_pairs_hook=_unique_object,
            parse_float=Decimal, parse_constant=_reject_constant,
        )
        if not isinstance(obj, dict):
            raise ValueError("Each JSONL record must be an object.")
    return ParsedExtract(hashlib.sha256(content).hexdigest(), lines)


def ingest_snapshot(conn, *, source: str, dataset: str, extract_date: date,
                    revision: int, content: bytes, allowed_datasets: set[str]) -> dict:
    """conn must use autocommit; raw writes and success audit commit atomically."""
    if not conn.autocommit:
        raise ValueError("Use an autocommit connection.")
    if type(extract_date) is not date:
        raise ValueError("Extract date must be a date, not a timestamp.")
    if not source.strip() or dataset not in allowed_datasets:
        raise ValueError("Unknown dataset or empty source.")
    if type(revision) is not int or revision < 1:
        raise ValueError("Revision must be a positive integer.")
    run_id = uuid4()
    conn.execute("""
        INSERT INTO audit.pipeline_run
        (pipeline_run_id,source_system,dataset_code,source_extract_date,revision,status)
        VALUES (%s,%s,%s,%s,%s,'RUNNING')
    """, (run_id, source, dataset, extract_date, revision))
    try:
        parsed = parse_extract(content)
        with conn.transaction():
            # Same source/day serializes across revisions and concurrent retries.
            lock_key = json.dumps([source, dataset, extract_date.isoformat()])
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (lock_key,))
            old = conn.execute("""
                SELECT snapshot_id,source_sha256,row_count FROM raw.snapshot
                WHERE source_system=%s AND dataset_code=%s
                  AND source_extract_date=%s AND revision=%s
            """, (source, dataset, extract_date, revision)).fetchone()
            if old:
                if old[1] != parsed.digest:
                    raise ValueError("Revision already exists with different content.")
                conn.execute("""
                    UPDATE audit.pipeline_run SET status='REPLAYED',
                    completed_at=clock_timestamp() WHERE pipeline_run_id=%s
                """, (run_id,))
                return {"snapshot_id": str(old[0]), "pipeline_run_id": str(run_id),
                        "status": "REPLAYED", "rows_loaded": 0, "snapshot_rows": old[2]}
            latest = conn.execute("""
                SELECT coalesce(max(revision),0) FROM raw.snapshot
                WHERE source_system=%s AND dataset_code=%s AND source_extract_date=%s
            """, (source, dataset, extract_date)).fetchone()[0]
            if revision != latest + 1:
                raise ValueError("New revision must follow the latest stored revision.")
            snapshot_id = uuid4()
            conn.execute("""
                INSERT INTO raw.snapshot
                (snapshot_id,pipeline_run_id,source_system,dataset_code,
                 source_extract_date,revision,source_sha256,source_bytes,row_count)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (snapshot_id, run_id, source, dataset, extract_date, revision,
                  parsed.digest, content, len(parsed.lines)))
            with conn.cursor() as cursor:
                cursor.executemany("""
                    INSERT INTO raw.source_record
                    (snapshot_id,record_no,payload_text,payload,source_record_hash)
                    VALUES (%s,%s,%s,%s::jsonb,%s)
                """, [(snapshot_id, i, line, line,
                       hashlib.sha256(line.encode("utf-8")).hexdigest())
                      for i, line in enumerate(parsed.lines, 1)])
            count = conn.execute(
                "SELECT count(*) FROM raw.source_record WHERE snapshot_id=%s",
                (snapshot_id,),
            ).fetchone()[0]
            if count != len(parsed.lines):
                raise RuntimeError("Raw row-count reconciliation failed.")
            conn.execute("""
                UPDATE audit.pipeline_run SET status='SUCCEEDED', rows_loaded=%s,
                completed_at=clock_timestamp() WHERE pipeline_run_id=%s
            """, (count, run_id))
        return {"snapshot_id": str(snapshot_id), "pipeline_run_id": str(run_id),
                "status": "SUCCEEDED", "rows_loaded": count}
    except Exception as exc:
        # Log only the exception class, never payloads, passwords or server details.
        conn.execute("""
            UPDATE audit.pipeline_run SET status='FAILED', error_code=%s,
            completed_at=clock_timestamp() WHERE pipeline_run_id=%s
        """, (type(exc).__name__, run_id))
        raise


def snapshot_records(conn, source: str, dataset: str, extract_date: date,
                     known_at=None) -> list[dict]:
    if known_at is not None and known_at.utcoffset() is None:
        raise ValueError("Knowledge cutoff must include a timezone.")
    snapshot_id = conn.execute(
        "SELECT raw.snapshot_as_of(%s,%s,%s,coalesce(%s::timestamptz,'infinity'))",
        (source, dataset, extract_date, known_at),
    ).fetchone()[0]
    return [
        json.loads(row[0], parse_float=Decimal)
        for row in conn.execute(
            "SELECT payload_text FROM raw.source_record WHERE snapshot_id=%s ORDER BY record_no",
            (UUID(str(snapshot_id)),),
        )
    ]
