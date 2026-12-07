select l.source_system, l.loan_id, f.snapshot_date_key
from {{ source('warehouse', 'fact_loan_snapshot_monthly') }} as f
join {{ source('warehouse', 'dim_loan') }} as l on l.loan_key = f.loan_key
group by l.source_system, l.loan_id, f.snapshot_date_key
having count(*) > 1
