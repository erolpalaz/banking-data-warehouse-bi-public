"""Shared checks for a daily master extract and its dated assignments."""

import hashlib
import json
from decimal import Decimal


class DailyLoadError(ValueError):
    """A daily pair cannot extend published dimension history."""


def payment_total_matches(total, allocations):
    return abs(total - sum(allocations)) <= Decimal("0.01")


def encoded(values):
    return json.dumps(values, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def assignment_state(bounds, periods, day):
    """Validate complete intervals and fingerprint today's and yesterday's history."""
    current = {}
    ends = {}
    full = hashlib.sha256()
    previous = hashlib.sha256()
    for owner, start, end, value in periods:
        if owner not in bounds:
            raise DailyLoadError("Assignment has no owner in the master extract")
        if start != ends.get(owner, bounds[owner][0]) or start > day or (end is not None and not start < end <= day):
            raise DailyLoadError("Assignment timeline has a gap, overlap or future boundary")
        row = (owner, start.isoformat(), end.isoformat() if end else None, value)
        full.update(encoded(row) + b"\n")
        if start < day:
            projected = (owner, row[1], None if end == day else row[2], value)
            previous.update(encoded(projected) + b"\n")
        ends[owner] = end
        if end is None:
            current[owner] = value
    if ends != {owner: stop for owner, (_, stop) in bounds.items()}:
        raise DailyLoadError("Assignment history does not cover the full required period")
    return current, full.hexdigest(), previous.hexdigest()


def staged_rows(conn, table, fields, order, snapshot_id, count):
    # SQL identifiers come only from fixed loader call sites.
    rows = conn.execute(f"""
        SELECT {fields}, r.payload = (to_jsonb(s) - 'snapshot_id' - 'record_no') AS matches_raw
        FROM stg.{table} s JOIN raw.source_record r USING (snapshot_id,record_no)
        WHERE s.snapshot_id=%s ORDER BY {order}
    """, (snapshot_id,)).fetchall()
    if len(rows) != count or not all(r[-1] for r in rows):
        raise DailyLoadError("Staged input differs from raw")
    return [r[:-1] for r in rows]


def paired_inputs(conn, snapshot_id, master_dataset, history_id, history_dataset):
    pair = conn.execute("""
        SELECT c.source_system, c.source_extract_date, c.row_count, h.row_count
        FROM audit.snapshot_inventory c JOIN audit.snapshot_inventory h
          USING (source_system, source_extract_date)
        JOIN audit.staging_run cs ON cs.snapshot_id=c.snapshot_id
        JOIN audit.staging_run hs ON hs.snapshot_id=h.snapshot_id
        WHERE c.snapshot_id=%s AND c.dataset_code=%s AND c.status='SUCCEEDED'
          AND h.snapshot_id=%s AND h.dataset_code=%s AND h.status='SUCCEEDED'
          AND cs.accepted_count=c.row_count AND hs.accepted_count=h.row_count
          AND cs.quarantined_count=0 AND hs.quarantined_count=0
    """, (snapshot_id, master_dataset, history_id, history_dataset)).fetchone()
    if pair is None:
        raise DailyLoadError("Expected two complete, quarantine-free extracts for the same source and date")
    return pair
