with coverage as (
    select f.source_system, min(d.full_date) as first_date, max(d.full_date) as last_date
    from {{ source('warehouse', 'fact_transaction') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.transaction_date_key
    group by f.source_system
), eligible_activity as (
    select f.source_system, c.customer_id, d.full_date as activity_date,
           rd.full_date as reversal_date
    from {{ source('warehouse', 'fact_transaction') }} as f
    join {{ source('warehouse', 'dim_customer') }} as c on c.customer_key = f.customer_key
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.transaction_date_key
    left join {{ source('warehouse', 'fact_transaction') }} as r
        on r.source_system = f.source_system
        and r.original_transaction_id = f.transaction_id
        and r.transaction_status_code = 'REVERSAL'
    left join {{ source('warehouse', 'dim_date') }} as rd on rd.date_key = r.transaction_date_key
    where f.eligible_transaction_count = 1
), expected as (
    select s.source_system, d.full_date as report_date, count(distinct a.customer_id) as customer_count
    from coverage as s
    join {{ source('warehouse', 'dim_date') }} as d on d.full_date between s.first_date and s.last_date
    left join eligible_activity as a
        on a.source_system = s.source_system
        and a.activity_date between d.full_date - 29 and d.full_date
        and (a.reversal_date is null or a.reversal_date > d.full_date)
    group by s.source_system, d.full_date
), mart as (
    select source_system, report_date, active_customer_count,
           count(*) over (partition by source_system, report_date) as row_count
    from {{ ref('kpi_006_daily_active_customers') }}
)
select source_system, report_date, e.customer_count as expected_customer_count,
       m.active_customer_count as mart_customer_count, m.row_count as mart_row_count
from expected as e
full outer join mart as m using (source_system, report_date)
where e.source_system is null
   or m.source_system is null
   or m.row_count <> 1
   or e.customer_count is distinct from m.active_customer_count
