select
    true as is_synthetic,
    f.source_system,
    transaction_day.full_date as transaction_date,
    reversal_day.full_date as reversal_date,
    channel.channel_code,
    f.transaction_status_code,
    count(*) filter (where f.eligible_transaction_count = 1) as eligible_transaction_count,
    coalesce(sum(f.amount_try) filter (where f.eligible_transaction_count = 1), 0) as gross_amount_try
from {{ source('warehouse', 'fact_transaction') }} as f
join {{ source('warehouse', 'dim_channel') }} as channel on channel.channel_key = f.channel_key
join {{ source('warehouse', 'dim_date') }} as transaction_day on transaction_day.date_key = f.transaction_date_key
left join {{ source('warehouse', 'fact_transaction') }} as reversal
    on f.eligible_transaction_count = 1
    and reversal.source_system = f.source_system
    and reversal.original_transaction_id = f.transaction_id
    and reversal.transaction_status_code = 'REVERSAL'
left join {{ source('warehouse', 'dim_date') }} as reversal_day on reversal_day.date_key = reversal.transaction_date_key
group by f.source_system, transaction_day.full_date, reversal_day.full_date,
         channel.channel_code, f.transaction_status_code
