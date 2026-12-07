select source_system, month_end
from {{ ref('kpi_003_monthly_loan_to_deposit_ratio') }}
group by source_system, month_end
having count(*) > 1
