with monthly_portfolio as (
    select
        l.source_system,
        d.full_date as month_end,
        sum(f.outstanding_principal_try) as gross_loan_balance_try,
        coalesce(
            sum(f.outstanding_principal_try) filter (where f.days_past_due >= 30),
            0
        ) as par30_balance_try
    from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.snapshot_date_key
    join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
    where d.is_month_end
      and f.loan_status = 'ACTIVE'
      and not f.is_written_off
    group by l.source_system, d.full_date
)

select
    true as is_synthetic,
    source_system,
    month_end,
    gross_loan_balance_try,
    par30_balance_try,
    par30_balance_try / nullif(gross_loan_balance_try, 0) as par30_ratio
from monthly_portfolio
