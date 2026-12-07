CREATE FUNCTION audit.executive_deposit_balance(
    p_bank text, p_fx text, p_month_end date, p_snapshot uuid, p_fx_snapshot uuid
) RETURNS numeric
LANGUAGE sql STABLE AS $$
SELECT sum(fact.ledger_balance_try) FILTER (
    WHERE account.account_status = 'ACTIVE'
      AND NOT account.is_technical_account
      AND account.open_date <= day.full_date
      AND (account.close_date IS NULL OR day.full_date < account.close_date)
      AND product.product_domain = 'DEPOSIT'
) AS total_deposits_try
FROM audit.account_balance_fact_load load
JOIN raw.snapshot snapshot ON snapshot.snapshot_id = load.snapshot_id
    AND snapshot.dataset_code = 'src_daily_account_balance'
    AND snapshot.source_system = p_bank
    AND snapshot.source_extract_date = p_month_end
JOIN stg.daily_account_balance balance ON balance.snapshot_id = load.snapshot_id
JOIN dw.dim_date day ON day.full_date = balance.balance_date
JOIN dw.dim_currency currency ON currency.currency_code = balance.currency_code
JOIN dw.dim_account account ON account.source_system = p_bank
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
LEFT JOIN raw.snapshot selected_fx ON selected_fx.snapshot_id = p_fx_snapshot
    AND selected_fx.dataset_code = 'src_fx_rate'
    AND selected_fx.source_system = p_fx
WHERE load.snapshot_id = p_snapshot
  AND balance.balance_date = p_month_end
  AND day.is_month_end
HAVING count(*) = max(load.matched_count)
   AND bool_and(currency.currency_code = 'TRY' OR coalesce(
       rate_origin.source_system = selected_fx.source_system
       AND rate_origin.source_extract_date <= selected_fx.source_extract_date
       AND rate.rate_to_try = fact.fx_rate_to_try, false));
$$;

CREATE FUNCTION audit.executive_loan_balances(
    p_bank text, p_fx text, p_month_end date, p_snapshot uuid, p_fx_snapshot uuid
) RETURNS TABLE (
    gross_loan_balance_try numeric, par30_balance_try numeric,
    npl_balance_try numeric, observed_loan_balance_try numeric
)
LANGUAGE sql STABLE AS $$
SELECT sum(fact.outstanding_principal_try) FILTER (
    WHERE fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
) AS gross_loan_balance_try,
sum(CASE WHEN fact.is_par30 THEN fact.outstanding_principal_try ELSE 0 END) FILTER (
    WHERE fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
) AS par30_balance_try,
sum(CASE WHEN fact.is_npl THEN fact.outstanding_principal_try ELSE 0 END) FILTER (
    WHERE fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
) AS npl_balance_try,
-- KPI-008 distinguishes an observed portfolio with no eligible loans from a missing portfolio.
coalesce(sum(fact.outstanding_principal_try) FILTER (
    WHERE fact.loan_status = 'ACTIVE' AND NOT fact.is_written_off
), 0) AS observed_loan_balance_try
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
LEFT JOIN raw.snapshot selected_fx ON selected_fx.snapshot_id = p_fx_snapshot
    AND selected_fx.dataset_code = 'src_fx_rate'
    AND selected_fx.source_system = p_fx
WHERE load.snapshot_id = p_snapshot
  AND dimension.source_system = p_bank
  AND day.full_date = p_month_end
HAVING count(*) = max(load.matched_count)
   AND bool_and(currency.currency_code = 'TRY' OR coalesce(
       rate_origin.source_system = selected_fx.source_system
       AND rate_origin.source_extract_date <= selected_fx.source_extract_date
       AND rate.rate_to_try = fact.fx_rate_to_try, false));
$$;

CREATE OR REPLACE VIEW audit.executive_trusted_deposits AS
SELECT pointer.bank_source, pointer.fx_source, pointer.latest_decision,
       pointer.latest_as_of_date, pointer.trusted_as_of_date, pointer.freshness_warning,
       audit.executive_deposit_balance(
           pointer.bank_source, pointer.fx_source,
           coalesce((trusted.request #>> '{src_loan,1}')::date, pointer.trusted_as_of_date),
           pointer.daily_account_balance_snapshot_id, pointer.fx_rate_snapshot_id
       ) AS total_deposits_try
FROM audit.executive_publication_pointer pointer
LEFT JOIN audit.publish_decision trusted ON trusted.decision_id = pointer.trusted_decision_id;

CREATE OR REPLACE VIEW audit.executive_trusted_kpis AS
SELECT deposits.*, loans.gross_loan_balance_try, loans.par30_balance_try, loans.npl_balance_try,
       prior.month_end AS previous_trusted_as_of_date,
       audit.executive_deposit_balance(
           pointer.bank_source, pointer.fx_source, prior.month_end,
           (prior.evidence #>> '{src_daily_account_balance,snapshot}')::uuid,
           (prior.evidence #>> '{src_fx_rate,snapshot}')::uuid
       ) AS previous_deposits_try,
       loans.observed_loan_balance_try AS current_growth_loan_balance_try,
       prior_loans.observed_loan_balance_try AS previous_growth_loan_balance_try
FROM audit.executive_publication_pointer pointer
JOIN audit.executive_trusted_deposits deposits USING (bank_source, fx_source)
LEFT JOIN audit.publish_decision trusted ON trusted.decision_id = pointer.trusted_decision_id
LEFT JOIN dw.dim_date month_end
    ON month_end.full_date = coalesce((trusted.request #>> '{src_loan,1}')::date, pointer.trusted_as_of_date)
    AND month_end.is_month_end
LEFT JOIN LATERAL audit.executive_loan_balances(
    pointer.bank_source, pointer.fx_source, month_end.full_date,
    pointer.loan_snapshot_id, pointer.fx_rate_snapshot_id
) loans ON true
LEFT JOIN LATERAL (
    SELECT date_trunc('month', month_end.full_date::timestamp)::date - 1 AS month_end, decision.evidence
    FROM audit.publish_decision decision
    WHERE decision.data_product_code = 'mart_executive_kpi_monthly'
      AND decision.request #>> '{src_loan,0}' = pointer.bank_source
      AND decision.request #>> '{src_fx_rate,0}' = pointer.fx_source
      AND coalesce((decision.request #>> '{src_loan,1}')::date, decision.as_of_date)
          = date_trunc('month', month_end.full_date::timestamp)::date - 1
      AND decision.as_of_date <= pointer.trusted_as_of_date
      AND decision.decided_at <= pointer.trusted_decided_at
      -- A block retains the last trustworthy decision for the same closing month.
      AND decision.decision IN ('PASS', 'WARN')
    ORDER BY decision.as_of_date DESC, decision.decided_at DESC, decision.decision_id DESC
    LIMIT 1
) prior ON true
LEFT JOIN LATERAL audit.executive_loan_balances(
    pointer.bank_source, pointer.fx_source, prior.month_end,
    (prior.evidence #>> '{src_loan,snapshot}')::uuid,
    (prior.evidence #>> '{src_fx_rate,snapshot}')::uuid
) prior_loans ON true;

