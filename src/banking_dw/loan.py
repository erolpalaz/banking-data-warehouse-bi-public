"""Build end-of-day loan contract versions from loan snapshots and dated events."""

import hashlib
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple

from .daily import DailyLoadError, encoded, paired_inputs, staged_rows
from .synthetic_lending import monthly_due


class CurrentLoan(NamedTuple):
    key: int
    owner: str
    currency: str
    issued: date
    principal: Decimal
    initial_term: int | None
    restructures: int
    digest: str


def original_months(issued, maturity):
    months = (maturity.year - issued.year) * 12 + maturity.month - issued.month
    if months > 0 and monthly_due(issued, months) == maturity:
        return months
    return None


def daily_events(conn, snapshot, expected, day):
    # Compare timestamps as instants. JSON timestamps may carry a different offset than the DB session.
    rows = conn.execute("""
        SELECT e.loan_id,e.event_timestamp,e.event_type,e.principal_writeoff,
               (e.event_timestamp AT TIME ZONE 'Europe/Istanbul')::date,
               (r.payload - 'event_timestamp') = (to_jsonb(e) - 'snapshot_id' - 'record_no' - 'event_timestamp')
                 AND e.event_timestamp = (r.payload->>'event_timestamp')::timestamptz
        FROM stg.loan_status_event e JOIN raw.source_record r USING (snapshot_id,record_no)
        WHERE e.snapshot_id=%s ORDER BY e.loan_id,e.event_timestamp,e.event_type
    """, (snapshot,)).fetchall()
    if len(rows) != expected or any(business_day != day or not matches for *_, business_day, matches in rows):
        raise DailyLoadError("Loan events differ from raw or fall outside the extract day")
    return [row[:4] for row in rows]


def restructure_events(events, previous_status, observed_status):
    status = previous_status.copy()
    changed = Counter()
    prior_event = None
    for loan_id, instant, kind, loss in events:
        if loan_id not in observed_status or (loan_id, instant) == prior_event:
            raise DailyLoadError("Unknown loan or ambiguous event order")
        prior_event = (loan_id, instant)
        if (loss <= 0 if kind == "WRITE_OFF" else loss != 0):
            raise DailyLoadError("Unexpected principal write-off amount")
        if kind == "DISBURSED" and loan_id not in status:
            status[loan_id] = "ACTIVE"
        elif status.get(loan_id) != "ACTIVE":
            raise DailyLoadError("Event before disbursement or after terminal status")
        elif kind == "RESTRUCTURED":
            changed[loan_id] += 1
        elif kind in ("CLOSED", "WRITE_OFF"):
            status[loan_id] = "CLOSED" if kind == "CLOSED" else "WRITTEN_OFF"
        else:
            raise DailyLoadError("Duplicate disbursement or unsupported event")
    if status != observed_status:
        raise DailyLoadError("Loan snapshot does not reconcile to the dated events")
    return changed


def load_loan(conn, snapshot_id, event_snapshot_id):
    with conn.transaction():
        system, day, master_count, event_count = paired_inputs(
            conn, snapshot_id, "src_loan", event_snapshot_id, "src_loan_status_event"
        )
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,610309))", (system,))
        prior = conn.execute("""
            SELECT matched_count FROM audit.loan_dimension_load WHERE snapshot_id=%s AND event_snapshot_id=%s
        """, (snapshot_id, event_snapshot_id)).fetchone()
        if prior is not None:
            return dict(status="REPLAYED", matched=prior[0], inserted=0, closed=0)
        latest = conn.execute("""
            SELECT extract_date,snapshot_id FROM audit.loan_dimension_load WHERE source_system=%s
            ORDER BY extract_date DESC LIMIT 1
        """, (system,)).fetchone()
        if day == date.max or (latest and day != latest[0] + timedelta(days=1)):
            raise DailyLoadError("Loan extracts must advance one day at a time; historical revisions need review")

        loans = staged_rows(conn, "loan", "loan_id,customer_id,currency_code,disbursement_date,disbursed_principal,"
                            "product_code,branch_code,maturity_date,loan_status", "loan_id", snapshot_id, master_count)
        events = daily_events(conn, event_snapshot_id, event_count, day)
        previous_status = {}
        if latest:
            previous_status = dict(conn.execute("""
                SELECT payload->>'loan_id',payload->>'loan_status' FROM raw.source_record WHERE snapshot_id=%s
            """, (latest[1],)))
        changes = restructure_events(events, previous_status, {row[0]: row[-1] for row in loans})
        existing = {lid: CurrentLoan(*fields) for lid, *fields in conn.execute("""
            SELECT loan_id,loan_key,customer_id,currency_code,disbursement_date,original_principal,
                   original_term_months,restructure_count,record_hash
            FROM dw.dim_loan WHERE source_system=%s AND loan_key>0 AND is_current
        """, (system,))}
        if existing.keys() != previous_status.keys():
            raise DailyLoadError("Published loan population differs from the previous load")
        inserts, closures = [], []
        for lid, owner, currency, issued, principal, product, branch, maturity, _ in loans:
            old = existing.get(lid)
            if principal <= 0 or maturity < issued or (old is None and issued != day):
                raise DailyLoadError("New loans require their origination extract and valid terms")
            if old and (old.owner, old.currency, old.issued, old.principal) != (owner, currency, issued, principal):
                raise DailyLoadError("Published loan owner, currency, disbursement date and principal are fixed")
            term = old.initial_term if old else original_months(issued, maturity)
            count = (old.restructures if old else 0) + changes[lid]
            digest = hashlib.sha256(encoded((product, branch, maturity.isoformat(), count))).hexdigest()
            if old and old.digest == digest:
                continue
            if old:
                closures.append((day, snapshot_id, old.key))
            inserts.append((system, lid, owner, currency, issued, principal, term, product, branch, maturity, count,
                            day, snapshot_id, snapshot_id, digest))
        with conn.cursor() as cur:
            cur.executemany("""
                UPDATE dw.dim_loan SET effective_to=%s,last_batch_id=%s,updated_at=transaction_timestamp()
                WHERE loan_key=%s
            """, closures)
            cur.executemany("""
                INSERT INTO dw.dim_loan
                    (source_system,loan_id,customer_id,currency_code,disbursement_date,original_principal,
                     original_term_months,product_code,servicing_branch_code,maturity_date,restructure_count,
                     effective_from,effective_to,load_batch_id,last_batch_id,record_hash)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,date '9999-12-31',%s,%s,%s)
            """, inserts)
        conn.execute("""
            INSERT INTO audit.loan_dimension_load
                (snapshot_id,event_snapshot_id,source_system,extract_date,matched_count,inserted_count,closed_count)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (snapshot_id, event_snapshot_id, system, day, master_count, len(inserts), len(closures)))
    return dict(status="LOADED", matched=master_count, inserted=len(inserts), closed=len(closures))
