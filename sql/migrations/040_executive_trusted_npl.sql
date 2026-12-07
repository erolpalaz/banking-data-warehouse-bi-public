CREATE OR REPLACE VIEW audit.executive_trusted_kpis AS
SELECT deposits.*, loans.gross_loan_balance_try, loans.par30_balance_try, loans.npl_balance_try
FROM audit.executive_publication_pointer pointer
JOIN audit.executive_trusted_deposits deposits USING (bank_source, fx_source)
LEFT JOIN LATERAL (
    SELECT sum(fact.outstanding_principal_try) FILTER (
        WHERE fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
    ) AS gross_loan_balance_try,
    sum(CASE WHEN fact.is_par30 THEN fact.outstanding_principal_try ELSE 0 END) FILTER (
        WHERE fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
    ) AS par30_balance_try,
    sum(CASE WHEN fact.is_npl THEN fact.outstanding_principal_try ELSE 0 END) FILTER (
        WHERE fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
    ) AS npl_balance_try
    FROM audit.loan_monthly_fact_load load
    JOIN audit.loan_dimension_load dimension USING (snapshot_id)
    JOIN dw.dim_date day ON day.full_date = dimension.extract_date AND day.is_month_end
    JOIN dw.fact_loan_snapshot_monthly fact
        ON fact.load_batch_id = load.snapshot_id AND fact.snapshot_date_key = day.date_key
    JOIN dw.dim_loan loan ON loan.loan_key = fact.loan_key AND loan.source_system = dimension.source_system
    JOIN dw.dim_currency currency ON currency.currency_key = fact.currency_key
    LEFT JOIN dw.fact_fx_rate_daily rate
        ON (rate.rate_date_key, rate.currency_key, rate.rate_type_code) =
           (fact.fx_rate_date_key, fact.currency_key, fact.fx_rate_type_code)
    LEFT JOIN raw.snapshot rate_origin ON rate_origin.snapshot_id = rate.load_batch_id
    LEFT JOIN raw.snapshot selected_fx ON selected_fx.snapshot_id = pointer.fx_rate_snapshot_id
        AND selected_fx.dataset_code = 'src_fx_rate'
        AND selected_fx.source_system = pointer.fx_source
    WHERE load.snapshot_id = pointer.loan_snapshot_id
      AND dimension.source_system = pointer.bank_source
      AND day.full_date = pointer.trusted_as_of_date
    HAVING count(*) = max(load.matched_count)
       AND bool_and(currency.currency_code = 'TRY' OR coalesce(
           rate_origin.source_system = selected_fx.source_system
           AND rate_origin.source_extract_date <= selected_fx.source_extract_date
           AND rate.rate_to_try = fact.fx_rate_to_try, false))
) loans ON true;
