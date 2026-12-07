select source_system, month_end
from {{ ref('kpi_001_monthly_deposits') }}
group by source_system, month_end
having count(*) > 1
