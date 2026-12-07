"""Publish reconciled transaction events with historical dimensions and FX lineage."""


class TransactionLoadError(ValueError):
    """A staged transaction extract cannot be reconciled or published."""


def load_transactions(conn, snapshot_id):
    with conn.transaction():
        if conn.execute("SHOW transaction_isolation").fetchone()[0] != "read committed":
            raise TransactionLoadError("Transaction loads require READ COMMITTED transaction isolation")
        conn.execute("SELECT pg_advisory_xact_lock(610318)")
        batch = conn.execute("""
            SELECT s.source_system, s.row_count, g.raw_count, g.accepted_count, g.quarantined_count,
                   a.matched_count, a.inserted_count
            FROM audit.snapshot_inventory s
            JOIN audit.staging_run g USING (snapshot_id)
            LEFT JOIN audit.transaction_fact_load a USING (snapshot_id)
            WHERE s.snapshot_id=%s AND s.dataset_code='src_transaction' AND s.status='SUCCEEDED'
        """, (snapshot_id,)).fetchone()
        if batch is None:
            raise TransactionLoadError("Expected a completed staging run for src_transaction")
        source, expected, raw, accepted, quarantined, prior_count, prior_inserted = batch
        if quarantined or expected != raw or raw != accepted or prior_count not in (None, accepted):
            raise TransactionLoadError("REC-003: Transaction extract or prior load audit does not reconcile")

        rows = conn.execute(_RESOLVE, (source, snapshot_id)).fetchall()
        if len(rows) != accepted:
            raise TransactionLoadError("REC-003: Transaction row count differs from the staging audit")

        pending = []
        retained = 0
        for raw_matches, dimensions_match, reversal_valid, published, same_batch, matches_fact, has_rate, *values in rows:
            if not raw_matches:
                raise TransactionLoadError("REC-003: Staged transaction differs from raw or overlaps quarantine")
            if not dimensions_match:
                raise TransactionLoadError("DWH-004: Missing historical dimension or invalid transaction account/customer")
            if not reversal_valid:
                raise TransactionLoadError("TRX-009: Invalid or repeated transaction reversal")
            if published:
                if not matches_fact:
                    raise TransactionLoadError("REC-003: Published transaction conflicts with the source or lineage")
                retained += same_batch
            elif prior_count is not None:
                raise TransactionLoadError("REC-003: Previously loaded transaction is missing")
            else:
                if not has_rate:
                    raise TransactionLoadError("REF-008: No eligible MID rate within five calendar days")
                pending.append((source, *values))

        if prior_count is not None:
            if retained != prior_inserted:
                raise TransactionLoadError("REC-003: Previously loaded transaction lineage does not reconcile")
        else:
            conn.execute("""
                INSERT INTO audit.transaction_fact_load (snapshot_id, matched_count, inserted_count)
                VALUES (%s,%s,%s)
            """, (snapshot_id, accepted, len(pending)))
            # Originals must be present before their reversals, irrespective of source row order.
            pending.sort(key=lambda row: row[3])
            with conn.cursor() as cursor:
                cursor.executemany("""
                    INSERT INTO dw.fact_transaction
                        (source_system, transaction_id, original_transaction_id, transaction_timestamp,
                         transaction_date_key, account_key, customer_key, product_key, branch_key,
                         channel_key, currency_key, transaction_type_key, transaction_status_code,
                         debit_credit_code, is_customer_initiated, amount_original, fx_rate_to_try,
                         fx_rate_date_key, fx_rate_type_code, eligible_transaction_count, load_batch_id,
                         source_record_no)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, pending)

    return {"snapshot_id": str(snapshot_id), "status": "REPLAYED" if prior_count is not None else "LOADED",
            "matched": accepted, "inserted": len(pending)}


_RESOLVE = """
    WITH batch AS (SELECT %s::text AS source_system, %s::uuid AS snapshot_id),
    staged AS (
        SELECT s.*, (s.transaction_timestamp AT TIME ZONE 'Europe/Istanbul')::date AS event_date
        FROM stg.transaction s JOIN batch USING (snapshot_id)
    ),
    resolved AS (
        SELECT s.*,
               s.record_no IS NOT NULL AND q.record_no IS NULL AND
               ROW(s.transaction_id,s.account_id,s.customer_id,s.transaction_timestamp,s.transaction_type_code,
                   s.channel_code,s.transaction_status,s.currency_code,s.amount,s.direction,
                   s.is_customer_initiated,s.original_transaction_id)
               IS NOT DISTINCT FROM
               ROW(r.payload->>'transaction_id',r.payload->>'account_id',r.payload->>'customer_id',
                   (r.payload->>'transaction_timestamp')::timestamptz,r.payload->>'transaction_type_code',
                   r.payload->>'channel_code',r.payload->>'transaction_status',r.payload->>'currency_code',
                   (r.payload->>'amount')::numeric,r.payload->>'direction',
                   (r.payload->>'is_customer_initiated')::boolean,r.payload->>'original_transaction_id')
                   AS raw_matches,
               d.date_key IS NOT NULL AND a.account_status='ACTIVE' AND a.currency_code=s.currency_code
               AND (s.customer_id=a.customer_id AND c.customer_key IS NOT NULL
                    OR s.customer_id IS NULL AND NOT s.is_customer_initiated)
               AND p.product_key IS NOT NULL AND b.branch_key IS NOT NULL AND ch.channel_key IS NOT NULL
               AND cc.currency_key IS NOT NULL AND t.transaction_type_key IS NOT NULL AS dimensions_match,
               CASE WHEN s.transaction_status='REVERSAL' THEN
                   o.transaction_status='SUCCESS' AND o.transaction_timestamp<s.transaction_timestamp
                   AND o.direction<>s.direction
                   AND ROW(o.account_id,o.customer_id,o.currency_code,o.amount,o.transaction_type_code)
                       IS NOT DISTINCT FROM
                       ROW(s.account_id,s.customer_id,s.currency_code,s.amount,s.transaction_type_code)
                   AND (rev.transaction_id IS NULL OR rev.transaction_id=s.transaction_id)
                   AND count(*) OVER (PARTITION BY s.original_transaction_id)=1
               ELSE s.original_transaction_id IS NULL END AS reversal_valid,
               d.date_key, a.account_key,
               CASE WHEN s.customer_id IS NULL THEN 0 ELSE c.customer_key END AS customer_key,
               p.product_key,b.branch_key,ch.channel_key,cc.currency_key,t.transaction_type_key,
               fx.rate_to_try,fx.rate_date_key,fx.rate_type_code,
               CASE WHEN s.transaction_status='SUCCESS' AND s.is_customer_initiated
                    AND t.is_financial AND t.is_active_customer_eligible
                    AND s.original_transaction_id IS NULL THEN 1 ELSE 0 END AS eligible_count,
               f.load_batch_id AS previous_batch, f.source_record_no AS previous_record,
               f AS published
        FROM batch
        JOIN raw.source_record r USING (snapshot_id)
        LEFT JOIN staged s USING (snapshot_id,record_no)
        LEFT JOIN audit.quarantine_record q USING (snapshot_id,record_no)
        LEFT JOIN dw.dim_date d ON d.full_date=s.event_date AND d.date_key>0
        LEFT JOIN dw.dim_account a ON a.source_system=batch.source_system AND a.account_id=s.account_id
          AND a.account_key>0 AND s.event_date <@ daterange(a.effective_from,a.effective_to,'[)')
        LEFT JOIN dw.dim_customer c ON c.source_system=batch.source_system AND c.customer_id=s.customer_id
          AND c.customer_key>0 AND s.event_date <@ daterange(c.effective_from,c.effective_to,'[)')
        LEFT JOIN dw.dim_product p ON p.source_system=batch.source_system AND p.product_code=a.product_code
          AND p.product_key>0 AND s.event_date <@ daterange(p.effective_from,p.effective_to,'[)')
        LEFT JOIN dw.dim_branch b ON b.source_system=batch.source_system AND b.branch_code=a.servicing_branch_code
          AND b.branch_key>0 AND s.event_date <@ daterange(b.effective_from,b.effective_to,'[)')
        LEFT JOIN dw.dim_channel ch ON ch.source_system=batch.source_system AND ch.channel_code=s.channel_code
          AND ch.channel_key>0 AND s.event_date <@ daterange(ch.effective_from,ch.effective_to,'[)')
        LEFT JOIN dw.dim_transaction_type t ON t.source_system=batch.source_system
          AND t.transaction_type_code=s.transaction_type_code AND t.transaction_type_key>0
          AND s.event_date <@ daterange(t.effective_from,t.effective_to,'[)')
        LEFT JOIN dw.dim_currency cc ON cc.currency_code=s.currency_code AND cc.currency_key>0
        LEFT JOIN dw.fact_transaction f ON f.source_system=batch.source_system AND f.transaction_id=s.transaction_id
        LEFT JOIN dw.fact_transaction rev ON rev.source_system=batch.source_system
          AND rev.original_transaction_id=s.original_transaction_id
        LEFT JOIN dw.fact_transaction orig ON orig.source_system=batch.source_system
          AND orig.transaction_id=s.original_transaction_id
        LEFT JOIN LATERAL (
            SELECT x.payload->>'account_id' AS account_id,x.payload->>'customer_id' AS customer_id,
                   orig.transaction_status_code AS transaction_status,orig.transaction_timestamp,
                   orig.debit_credit_code AS direction,x.payload->>'currency_code' AS currency_code,
                   orig.amount_original AS amount,x.payload->>'transaction_type_code' AS transaction_type_code
            FROM raw.source_record x
            WHERE (x.snapshot_id,x.record_no)=(orig.load_batch_id,orig.source_record_no)
            UNION ALL
            SELECT x.account_id,x.customer_id,x.transaction_status,x.transaction_timestamp,x.direction,
                   x.currency_code,x.amount,x.transaction_type_code
            FROM staged x
            WHERE orig.transaction_id IS NULL AND x.transaction_id=s.original_transaction_id
        ) o ON true
        LEFT JOIN LATERAL (
            SELECT 1::numeric AS rate_to_try,d.date_key AS rate_date_key,NULL::text AS rate_type_code
            WHERE s.currency_code='TRY'
            UNION ALL
            (SELECT x.rate_to_try,x.rate_date_key,x.rate_type_code
             FROM dw.fact_fx_rate_daily x
             WHERE s.currency_code<>'TRY' AND x.currency_key=cc.currency_key AND x.rate_type_code='MID'
               AND x.rate_date_key BETWEEN to_char(s.event_date-5,'YYYYMMDD')::integer AND d.date_key
               AND (x.rate_date_key=d.date_key OR x.is_fallback_eligible)
               AND (f.transaction_id IS NULL OR x.rate_date_key=f.fx_rate_date_key)
             ORDER BY x.rate_date_key DESC LIMIT 1)
        ) fx ON true
    )
    SELECT raw_matches,dimensions_match,reversal_valid,previous_batch IS NOT NULL,previous_batch=snapshot_id,
           ROW((published).original_transaction_id,(published).transaction_timestamp,
               (published).transaction_date_key,(published).account_key,(published).customer_key,
               (published).product_key,(published).branch_key,(published).channel_key,(published).currency_key,
               (published).transaction_type_key,(published).transaction_status_code,(published).debit_credit_code,
               (published).is_customer_initiated,(published).amount_original,(published).fx_rate_to_try,
               (published).fx_rate_date_key,(published).fx_rate_type_code,(published).eligible_transaction_count)
           IS NOT DISTINCT FROM
           ROW(original_transaction_id,transaction_timestamp,date_key,account_key,customer_key,product_key,
               branch_key,channel_key,currency_key,transaction_type_key,transaction_status,direction,
               is_customer_initiated,amount,rate_to_try,rate_date_key,rate_type_code,eligible_count)
           AND (previous_batch<>snapshot_id OR previous_record=record_no),rate_to_try IS NOT NULL,
           transaction_id,original_transaction_id,transaction_timestamp,date_key,account_key,customer_key,
           product_key,branch_key,channel_key,currency_key,transaction_type_key,transaction_status,direction,
           is_customer_initiated,amount,rate_to_try,rate_date_key,rate_type_code,eligible_count,snapshot_id,record_no
    FROM resolved ORDER BY record_no
"""
