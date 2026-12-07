select source_system, month_end
from {{ ref('kpi_004_monthly_par30') }}
group by source_system, month_end
having count(*) > 1
