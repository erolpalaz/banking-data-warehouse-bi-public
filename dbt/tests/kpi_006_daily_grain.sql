select source_system, report_date
from {{ ref('kpi_006_daily_active_customers') }}
group by source_system, report_date
having count(*) > 1
