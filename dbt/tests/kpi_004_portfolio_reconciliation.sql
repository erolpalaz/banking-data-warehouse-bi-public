select source_system, month_end
from {{ ref('kpi_004_monthly_par30') }} as p
full outer join {{ ref('kpi_002_monthly_gross_loan_balance') }} as g using (source_system, month_end)
where p.gross_loan_balance_try is distinct from g.gross_loan_balance_try
   or p.par30_balance_try not between 0 and p.gross_loan_balance_try
   or p.par30_ratio is distinct from p.par30_balance_try / nullif(g.gross_loan_balance_try, 0)
