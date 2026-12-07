CREATE VIEW audit.portfolio_trusted_quality AS
SELECT pointer.bank_source, pointer.fx_source, pointer.latest_decision, pointer.latest_as_of_date,
       pointer.freshness_warning, pointer.trusted_decision, pointer.trusted_as_of_date,
       closing.full_date AS portfolio_month_end,
       loans.gross_loan_balance_try, loans.par30_balance_try, loans.npl_balance_try,
       pointer.trusted_decision_id IS NOT NULL
           AND loans.observed_loan_balance_try IS NULL AS portfolio_data_warning
FROM audit.portfolio_publication_pointer pointer
LEFT JOIN raw.snapshot snapshot ON snapshot.snapshot_id = pointer.loan_snapshot_id
    AND snapshot.dataset_code = 'src_loan' AND snapshot.source_system = pointer.bank_source
LEFT JOIN dw.dim_date closing ON closing.full_date = snapshot.source_extract_date AND closing.is_month_end
LEFT JOIN LATERAL audit.executive_loan_balances(
    pointer.bank_source, pointer.fx_source, closing.full_date,
    pointer.loan_snapshot_id, pointer.fx_rate_snapshot_id
) loans ON true;
