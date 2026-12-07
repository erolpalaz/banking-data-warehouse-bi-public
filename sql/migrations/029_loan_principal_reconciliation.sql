CREATE VIEW audit.loan_principal_discrepancy AS
WITH paid AS (
    SELECT p.load_batch_id, payment.loan_id, sum(a.principal_paid) AS principal_paid
    FROM audit.loan_monthly_fact_input p
    JOIN stg.loan_payment payment ON payment.snapshot_id = p.input_snapshot_id
    JOIN audit.loan_monthly_fact_input i ON i.load_batch_id = p.load_batch_id
    JOIN stg.loan_payment_allocation a
      ON a.snapshot_id = i.input_snapshot_id AND a.payment_id = payment.payment_id
    GROUP BY p.load_batch_id, payment.loan_id
), written_off AS (
    SELECT i.load_batch_id, e.loan_id, sum(e.principal_writeoff) AS principal_written_off
    FROM audit.loan_monthly_fact_input i
    JOIN stg.loan_status_event e ON e.snapshot_id = i.input_snapshot_id
    WHERE e.event_type = 'WRITE_OFF'
    GROUP BY i.load_batch_id, e.loan_id
), source_principal AS (
    SELECT l.snapshot_id, l.extract_date AS month_end, s.currency_code, s.record_no,
           s.disbursed_principal - coalesce(p.principal_paid, 0)
               - coalesce(w.principal_written_off, 0) AS original_principal
    FROM audit.loan_monthly_fact_load b
    JOIN audit.loan_dimension_load l USING (snapshot_id)
    JOIN stg.loan s USING (snapshot_id)
    LEFT JOIN paid p ON p.load_batch_id = l.snapshot_id AND p.loan_id = s.loan_id
    LEFT JOIN written_off w ON w.load_batch_id = l.snapshot_id AND w.loan_id = s.loan_id
), valued AS (
    SELECT s.*, CASE WHEN s.currency_code = 'TRY' THEN s.original_principal
                     ELSE round(s.original_principal * x.rate_to_try, 2) END AS try_principal
    FROM source_principal s
    LEFT JOIN dw.fact_loan_snapshot_monthly f
      ON f.load_batch_id = s.snapshot_id AND f.source_record_no = s.record_no
    LEFT JOIN dw.dim_currency c ON c.currency_code = s.currency_code
    LEFT JOIN dw.fact_fx_rate_daily x
      ON x.rate_date_key = f.fx_rate_date_key AND x.currency_key = c.currency_key
      AND x.rate_type_code = 'MID' AND f.fx_rate_type_code = 'MID'
), expected AS (
    SELECT snapshot_id, month_end, currency_code, count(*) AS expected_count,
           count(try_principal) AS valued_count, sum(original_principal) AS expected_original,
           sum(try_principal) AS expected_try
    FROM valued
    GROUP BY snapshot_id, month_end, currency_code
), actual AS (
    SELECT f.load_batch_id AS snapshot_id, d.full_date AS month_end, c.currency_code,
           count(*) AS actual_count, sum(f.outstanding_principal_original) AS actual_original,
           sum(f.outstanding_principal_try) AS actual_try
    FROM dw.fact_loan_snapshot_monthly f
    JOIN dw.dim_date d ON d.date_key = f.snapshot_date_key
    JOIN dw.dim_currency c USING (currency_key)
    GROUP BY f.load_batch_id, d.full_date, c.currency_code
)
SELECT snapshot_id, month_end, currency_code, expected_count, actual_count, valued_count,
       expected_original, actual_original, expected_try, actual_try
FROM expected FULL JOIN actual USING (snapshot_id, month_end, currency_code)
WHERE expected_count IS DISTINCT FROM actual_count
   OR valued_count <> expected_count
   OR abs(expected_original - actual_original) > 0.01
   OR abs(expected_try - actual_try) > greatest(0.01, abs(expected_try) * 0.00000001);
