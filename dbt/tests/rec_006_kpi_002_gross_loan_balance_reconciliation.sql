with expected as (
    select
        l.source_system,
        d.full_date as month_end,
        count(distinct l.loan_id) as loan_count,
        sum(f.outstanding_principal_try) as principal_try
    from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.snapshot_date_key
    join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
    where d.is_month_end
      and f.loan_status = 'ACTIVE'
      and not f.is_written_off
    group by l.source_system, d.full_date
), mart as (
    select
        source_system,
        month_end,
        eligible_loan_count,
        gross_loan_balance_try,
        count(*) over (partition by source_system, month_end) as row_count
    from {{ ref('kpi_002_monthly_gross_loan_balance') }}
)
select source_system, month_end,
       e.loan_count as expected_loan_count, m.eligible_loan_count as mart_loan_count,
       e.principal_try as expected_principal_try, m.gross_loan_balance_try as mart_principal_try,
       m.row_count as mart_row_count
from expected as e
full outer join mart as m using (source_system, month_end)
where e.source_system is null
   or m.source_system is null
   or m.row_count <> 1
   or e.loan_count is distinct from m.eligible_loan_count
   or m.gross_loan_balance_try is null
   or abs(e.principal_try - m.gross_loan_balance_try) > greatest(0.01, abs(e.principal_try) * 0.00000001)
