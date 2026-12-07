"""Build customer versions from paired, consecutive end-of-day extracts."""

import hashlib
from datetime import date, timedelta

from .daily import DailyLoadError as CustomerLoadError
from .daily import assignment_state, encoded, paired_inputs, staged_rows


def segment_state(customers, periods, day):
    return assignment_state({cid: (values[0], None) for cid, values in customers.items()}, periods, day)


def load_customer(conn, snapshot_id, segment_snapshot_id):
    with conn.transaction():
        system, day, master_count, history_count = paired_inputs(
            conn, snapshot_id, "src_customer", segment_snapshot_id, "src_customer_segment_history"
        )
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,610307))", (system,))
        loaded = conn.execute("""
            SELECT matched_count FROM audit.customer_dimension_load WHERE snapshot_id=%s AND segment_snapshot_id=%s
        """, (snapshot_id, segment_snapshot_id)).fetchone()
        if loaded is not None:
            return dict(status="REPLAYED", matched=loaded[0], inserted=0, closed=0)
        latest = conn.execute("""
            SELECT extract_date,segment_history_hash FROM audit.customer_dimension_load
            WHERE source_system=%s ORDER BY extract_date DESC LIMIT 1
        """, (system,)).fetchone()
        if day == date.max or (latest and day != latest[0] + timedelta(days=1)):
            raise CustomerLoadError("Customer extracts must advance one day at a time; historical revisions need review")

        masters = staged_rows(conn, "customer", "customer_id,acquisition_date,customer_type,customer_status,city_code",
                              "customer_id", snapshot_id, master_count)
        customers = {cid: (acquired, kind, status, city) for cid, acquired, kind, status, city in masters}
        periods = staged_rows(conn, "customer_segment_history", "customer_id,valid_from,valid_to,segment_code",
                              "customer_id,valid_from", segment_snapshot_id, history_count)
        segments, history_hash, projected_hash = segment_state(customers, periods, day)
        if latest and projected_hash != latest[1]:
            raise CustomerLoadError("Segment extract rewrites previously published history")

        existing = {cid: (acquired, kind, fingerprint, key) for cid, acquired, kind, fingerprint, key in conn.execute("""
            SELECT customer_id,acquisition_date,customer_type,record_hash,customer_key
            FROM dw.dim_customer WHERE source_system=%s AND customer_key>0 AND is_current
        """, (system,))}
        if existing.keys() - customers.keys():
            raise CustomerLoadError("Daily extract omitted an existing customer")
        inserts, closures = [], []
        for cid, (acquired, kind, status, city) in customers.items():
            old = existing.get(cid)
            if acquired > day or (old and old[:2] != (acquired, kind)):
                raise CustomerLoadError("Invalid acquisition date or change to a fixed customer attribute")
            fingerprint = hashlib.sha256(encoded((status, city, segments[cid]))).hexdigest()
            if old and old[2] == fingerprint:
                continue
            if old:
                closures.append((day, snapshot_id, old[3]))
            inserts.append((system, cid, acquired, kind, status, city, segments[cid], day,
                            snapshot_id, snapshot_id, fingerprint))

        with conn.cursor() as cur:
            cur.executemany("""
                UPDATE dw.dim_customer SET effective_to=%s,last_batch_id=%s,updated_at=transaction_timestamp()
                WHERE customer_key=%s
            """, closures)
            cur.executemany("""
                INSERT INTO dw.dim_customer
                    (source_system,customer_id,acquisition_date,customer_type,customer_status,city_code,segment_code,
                     effective_from,effective_to,load_batch_id,last_batch_id,record_hash)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,date '9999-12-31',%s,%s,%s)
            """, inserts)
        conn.execute("""
            INSERT INTO audit.customer_dimension_load
                (snapshot_id,segment_snapshot_id,source_system,extract_date,matched_count,inserted_count,
                 closed_count,segment_history_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (snapshot_id, segment_snapshot_id, system, day, master_count, len(inserts), len(closures), history_hash))
    return dict(status="LOADED", matched=master_count, inserted=len(inserts), closed=len(closures))
