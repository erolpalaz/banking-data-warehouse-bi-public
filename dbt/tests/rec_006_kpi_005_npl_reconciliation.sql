with portfolio as (
    select l.source_system, d.full_date as month_end,
           sum(case when f.is_npl then f.outstanding_principal_try else 0 end) as npl_try,
           sum(f.outstanding_principal_try) as portfolio_try
    from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.snapshot_date_key
    join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
    where d.is_month_end and f.loan_status = 'ACTIVE' and not f.is_written_off
    group by l.source_system, d.full_date
), expected as (
    select source_system, month_end, npl_try, portfolio_try,
           npl_try / nullif(portfolio_try, 0) as ratio
    from portfolio
), mart as (
    select source_system, month_end, npl_balance_try, gross_loan_balance_try, npl_ratio,
           count(*) over (partition by source_system, month_end) as row_count
    from {{ ref('kpi_005_monthly_npl') }}
)
select source_system, month_end,
       e.npl_try as expected_npl_try, m.npl_balance_try as mart_npl_try,
       e.portfolio_try as expected_portfolio_try, m.gross_loan_balance_try as mart_portfolio_try,
       e.ratio as expected_ratio, m.npl_ratio as mart_ratio,
       m.row_count as mart_row_count
from expected as e
full outer join mart as m using (source_system, month_end)
where e.source_system is null
   or m.source_system is null
   or m.row_count <> 1
   or m.npl_balance_try is null
   or m.gross_loan_balance_try is null
   or (e.ratio is null) <> (m.npl_ratio is null)
   or abs(e.npl_try - m.npl_balance_try) > greatest(0.01, abs(e.npl_try) * 0.00000001)
   or abs(e.portfolio_try - m.gross_loan_balance_try) > greatest(0.01, abs(e.portfolio_try) * 0.00000001)
   or abs(e.ratio - m.npl_ratio) > 0.00000001
