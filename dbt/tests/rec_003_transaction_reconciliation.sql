select * from {{ source('audit', 'transaction_discrepancy') }}
