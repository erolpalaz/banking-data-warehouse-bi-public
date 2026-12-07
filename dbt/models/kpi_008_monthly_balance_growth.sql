with balances as (
    select source_system, month_end, 'DEPOSIT' as balance_type, total_deposits_try as balance_try
    from {{ ref('kpi_001_monthly_deposits') }}

    union all

    select
        l.source_system,
        d.full_date as month_end,
        'LOAN' as balance_type,
        sum(case when f.loan_status = 'ACTIVE' and not f.is_written_off
                 then f.outstanding_principal_try else 0 end) as balance_try
    from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.snapshot_date_key
    join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
    where d.is_month_end
    group by l.source_system, d.full_date
), monthly_pairs as (
    select b.source_system, b.month_end, b.balance_type,
           b.balance_try as current_balance_try, null::numeric as previous_balance_try
    from balances as b

    union all

    select b.source_system, d.full_date, b.balance_type, null::numeric, b.balance_try
    from balances as b
    join {{ source('warehouse', 'dim_date') }} as d
      on d.full_date = (date_trunc('month', b.month_end) + interval '2 months')::date - 1
     and d.is_month_end
), totals as (
    select source_system, month_end, balance_type,
           sum(previous_balance_try) as previous_balance_try,
           sum(current_balance_try) as current_balance_try
    from monthly_pairs
    group by source_system, month_end, balance_type
)

select true as is_synthetic, source_system, month_end, balance_type,
       previous_balance_try, current_balance_try,
       current_balance_try - previous_balance_try as balance_change_try,
       (current_balance_try - previous_balance_try) / nullif(previous_balance_try, 0) as growth_ratio
from totals
