select
    coalesce(l.is_synthetic, true) and coalesce(d.is_synthetic, true) as is_synthetic,
    coalesce(l.source_system, d.source_system) as source_system,
    coalesce(l.month_end, d.month_end) as month_end,
    l.gross_loan_balance_try,
    d.total_deposits_try,
    l.gross_loan_balance_try / nullif(d.total_deposits_try, 0) as loan_to_deposit_ratio
from {{ ref('kpi_002_monthly_gross_loan_balance') }} as l
full outer join {{ ref('kpi_001_monthly_deposits') }} as d
    on l.source_system = d.source_system and l.month_end = d.month_end
