CREATE VIEW audit.executive_trusted_deposits AS
SELECT pointer.bank_source, pointer.fx_source, pointer.latest_decision,
       pointer.latest_as_of_date, pointer.trusted_as_of_date, pointer.freshness_warning,
       deposits.total_deposits_try
FROM audit.executive_publication_pointer pointer
LEFT JOIN LATERAL (
    SELECT sum(fact.ledger_balance_try) FILTER (
        WHERE account.account_status = 'ACTIVE'
          AND NOT account.is_technical_account
          AND account.open_date <= day.full_date
          AND (account.close_date IS NULL OR day.full_date < account.close_date)
          AND product.product_domain = 'DEPOSIT'
    ) AS total_deposits_try
    FROM audit.account_balance_fact_load load
    JOIN stg.daily_account_balance balance USING (snapshot_id)
    JOIN dw.dim_date day ON day.full_date = balance.balance_date
    JOIN dw.dim_currency currency ON currency.currency_code = balance.currency_code
    JOIN dw.dim_account account ON account.source_system = pointer.bank_source
        AND account.account_id = balance.account_id
        AND balance.balance_date <@ daterange(account.effective_from, account.effective_to, '[)')
    -- A completed revision can reuse immutable fact rows from an earlier load.
    JOIN dw.fact_account_balance_daily fact
        ON (fact.account_key, fact.balance_date_key, fact.currency_key) =
           (account.account_key, day.date_key, currency.currency_key)
        AND fact.ledger_balance_original = balance.ledger_balance
        AND fact.available_balance_original = balance.available_balance
    JOIN dw.dim_product product ON product.product_key = fact.product_key
    LEFT JOIN dw.fact_fx_rate_daily rate
        ON (rate.rate_date_key, rate.currency_key, rate.rate_type_code) =
           (fact.fx_rate_date_key, fact.currency_key, fact.fx_rate_type_code)
    LEFT JOIN raw.snapshot rate_origin ON rate_origin.snapshot_id = rate.load_batch_id
    LEFT JOIN raw.snapshot selected_fx ON selected_fx.snapshot_id = pointer.fx_rate_snapshot_id
        AND selected_fx.dataset_code = 'src_fx_rate'
        AND selected_fx.source_system = pointer.fx_source
    WHERE load.snapshot_id = pointer.daily_account_balance_snapshot_id
      AND balance.balance_date = pointer.trusted_as_of_date
      AND day.is_month_end
    HAVING count(*) = max(load.matched_count)
       AND bool_and(currency.currency_code = 'TRY' OR coalesce(
           rate_origin.source_system = selected_fx.source_system
           AND rate_origin.source_extract_date <= selected_fx.source_extract_date, false))
) deposits ON true;
