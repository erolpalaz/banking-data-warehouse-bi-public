select
    true as is_synthetic,
    a.source_system,
    d.full_date as month_end,
    count(distinct a.account_id) as eligible_account_count,
    sum(f.ledger_balance_try) as total_deposits_try
from {{ source('warehouse', 'fact_account_balance_daily') }} as f
join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.balance_date_key
join {{ source('warehouse', 'dim_account') }} as a on a.account_key = f.account_key
join {{ source('warehouse', 'dim_product') }} as p on p.product_key = f.product_key
where d.is_month_end
  and a.account_status = 'ACTIVE'
  and not a.is_technical_account
  and a.open_date <= d.full_date
  and (a.close_date is null or d.full_date < a.close_date)
  and p.product_domain = 'DEPOSIT'
group by a.source_system, d.full_date
