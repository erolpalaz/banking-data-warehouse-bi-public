with expected as (
    select f.source_system, d.full_date as transaction_date, rd.full_date as reversal_date,
           sum(case when ch.is_digital then 1 else 0 end) as digital_transaction_count,
           sum(case when not ch.is_digital then 1 else 0 end) as non_digital_transaction_count,
           sum(f.eligible_transaction_count) as eligible_transaction_count
    from {{ source('warehouse', 'fact_transaction') }} as f
    join {{ source('warehouse', 'dim_channel') }} as ch on ch.channel_key = f.channel_key
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.transaction_date_key
    left join {{ source('warehouse', 'fact_transaction') }} as r
        on r.source_system = f.source_system and r.original_transaction_id = f.transaction_id
        and r.transaction_status_code = 'REVERSAL'
    left join {{ source('warehouse', 'dim_date') }} as rd on rd.date_key = r.transaction_date_key
    where f.eligible_transaction_count = 1
    group by f.source_system, d.full_date, rd.full_date
), counts as (
    select source_system, transaction_date, reversal_date, digital_transaction_count,
           non_digital_transaction_count, eligible_transaction_count, false as is_mart
    from expected
    union all
    select source_system, transaction_date, reversal_date, digital_transaction_count,
           non_digital_transaction_count, eligible_transaction_count, true as is_mart
    from {{ ref('kpi_007_digital_transaction_counts') }}
), compared as (
    select source_system, transaction_date, reversal_date,
           max(digital_transaction_count) filter (where not is_mart) as expected_digital_count,
           max(digital_transaction_count) filter (where is_mart) as mart_digital_count,
           max(non_digital_transaction_count) filter (where not is_mart) as expected_non_digital_count,
           max(non_digital_transaction_count) filter (where is_mart) as mart_non_digital_count,
           max(eligible_transaction_count) filter (where not is_mart) as expected_eligible_count,
           max(eligible_transaction_count) filter (where is_mart) as mart_eligible_count,
           count(*) filter (where is_mart) as mart_row_count
    from counts
    group by source_system, transaction_date, reversal_date
)
select *
from compared
where mart_row_count <> 1
   or expected_eligible_count is null
   or expected_digital_count is distinct from mart_digital_count
   or expected_non_digital_count is distinct from mart_non_digital_count
   or expected_eligible_count is distinct from mart_eligible_count
