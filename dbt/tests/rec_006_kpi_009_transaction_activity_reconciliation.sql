with expected as (
    select f.source_system, d.full_date as transaction_date, rd.full_date as reversal_date,
           ch.channel_code, f.transaction_status_code,
           sum(f.eligible_transaction_count) as expected_count,
           sum(case when f.eligible_transaction_count = 1 then f.amount_try else 0 end) as expected_amount_try
    from {{ source('warehouse', 'fact_transaction') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.transaction_date_key
    join {{ source('warehouse', 'dim_channel') }} as ch on ch.channel_key = f.channel_key
    left join {{ source('warehouse', 'fact_transaction') }} as r
      on f.eligible_transaction_count = 1 and r.source_system = f.source_system
     and r.original_transaction_id = f.transaction_id and r.transaction_status_code = 'REVERSAL'
    left join {{ source('warehouse', 'dim_date') }} as rd on rd.date_key = r.transaction_date_key
    group by f.source_system, d.full_date, rd.full_date, ch.channel_code, f.transaction_status_code
), mart as (
    select source_system, transaction_date, reversal_date, channel_code, transaction_status_code,
           count(*) as mart_rows, max(eligible_transaction_count) as mart_count,
           max(gross_amount_try) as mart_amount_try
    from {{ ref('kpi_009_daily_transaction_activity') }}
    group by source_system, transaction_date, reversal_date, channel_code, transaction_status_code
)
select coalesce(e.source_system, m.source_system) as source_system,
       coalesce(e.transaction_date, m.transaction_date) as transaction_date,
       coalesce(e.reversal_date, m.reversal_date) as reversal_date,
       coalesce(e.channel_code, m.channel_code) as channel_code,
       coalesce(e.transaction_status_code, m.transaction_status_code) as transaction_status_code,
       e.expected_count, m.mart_count, e.expected_amount_try, m.mart_amount_try, m.mart_rows
from expected as e
full outer join mart as m
  on e.source_system = m.source_system and e.transaction_date = m.transaction_date
 and e.channel_code = m.channel_code and e.transaction_status_code = m.transaction_status_code
 and e.reversal_date is not distinct from m.reversal_date
where e.source_system is null or m.source_system is null or m.mart_rows <> 1
   or e.expected_count is distinct from m.mart_count
   or m.mart_amount_try is null
   or abs(e.expected_amount_try - m.mart_amount_try) > greatest(0.01, abs(e.expected_amount_try) * 0.00000001)
