with loans as (
    select l.source_system, d.full_date as month_end,
           sum(f.outstanding_principal_try) as principal_try
    from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.snapshot_date_key
    join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
    where d.is_month_end and f.loan_status = 'ACTIVE' and not f.is_written_off
    group by l.source_system, d.full_date
), deposits as (
    select a.source_system, d.full_date as month_end,
           sum(f.ledger_balance_try) as deposits_try
    from {{ source('warehouse', 'fact_account_balance_daily') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.balance_date_key
    join {{ source('warehouse', 'dim_account') }} as a on a.account_key = f.account_key
    join {{ source('warehouse', 'dim_product') }} as p on p.product_key = f.product_key
    where d.is_month_end and p.product_domain = 'DEPOSIT'
      and a.account_status = 'ACTIVE' and not a.is_technical_account
      and d.full_date <@ daterange(a.open_date, a.close_date, '[)')
    group by a.source_system, d.full_date
), expected as (
    select source_system, month_end, principal_try, deposits_try,
           principal_try / nullif(deposits_try, 0) as ratio
    from loans
    full outer join deposits using (source_system, month_end)
), mart as (
    select source_system, month_end, gross_loan_balance_try, total_deposits_try, loan_to_deposit_ratio,
           count(*) over (partition by source_system, month_end) as row_count
    from {{ ref('kpi_003_monthly_loan_to_deposit_ratio') }}
)
select source_system, month_end,
       e.principal_try as expected_principal_try, m.gross_loan_balance_try as mart_principal_try,
       e.deposits_try as expected_deposits_try, m.total_deposits_try as mart_deposits_try,
       e.ratio as expected_ratio, m.loan_to_deposit_ratio as mart_ratio,
       m.row_count as mart_row_count
from expected as e
full outer join mart as m using (source_system, month_end)
where e.source_system is null
   or m.source_system is null
   or m.row_count <> 1
   or (e.principal_try is null) <> (m.gross_loan_balance_try is null)
   or (e.deposits_try is null) <> (m.total_deposits_try is null)
   or (e.ratio is null) <> (m.loan_to_deposit_ratio is null)
   or abs(e.principal_try - m.gross_loan_balance_try) > greatest(0.01, abs(e.principal_try) * 0.00000001)
   or abs(e.deposits_try - m.total_deposits_try) > greatest(0.01, abs(e.deposits_try) * 0.00000001)
   or abs(e.ratio - m.loan_to_deposit_ratio) > 0.00000001
