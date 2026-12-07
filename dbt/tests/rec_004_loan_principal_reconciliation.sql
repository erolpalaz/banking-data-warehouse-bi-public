select * from {{ source('audit', 'loan_principal_discrepancy') }}
