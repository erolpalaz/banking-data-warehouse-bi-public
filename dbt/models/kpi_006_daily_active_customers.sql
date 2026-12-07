with transactions as (
    select
        f.source_system,
        f.transaction_id,
        f.original_transaction_id,
        f.transaction_status_code,
        f.eligible_transaction_count,
        f.customer_key,
        d.full_date as transaction_date
    from {{ source('warehouse', 'fact_transaction') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.transaction_date_key
),

source_coverage as (
    select source_system, min(transaction_date) as first_date, max(transaction_date) as last_date
    from transactions
    group by source_system
),

customer_activity as (
    select
        f.source_system,
        c.customer_id,
        f.transaction_date as first_active_date,
        least(f.transaction_date + 29, reversal.transaction_date - 1) as last_active_date
    from transactions as f
    join {{ source('warehouse', 'dim_customer') }} as c on c.customer_key = f.customer_key
    left join transactions as reversal
        on reversal.source_system = f.source_system
        and reversal.original_transaction_id = f.transaction_id
        and reversal.transaction_status_code = 'REVERSAL'
    where f.eligible_transaction_count = 1
)

select
    true as is_synthetic,
    s.source_system,
    d.full_date as report_date,
    count(distinct a.customer_id) as active_customer_count
from source_coverage as s
join {{ source('warehouse', 'dim_date') }} as d on d.full_date between s.first_date and s.last_date
left join customer_activity as a
    on a.source_system = s.source_system
    and d.full_date between a.first_active_date and a.last_active_date
group by s.source_system, d.full_date
