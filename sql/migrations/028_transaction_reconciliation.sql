CREATE VIEW audit.transaction_discrepancy AS
WITH staged AS (
    SELECT l.snapshot_id, s.source_system, t.transaction_id,
           (t.transaction_timestamp AT TIME ZONE 'Europe/Istanbul')::date AS event_date,
           t.transaction_status AS status_code, t.currency_code,
           CASE WHEN t.direction = 'DEBIT' THEN -t.amount ELSE t.amount END AS signed_amount
    FROM audit.transaction_fact_load l
    JOIN audit.snapshot_inventory s USING (snapshot_id)
    JOIN stg.transaction t USING (snapshot_id)
), fact_membership AS (
    SELECT snapshot_id, source_system, transaction_id FROM staged
    UNION
    SELECT load_batch_id, source_system, transaction_id FROM dw.fact_transaction
), expected AS (
    SELECT snapshot_id, source_system, event_date, status_code, currency_code,
           count(*) AS expected_count, sum(signed_amount) AS expected_amount
    FROM staged
    GROUP BY snapshot_id, source_system, event_date, status_code, currency_code
), actual AS (
    SELECT m.snapshot_id, m.source_system, d.full_date AS event_date,
           f.transaction_status_code AS status_code, c.currency_code,
           count(*) AS actual_count, sum(f.signed_amount_original) AS actual_amount
    FROM fact_membership m
    JOIN dw.fact_transaction f USING (source_system, transaction_id)
    JOIN dw.dim_date d ON d.date_key = f.transaction_date_key
    JOIN dw.dim_currency c USING (currency_key)
    GROUP BY m.snapshot_id, m.source_system, d.full_date, f.transaction_status_code, c.currency_code
)
SELECT snapshot_id, source_system, event_date, status_code, currency_code,
       expected_count, actual_count, expected_amount, actual_amount
FROM expected FULL JOIN actual USING (snapshot_id, source_system, event_date, status_code, currency_code)
WHERE expected_count IS DISTINCT FROM actual_count
   OR abs(expected_amount - actual_amount) > 0.01;
