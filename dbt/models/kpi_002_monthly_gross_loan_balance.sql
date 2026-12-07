select
    true as is_synthetic,
    l.source_system,
    d.full_date as month_end,
    count(*) as eligible_loan_count,
    sum(f.outstanding_principal_try) as gross_loan_balance_try
from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
join {{ source('warehouse', 'dim_date') }} as d on d.date_key = f.snapshot_date_key
join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
where d.is_month_end
  and f.loan_status = 'ACTIVE'
  and not f.is_written_off
group by l.source_system, d.full_date
