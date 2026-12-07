with balances as (
    select a.source_system, d.full_date as month_end, 'DEPOSIT' as balance_type,
           sum(f.ledger_balance_try) as balance_try
    from {{ source('warehouse', 'fact_account_balance_daily') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.balance_date_key
    join {{ source('warehouse', 'dim_account') }} as a on a.account_key = f.account_key
    join {{ source('warehouse', 'dim_product') }} as p on p.product_key = f.product_key
    where d.is_month_end and p.product_domain = 'DEPOSIT'
      and a.account_status = 'ACTIVE' and not a.is_technical_account
      and d.full_date <@ daterange(a.open_date, a.close_date, '[)')
    group by a.source_system, d.full_date
    union all
    select l.source_system, d.full_date, 'LOAN',
           coalesce(sum(f.outstanding_principal_try) filter (
               where f.loan_status = 'ACTIVE' and not f.is_written_off
           ), 0)
    from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
    join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.snapshot_date_key
    join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
    where d.is_month_end
    group by l.source_system, d.full_date
), pairs as (
    select b.source_system, d.full_date as month_end, b.balance_type,
           max(b.balance_try) filter (where b.month_end < d.full_date) as previous_balance_try,
           max(b.balance_try) filter (where b.month_end = d.full_date) as current_balance_try
    from balances as b
    join {{ source('warehouse', 'dim_date') }} as d
      on d.is_month_end and b.month_end in (d.full_date, date_trunc('month', d.full_date)::date - 1)
    group by b.source_system, d.full_date, b.balance_type
), expected as (
    select *, current_balance_try - previous_balance_try as balance_change_try,
           (current_balance_try - previous_balance_try) / nullif(previous_balance_try, 0) as growth_ratio
    from pairs
), mart as (
    select *, count(*) over (partition by source_system, month_end, balance_type) as row_count
    from {{ ref('kpi_008_monthly_balance_growth') }}
)
{% set measures = ['previous_balance_try', 'current_balance_try', 'balance_change_try', 'growth_ratio'] %}
select source_system, month_end, balance_type,
       {% for measure in measures %}
       e.{{ measure }} as expected_{{ measure }}, m.{{ measure }} as mart_{{ measure }},
       {% endfor %}
       m.row_count as mart_row_count
from expected as e
full outer join mart as m using (source_system, month_end, balance_type)
where e.source_system is null or m.source_system is null or m.row_count <> 1
{% for measure in measures %}
   or (e.{{ measure }} is null) <> (m.{{ measure }} is null)
   or abs(e.{{ measure }} - m.{{ measure }}) >
       {% if measure == 'growth_ratio' %}0.00000001
       {% else %}greatest(0.01, abs(e.{{ measure }}) * 0.00000001)
       {% endif %}
{% endfor %}
