"""Publish daily FX observations from a reconciled staging revision."""


class FxRateLoadError(ValueError):
    """A staged FX extract cannot be reconciled or published."""


def load_fx_rates(conn, snapshot_id):
    with conn.transaction():
        isolation = conn.execute("SHOW transaction_isolation").fetchone()[0]
        if isolation != "read committed":
            raise FxRateLoadError("FX loads require READ COMMITTED transaction isolation")
        # The fact grain is global across source systems and snapshot revisions.
        conn.execute("SELECT pg_advisory_xact_lock(610316)")
        source = conn.execute("""
            SELECT s.row_count, g.raw_count, g.accepted_count, g.quarantined_count
            FROM audit.snapshot_inventory s JOIN audit.staging_run g USING (snapshot_id)
            WHERE s.snapshot_id=%s AND s.dataset_code='src_fx_rate' AND s.status='SUCCEEDED'
        """, (snapshot_id,)).fetchone()
        if source is None:
            raise FxRateLoadError("Expected a completed staging run for src_fx_rate")
        expected, raw, accepted, quarantined = source
        if quarantined or expected != raw or raw != accepted:
            raise FxRateLoadError("REC-001: FX extract contains quarantined or missing rows")

        rows = conn.execute("""
            SELECT d.date_key, c.currency_key, s.rate_type_code, s.rate_to_try,
                   s.source_published_at, d.is_business_day AND s.rate_type_code='MID',
                   s.record_no, s.currency_code,
                   (s.rate_date = (r.payload->>'rate_date')::date
                    AND s.currency_code = r.payload->>'currency_code'
                    AND s.rate_type_code = r.payload->>'rate_type_code'
                    AND s.rate_to_try = (r.payload->>'rate_to_try')::numeric
                    AND s.source_published_at = (r.payload->>'source_published_at')::timestamptz),
                   q.record_no, f.rate_to_try, f.publication_timestamp, f.is_fallback_eligible
            FROM raw.source_record r
            LEFT JOIN stg.fx_rate s USING (snapshot_id, record_no)
            LEFT JOIN audit.quarantine_record q USING (snapshot_id, record_no)
            LEFT JOIN dw.dim_date d ON d.full_date=s.rate_date AND d.date_key > 0
            LEFT JOIN dw.dim_currency c ON c.currency_code=s.currency_code AND c.currency_key > 0
            LEFT JOIN dw.fact_fx_rate_daily f ON (f.rate_date_key, f.currency_key, f.rate_type_code)
                                               = (d.date_key, c.currency_key, s.rate_type_code)
            WHERE r.snapshot_id=%s ORDER BY r.record_no
        """, (snapshot_id,)).fetchall()
        if len(rows) != accepted:
            raise FxRateLoadError("REC-001: FX row count differs from the staging audit")

        prior = conn.execute("SELECT matched_count FROM audit.fx_rate_fact_load WHERE snapshot_id=%s",
                             (snapshot_id,)).fetchone()
        if prior is not None and prior[0] != accepted:
            raise FxRateLoadError("REC-001: FX row count differs from the prior load audit")

        pending = []
        for (date_key, currency_key, rate_type, rate, published, fallback, record_no, code, matches_raw,
             quarantine_no, existing_rate, existing_publication, existing_fallback) in rows:
            if not matches_raw or quarantine_no is not None:
                raise FxRateLoadError("REC-001: Staged FX input differs from raw or overlaps quarantine")
            if not rate.is_finite() or rate <= 0:
                raise FxRateLoadError("REF-006: FX rates must be positive")
            if code == "TRY" and rate != 1:
                raise FxRateLoadError("REF-007: TRY rate must equal one")
            if date_key is None or currency_key is None:
                raise FxRateLoadError("FX date or currency is missing from the conformed dimensions")
            if existing_rate is not None:
                if (rate, published, fallback) != (existing_rate, existing_publication, existing_fallback):
                    raise FxRateLoadError("REF-005: FX grain conflicts with the published observation")
            elif prior is not None:
                raise FxRateLoadError("REC-001: Previously loaded FX observation is missing")
            else:
                pending.append((date_key, currency_key, rate_type, rate, published, fallback, snapshot_id, record_no))

        if prior is None:
            conn.execute("""
                INSERT INTO audit.fx_rate_fact_load (snapshot_id, matched_count, inserted_count)
                VALUES (%s,%s,%s)
            """, (snapshot_id, accepted, len(pending)))
            with conn.cursor() as cursor:
                cursor.executemany("""
                    INSERT INTO dw.fact_fx_rate_daily
                        (rate_date_key, currency_key, rate_type_code, rate_to_try, publication_timestamp,
                         is_fallback_eligible, load_batch_id, source_record_no)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, pending)

    return {"snapshot_id": str(snapshot_id), "status": "REPLAYED" if prior is not None else "LOADED",
            "matched": accepted, "inserted": len(pending)}
