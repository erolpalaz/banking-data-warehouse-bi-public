select source_system, month_end
from {{ ref('kpi_005_monthly_npl') }}
group by source_system, month_end
having count(*) > 1
