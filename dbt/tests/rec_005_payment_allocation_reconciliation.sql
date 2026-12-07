select * from {{ source('audit', 'payment_allocation_discrepancy') }}
