select * from {{ source('audit', 'account_balance_discrepancy') }}
