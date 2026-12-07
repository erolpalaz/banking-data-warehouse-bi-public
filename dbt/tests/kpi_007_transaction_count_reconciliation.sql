select source_system, transaction_date, reversal_date
from {{ ref('kpi_007_digital_transaction_counts') }}
group by source_system, transaction_date, reversal_date
having count(*) <> 1
    or bool_or(eligible_transaction_count <= 0
        or digital_transaction_count < 0
        or non_digital_transaction_count < 0
        or digital_transaction_count + non_digital_transaction_count <> eligible_transaction_count
        or reversal_date < transaction_date)
