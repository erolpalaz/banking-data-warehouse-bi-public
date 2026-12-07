select source_system, transaction_date, reversal_date, channel_code, transaction_status_code
from {{ ref('kpi_009_daily_transaction_activity') }}
group by source_system, transaction_date, reversal_date, channel_code, transaction_status_code
having count(*) <> 1
    or bool_or(eligible_transaction_count < 0
        or gross_amount_try < 0
        or (eligible_transaction_count = 0 and gross_amount_try <> 0)
        or (transaction_status_code <> 'SUCCESS' and eligible_transaction_count <> 0)
        or reversal_date < transaction_date)
