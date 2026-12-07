"""Publish reconciled daily account balances with historical dimensions and FX lineage."""


class AccountBalanceLoadError(ValueError):
    """A staged balance extract cannot be reconciled or published."""


def load_account_balances(conn, snapshot_id):
    with conn.transaction():
        if conn.execute("SHOW transaction_isolation").fetchone()[0] != "read committed":
            raise AccountBalanceLoadError("Balance loads require READ COMMITTED transaction isolation")
        conn.execute("SELECT pg_advisory_xact_lock(610317)")
        source = conn.execute("""
            SELECT s.source_system, s.row_count, g.raw_count, g.accepted_count, g.quarantined_count,
                   a.matched_count, a.inserted_count
            FROM audit.snapshot_inventory s
            JOIN audit.staging_run g USING (snapshot_id)
            LEFT JOIN audit.account_balance_fact_load a USING (snapshot_id)
            WHERE s.snapshot_id=%s AND s.dataset_code='src_daily_account_balance' AND s.status='SUCCEEDED'
        """, (snapshot_id,)).fetchone()
        if source is None:
            raise AccountBalanceLoadError("Expected a completed staging run for src_daily_account_balance")
        source_system, expected, raw, accepted, quarantined, prior_count, prior_inserted = source
        if quarantined or expected != raw or raw != accepted or prior_count not in (None, accepted):
            raise AccountBalanceLoadError("REC-001: Balance extract or prior load audit does not reconcile")

        rows = conn.execute(_RESOLVE_BALANCES, (source_system, snapshot_id)).fetchall()
        if len(rows) != accepted:
            raise AccountBalanceLoadError("REC-001: Balance row count differs from the staging audit")

        pending = []
        for (record_no, matches_raw, quarantine_no, date_key, account_key, status, account_currency,
             customer_key, product_key, branch_key, currency_key, code, ledger, available,
             rate, rate_date_key, rate_type, existing, matches_fact) in rows:
            if not matches_raw or quarantine_no is not None:
                raise AccountBalanceLoadError("REC-001: Staged balance differs from raw or overlaps quarantine")
            if account_key is None or status != "ACTIVE":
                raise AccountBalanceLoadError("ACC-005: Balance falls outside the active account lifecycle")
            if currency_key is None or account_currency != code:
                raise AccountBalanceLoadError("ACC-006: Balance currency is unknown or differs from the account")
            if None in (date_key, customer_key, product_key, branch_key):
                raise AccountBalanceLoadError("DWH-004: Balance date or historical dimension is missing")
            if existing:
                if not matches_fact:
                    raise AccountBalanceLoadError("REC-002: Published balance conflicts with the source or lineage")
            elif prior_count is not None:
                raise AccountBalanceLoadError("REC-002: Previously loaded balance is missing")
            else:
                if rate is None:
                    raise AccountBalanceLoadError("REF-008: No eligible MID rate within five calendar days")
                pending.append((date_key, account_key, customer_key, product_key, branch_key, currency_key,
                                ledger, available, rate, rate_date_key, rate_type, snapshot_id, record_no))

        if prior_count is not None:
            retained = conn.execute("""
                SELECT count(*) FROM dw.fact_account_balance_daily WHERE load_batch_id=%s
            """, (snapshot_id,)).fetchone()[0]
            if retained != prior_inserted:
                raise AccountBalanceLoadError("REC-002: Previously loaded balance lineage does not reconcile")
        else:
            conn.execute("""
                INSERT INTO audit.account_balance_fact_load (snapshot_id, matched_count, inserted_count)
                VALUES (%s,%s,%s)
            """, (snapshot_id, accepted, len(pending)))
            with conn.cursor() as cursor:
                cursor.executemany("""
                    INSERT INTO dw.fact_account_balance_daily
                        (balance_date_key, account_key, customer_key, product_key, branch_key, currency_key,
                         ledger_balance_original, available_balance_original, fx_rate_to_try,
                         fx_rate_date_key, fx_rate_type_code, load_batch_id, source_record_no)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, pending)

    return {"snapshot_id": str(snapshot_id), "status": "REPLAYED" if prior_count is not None else "LOADED",
            "matched": accepted, "inserted": len(pending)}


# Resolve all dependency keys in one statement snapshot. Reuse the original FX date
# for published grains so late rates cannot silently change their valuation.
_RESOLVE_BALANCES = """
    SELECT r.record_no,
           (s.account_id = r.payload->>'account_id'
            AND s.balance_date = (r.payload->>'balance_date')::date
            AND s.currency_code = r.payload->>'currency_code'
            AND s.ledger_balance = (r.payload->>'ledger_balance')::numeric
            AND s.available_balance = (r.payload->>'available_balance')::numeric),
           q.record_no, d.date_key, a.account_key, a.account_status, a.currency_code,
           c.customer_key, p.product_key, b.branch_key, cc.currency_key, s.currency_code,
           s.ledger_balance, s.available_balance, fx.rate_to_try, fx.rate_date_key, fx.rate_type_code,
           f.account_key IS NOT NULL,
           ROW(f.customer_key, f.product_key, f.branch_key,
               f.ledger_balance_original, f.available_balance_original,
               f.fx_rate_to_try, f.fx_rate_date_key, f.fx_rate_type_code)
           IS NOT DISTINCT FROM
           ROW(c.customer_key, p.product_key, b.branch_key, s.ledger_balance, s.available_balance,
               fx.rate_to_try, fx.rate_date_key, fx.rate_type_code)
           AND (f.load_batch_id<>r.snapshot_id OR f.source_record_no=r.record_no)
    FROM raw.source_record r
    LEFT JOIN stg.daily_account_balance s USING (snapshot_id, record_no)
    LEFT JOIN audit.quarantine_record q USING (snapshot_id, record_no)
    LEFT JOIN dw.dim_date d ON d.full_date=s.balance_date AND d.date_key > 0
    LEFT JOIN dw.dim_account a ON a.source_system=%s AND a.account_id=s.account_id AND a.account_key > 0
      AND s.balance_date <@ daterange(a.effective_from,a.effective_to,'[)')
    LEFT JOIN dw.dim_customer c ON c.source_system=a.source_system AND c.customer_id=a.customer_id
      AND c.customer_key > 0 AND s.balance_date <@ daterange(c.effective_from,c.effective_to,'[)')
    LEFT JOIN dw.dim_product p ON p.source_system=a.source_system AND p.product_code=a.product_code
      AND p.product_key > 0 AND s.balance_date <@ daterange(p.effective_from,p.effective_to,'[)')
    LEFT JOIN dw.dim_branch b ON b.source_system=a.source_system AND b.branch_code=a.servicing_branch_code
      AND b.branch_key > 0 AND s.balance_date <@ daterange(b.effective_from,b.effective_to,'[)')
    LEFT JOIN dw.dim_currency cc ON cc.currency_code=s.currency_code AND cc.currency_key > 0
    LEFT JOIN dw.fact_account_balance_daily f
      ON (f.account_key,f.balance_date_key,f.currency_key)=(a.account_key,d.date_key,cc.currency_key)
    LEFT JOIN LATERAL (
        SELECT 1::numeric AS rate_to_try, d.date_key AS rate_date_key, NULL::text AS rate_type_code
        WHERE s.currency_code='TRY'
        UNION ALL
        (SELECT x.rate_to_try, x.rate_date_key, x.rate_type_code
         FROM dw.fact_fx_rate_daily x
         WHERE s.currency_code<>'TRY' AND x.currency_key=cc.currency_key AND x.rate_type_code='MID'
           AND x.rate_date_key BETWEEN to_char(s.balance_date - 5, 'YYYYMMDD')::integer AND d.date_key
           AND (x.rate_date_key=d.date_key OR x.is_fallback_eligible)
           AND (f.account_key IS NULL OR x.rate_date_key=f.fx_rate_date_key)
         ORDER BY x.rate_date_key DESC LIMIT 1)
    ) fx ON true
    WHERE r.snapshot_id=%s ORDER BY r.record_no
"""
