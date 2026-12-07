CREATE VIEW audit.payment_allocation_discrepancy AS
WITH expected AS (
    SELECT l.source_system, l.allocation_snapshot_id, p.record_no AS payment_record_no,
           p.payment_id, p.currency_code, p.payment_total, count(a.record_no) AS expected_parts
    FROM audit.loan_payment_allocation_fact_load l
    JOIN stg.loan_payment p ON p.snapshot_id = l.payment_snapshot_id
    LEFT JOIN stg.loan_payment_allocation a
      ON a.snapshot_id = l.allocation_snapshot_id AND a.payment_id = p.payment_id
    GROUP BY l.source_system, l.allocation_snapshot_id, p.record_no, p.payment_id,
             p.currency_code, p.payment_total
), actual AS (
    SELECT f.load_batch_id AS allocation_snapshot_id, f.payment_record_no,
           f.payment_id, c.currency_code, count(*) AS actual_parts,
           sum(f.total_allocation_original) AS actual_total
    FROM dw.fact_loan_payment_allocation f
    JOIN dw.dim_currency c USING (currency_key)
    GROUP BY f.load_batch_id, f.payment_record_no, f.payment_id, c.currency_code
)
SELECT allocation_snapshot_id, payment_record_no, payment_id, currency_code,
       expected_parts, actual_parts, payment_total, actual_total
FROM expected FULL JOIN actual
USING (allocation_snapshot_id, payment_record_no, payment_id, currency_code)
WHERE expected_parts IS DISTINCT FROM actual_parts
   OR abs(payment_total - actual_total) > 0.01;
