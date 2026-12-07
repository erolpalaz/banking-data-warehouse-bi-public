CREATE VIEW audit.account_balance_discrepancy AS
SELECT l.snapshot_id, s.source_system, b.balance_date, b.currency_code,
       count(*) AS expected_count, count(f.account_key) AS actual_count,
       sum(b.ledger_balance) AS expected_ledger, sum(f.ledger_balance_original) AS actual_ledger,
       sum(b.available_balance) AS expected_available, sum(f.available_balance_original) AS actual_available
FROM audit.account_balance_fact_load l
JOIN audit.snapshot_inventory s USING (snapshot_id)
JOIN stg.daily_account_balance b USING (snapshot_id)
LEFT JOIN dw.dim_date d ON d.full_date = b.balance_date
LEFT JOIN dw.dim_currency c ON c.currency_code = b.currency_code
LEFT JOIN dw.dim_account a ON a.source_system = s.source_system AND a.account_id = b.account_id
    AND a.account_key > 0 AND b.balance_date <@ daterange(a.effective_from, a.effective_to, '[)')
LEFT JOIN dw.fact_account_balance_daily f ON f.account_key = a.account_key
    AND f.balance_date_key = d.date_key AND f.currency_key = c.currency_key
GROUP BY l.snapshot_id, s.source_system, b.balance_date, b.currency_code
HAVING count(*) <> count(f.account_key)
    OR abs(sum(b.ledger_balance) - sum(f.ledger_balance_original)) > 0.01
    OR abs(sum(b.available_balance) - sum(f.available_balance_original)) > 0.01;
