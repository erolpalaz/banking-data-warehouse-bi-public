select source_system, month_end, balance_type
from {{ ref('kpi_008_monthly_balance_growth') }}
group by source_system, month_end, balance_type
having count(*) > 1
