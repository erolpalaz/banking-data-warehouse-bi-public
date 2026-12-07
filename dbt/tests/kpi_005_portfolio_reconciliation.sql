select source_system, month_end
from {{ ref('kpi_005_monthly_npl') }} as n
full outer join {{ ref('kpi_004_monthly_par30') }} as p using (source_system, month_end)
where n.gross_loan_balance_try is null
   or n.gross_loan_balance_try is distinct from p.gross_loan_balance_try
   or n.npl_balance_try is null
   or p.par30_balance_try is null
   or n.npl_balance_try not between 0 and p.par30_balance_try
   or n.npl_ratio is distinct from n.npl_balance_try / nullif(p.gross_loan_balance_try, 0)
