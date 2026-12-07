with deposits_by_account as (
    select
        a.source_system,
        d.full_date as month_end,
        a.account_id,
        sum(f.ledger_balance_try) as account_balance_try
    from {{ source('warehouse', 'fact_account_balance_daily') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.balance_date_key
    join {{ source('warehouse', 'dim_account') }} as a on a.account_key = f.account_key
    where d.is_month_end
      and a.account_status = 'ACTIVE'
      and not a.is_technical_account
      and d.full_date <@ daterange(a.open_date, a.close_date, '[)')
      and exists (
          select 1 from {{ source('warehouse', 'dim_product') }} as p
          where p.product_key = f.product_key and p.product_domain = 'DEPOSIT'
      )
    group by a.source_system, d.full_date, a.account_id
), expected as (
    select source_system, month_end, count(*) as account_count,
           sum(account_balance_try) as deposits_try
    from deposits_by_account
    group by source_system, month_end
)
select source_system, month_end,
       e.account_count as expected_account_count, m.eligible_account_count as mart_account_count,
       e.deposits_try as expected_deposits_try, m.total_deposits_try as mart_deposits_try
from expected as e
full outer join {{ ref('kpi_001_monthly_deposits') }} as m using (source_system, month_end)
where e.source_system is null
   or m.source_system is null
   or e.account_count is distinct from m.eligible_account_count
   or m.total_deposits_try is null
   or abs(e.deposits_try - m.total_deposits_try) > greatest(0.01, abs(e.deposits_try) * 0.00000001)
