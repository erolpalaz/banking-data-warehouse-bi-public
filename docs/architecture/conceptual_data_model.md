# Conceptual Data Model — Day 2 Approved

## Operational business entities

```mermaid
erDiagram
    CUSTOMER ||--o{ ACCOUNT : owns
    CUSTOMER ||--o{ LOAN : borrows
    ACCOUNT ||--o{ TRANSACTION : records
    ACCOUNT ||--o{ ACCOUNT_BALANCE : has
    LOAN ||--|{ INSTALLMENT : schedules
    LOAN ||--o{ LOAN_PAYMENT : receives
    LOAN_PAYMENT ||--|{ PAYMENT_ALLOCATION : allocates
    INSTALLMENT ||--o{ PAYMENT_ALLOCATION : receives
    PRODUCT ||--o{ ACCOUNT : classifies
    PRODUCT ||--o{ LOAN : classifies
    BRANCH ||--o{ ACCOUNT : services
    CHANNEL ||--o{ TRANSACTION : originates

    CUSTOMER {
        string customer_id PK
        date acquisition_date
        string customer_status
        string current_segment
    }
    ACCOUNT {
        string account_id PK
        string customer_id FK
        string product_code FK
        string branch_code FK
        string currency_code
        date open_date
        date close_date
    }
    LOAN {
        string loan_id PK
        string customer_id FK
        string product_code FK
        date disbursement_date
        decimal original_principal
        int original_term_months
    }
    TRANSACTION {
        string transaction_id PK
        string account_id FK
        datetime transaction_timestamp
        string channel_code FK
        string transaction_status
        decimal amount
    }
    ACCOUNT_BALANCE {
        string account_id FK
        date balance_date
        string currency_code
        decimal ledger_balance
    }
    INSTALLMENT {
        string loan_id FK
        int installment_no
        date due_date
        decimal scheduled_principal
        decimal scheduled_interest
    }
    LOAN_PAYMENT {
        string payment_id PK
        string loan_id FK
        date payment_date
        decimal total_payment_amount
        string source_transaction_id FK
    }
    PAYMENT_ALLOCATION {
        string payment_id FK
        int allocation_seq
        string loan_id FK
        int installment_no FK
        decimal paid_principal
        decimal paid_interest
        decimal paid_fee
    }
    PRODUCT {
        string product_code PK
        string product_group
    }
    BRANCH {
        string branch_code PK
        string region_code
    }
    CHANNEL {
        string channel_code PK
        boolean is_digital
    }
```

## Day 3 analytical-model outcome

The operational conceptual model above remains approved. Week 1 / Day 3 converted it into the approved dimensional model documented in `dimensional_model_tr.md`, `key_and_scd_strategy_tr.md` and `star_schemas.md`.

### Proposed dimensions

| Dimension | Business purpose | Historical requirement |
|---|---|---|
| `dim_date` | Calendar, month-end and reporting periods | Static |
| `dim_customer` | Customer status, geography and segment | Type 2 approved |
| `dim_account` | Account lifecycle and currency | Type 2 approved |
| `dim_loan` | Loan contract and restructuring attributes | Type 2 approved |
| `dim_product` | Product group and hierarchy | Type 2 approved |
| `dim_branch` | Branch and region hierarchy | Type 2 approved |
| `dim_channel` | Physical/digital channel classification | Type 2 approved |
| `dim_currency` | Currency definitions | Type 0 approved |
| `dim_transaction_type` | Transaction eligibility and business classification | Type 2 approved |
| `dim_dq_rule` | Data-quality rule metadata and severity | Versioned rule records |
| `dim_indicator` | External indicator metadata and units | Definition changes require history |

### Proposed facts

| Fact | Proposed grain | Main measures |
|---|---|---|
| `fact_account_balance_daily` | One account, balance date and currency | Ledger balance, available balance, TRY equivalents |
| `fact_transaction` | One financial transaction event | Original amount, TRY amount, transaction count flag |
| `fact_loan_snapshot_monthly` | One loan at month-end | Outstanding principal, days past due, PAR/NPL flags |
| `fact_loan_payment_allocation` | One payment allocation event | Principal, interest and fee paid |
| `fact_data_quality_result` | One rule, dataset and run | Tested rows, failed rows, status, severity weight |
| `fact_fx_rate_daily` | One date, currency and rate type | TRY conversion rate |
| `fact_external_indicator_observation` | One indicator and observation period | Published external value |

### Proposed marts

- `mart_executive_kpi`
- `mart_portfolio_quality`
- `mart_customer_activity`
- `mart_branch_performance`
- `mart_channel_adoption`
- `mart_data_quality`

## Relationship and leakage controls

- Application-time credit attributes are not part of this project's scoring scope.
- Future repayment outcomes must never overwrite historical source-state records.
- Loan delinquency is calculated for a reporting date and stored as a time-dependent snapshot measure.
- Customer segment and branch relationships are joined according to the reporting date, not merely the current value.
- Reversal transactions retain a reference to the original transaction instead of deleting history.

## Day 2 validation checklist

- [x] Every operational entity has a unique business key.
- [x] Every one-to-many relationship has a clear parent.
- [x] Account and loan ownership rules are explicit.
- [x] Transaction and payment events are not confused with balance snapshots.
- [x] Payment events and payment allocations are modelled separately.
- [x] Historical segment, branch and product changes are supported.
- [x] All initial KPIs can be derived from the proposed sources.

## KPI-to-source coverage

| KPI | Required approved sources |
|---|---|
| Total deposits | Account, daily account balance, FX rate |
| Gross loan balance | Loan, instalment, payment allocation, status event, FX rate |
| Loan-to-deposit ratio | Total-deposit and gross-loan source sets |
| PAR30 | Loan, instalment, payment allocation and reporting date |
| NPL ratio | Loan, instalment, payment allocation, status event and reporting date |
| Active customers | Customer, account and transaction |
| Digital transaction share | Transaction and channel reference |
| Monthly balance growth | Daily account balance and monthly loan state |
| Transaction count and amount | Transaction, channel and FX rate |
| Data quality score | Quality-rule definitions and rule-run results generated across all source datasets |
