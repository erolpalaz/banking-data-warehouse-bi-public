CREATE VIEW audit.branch_trusted_financials AS
WITH publication AS (
    SELECT pointer.*, closing.source_extract_date AS financial_month_end
    FROM audit.branch_publication_pointer pointer
    LEFT JOIN raw.snapshot closing ON closing.snapshot_id = pointer.loan_snapshot_id
        AND closing.dataset_code = 'src_loan' AND closing.source_system = pointer.bank_source
),
branches AS (
    SELECT p.bank_source, p.fx_source, branch.branch_code, branch.region_code, branch.valid_from
    FROM publication p
    JOIN stg.branch branch ON branch.snapshot_id = p.branch_snapshot_id
        AND p.financial_month_end <@ daterange(branch.valid_from, branch.valid_to, '[)')
),
financial_rows AS (
    -- Match the selected balance revision by business grain. A replay can reuse an older fact.
    SELECT p.bank_source, p.fx_source, 'deposit' AS series, load.matched_count,
           fact.branch_key, history.branch_code, fact.currency_key, fact.fx_rate_date_key,
           fact.fx_rate_type_code, fact.fx_rate_to_try, p.fx_rate_snapshot_id,
           CASE WHEN account.account_status = 'ACTIVE' AND NOT account.is_technical
                     AND account.opened_at <= day.full_date
                     AND (account.closed_at IS NULL OR day.full_date < account.closed_at)
                     AND product.product_domain = 'DEPOSIT'
                THEN fact.ledger_balance_try END AS amount_try
    FROM publication p
    JOIN audit.account_balance_fact_load load ON load.snapshot_id = p.daily_account_balance_snapshot_id
    JOIN stg.daily_account_balance balance ON balance.snapshot_id = load.snapshot_id
        AND balance.balance_date = p.financial_month_end
    JOIN stg.account account ON account.snapshot_id = p.account_snapshot_id AND account.account_id = balance.account_id
    JOIN stg.account_branch_history history ON history.snapshot_id = p.account_branch_history_snapshot_id
        AND history.account_id = balance.account_id
        AND balance.balance_date <@ daterange(history.valid_from, history.valid_to, '[)')
    JOIN dw.dim_date day ON day.full_date = balance.balance_date AND day.is_month_end
    JOIN dw.dim_currency currency ON currency.currency_code = balance.currency_code
    JOIN dw.dim_account version ON version.source_system = p.bank_source AND version.account_id = balance.account_id
        AND balance.balance_date <@ daterange(version.effective_from, version.effective_to, '[)')
    JOIN dw.fact_account_balance_daily fact ON (fact.account_key, fact.balance_date_key, fact.currency_key) =
        (version.account_key, day.date_key, currency.currency_key)
        AND (fact.ledger_balance_original, fact.available_balance_original) =
            (balance.ledger_balance, balance.available_balance)
    JOIN dw.dim_product product ON product.product_key = fact.product_key
        AND product.product_code = account.product_code
    UNION ALL
    SELECT p.bank_source, p.fx_source, 'loan', load.matched_count,
           fact.branch_key, loan.branch_code, fact.currency_key, fact.fx_rate_date_key,
           fact.fx_rate_type_code, fact.fx_rate_to_try, p.fx_rate_snapshot_id,
           CASE WHEN fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
                THEN fact.outstanding_principal_try END
    FROM publication p
    JOIN audit.loan_monthly_fact_load load ON load.snapshot_id = p.loan_snapshot_id
    JOIN dw.fact_loan_snapshot_monthly fact ON fact.load_batch_id = load.snapshot_id
    JOIN stg.loan loan ON (loan.snapshot_id, loan.record_no) = (fact.load_batch_id, fact.source_record_no)
    JOIN dw.dim_date day ON day.date_key = fact.snapshot_date_key
        AND day.full_date = p.financial_month_end AND day.is_month_end
),
verified AS (
    SELECT entry.bank_source, entry.fx_source, entry.series, entry.branch_code, entry.amount_try,
           count(*) OVER feed = entry.matched_count
           AND bool_and(branch.branch_key IS NOT NULL AND (
               CASE WHEN currency.currency_code = 'TRY' THEN entry.fx_rate_to_try = 1 ELSE coalesce(
                   origin.source_system = chosen.source_system
                   AND origin.source_extract_date <= chosen.source_extract_date
                   AND rate.rate_to_try = entry.fx_rate_to_try, false) END
           )) OVER feed AS valid_feed
    FROM financial_rows entry
    JOIN dw.dim_currency currency ON currency.currency_key = entry.currency_key
    LEFT JOIN branches pinned USING (bank_source, fx_source, branch_code)
    LEFT JOIN dw.dim_branch branch ON branch.branch_key = entry.branch_key
        AND (branch.source_system, branch.branch_code, branch.region_code, branch.effective_from) =
            (entry.bank_source, pinned.branch_code, pinned.region_code, pinned.valid_from)
    LEFT JOIN dw.fact_fx_rate_daily rate ON (rate.rate_date_key, rate.currency_key, rate.rate_type_code) =
        (entry.fx_rate_date_key, entry.currency_key, entry.fx_rate_type_code)
    LEFT JOIN raw.snapshot origin ON origin.snapshot_id = rate.load_batch_id
        AND origin.dataset_code = 'src_fx_rate'
    LEFT JOIN raw.snapshot chosen ON chosen.snapshot_id = entry.fx_rate_snapshot_id
        AND chosen.dataset_code = 'src_fx_rate' AND chosen.source_system = entry.fx_source
    WINDOW feed AS (PARTITION BY entry.bank_source, entry.fx_source, entry.series)
),
integrity AS (
    SELECT bank_source, fx_source, count(DISTINCT series) FILTER (WHERE valid_feed) = 2 AS complete
    FROM verified
    GROUP BY bank_source, fx_source
),
amounts AS (
    SELECT bank_source, fx_source, branch_code,
           sum(amount_try) FILTER (WHERE series = 'deposit') AS total_deposits_try,
           sum(amount_try) FILTER (WHERE series = 'loan') AS gross_loan_balance_try
    FROM verified
    WHERE valid_feed
    GROUP BY bank_source, fx_source, branch_code
)
SELECT p.bank_source, p.fx_source, p.latest_decision, p.latest_as_of_date, p.freshness_warning,
       p.financial_month_end, b.branch_code, b.region_code,
       a.total_deposits_try, a.gross_loan_balance_try,
       CASE WHEN p.trusted_decision_id IS NOT NULL THEN NOT coalesce(i.complete, false) END
           AS financial_data_warning
FROM publication p
LEFT JOIN integrity i USING (bank_source, fx_source)
LEFT JOIN branches b USING (bank_source, fx_source)
LEFT JOIN amounts a USING (bank_source, fx_source, branch_code);
