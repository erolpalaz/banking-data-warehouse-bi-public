CREATE TABLE audit.loan_monthly_fact_load (
    snapshot_id uuid PRIMARY KEY REFERENCES audit.loan_dimension_load,
    matched_count bigint NOT NULL CHECK (matched_count >= 0),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE audit.loan_monthly_fact_input (
    load_batch_id uuid NOT NULL REFERENCES audit.loan_monthly_fact_load,
    input_snapshot_id uuid NOT NULL REFERENCES audit.staging_run,
    PRIMARY KEY (load_batch_id, input_snapshot_id)
);

CREATE TABLE dw.fact_loan_snapshot_monthly (
    snapshot_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (snapshot_date_key > 0),
    loan_key bigint NOT NULL REFERENCES dw.dim_loan CHECK (loan_key > 0),
    customer_key bigint NOT NULL REFERENCES dw.dim_customer CHECK (customer_key > 0),
    product_key bigint NOT NULL REFERENCES dw.dim_product CHECK (product_key > 0),
    branch_key bigint NOT NULL REFERENCES dw.dim_branch CHECK (branch_key > 0),
    currency_key bigint NOT NULL REFERENCES dw.dim_currency CHECK (currency_key > 0),
    loan_status text NOT NULL CHECK (loan_status IN ('ACTIVE','CLOSED','WRITTEN_OFF')),
    outstanding_principal_original numeric(18,2) NOT NULL CHECK (outstanding_principal_original >= 0),
    accrued_interest_original numeric(18,2),
    past_due_principal_original numeric(18,2) NOT NULL CHECK (past_due_principal_original >= 0),
    days_past_due integer NOT NULL CHECK (days_past_due >= 0),
    delinquency_bucket_code text GENERATED ALWAYS AS
        (CASE WHEN days_past_due=0 THEN '0' WHEN days_past_due<30 THEN '1-29'
              WHEN days_past_due<60 THEN '30-59' WHEN days_past_due<90 THEN '60-89' ELSE '90+' END) STORED,
    is_par30 boolean GENERATED ALWAYS AS (days_past_due>=30) STORED,
    is_npl boolean GENERATED ALWAYS AS (days_past_due>=90) STORED,
    is_written_off boolean GENERATED ALWAYS AS (loan_status='WRITTEN_OFF') STORED,
    loan_count smallint GENERATED ALWAYS AS (1) STORED,
    fx_rate_to_try numeric(20,10) NOT NULL CHECK (fx_rate_to_try > 0 AND fx_rate_to_try < 10000000000),
    fx_rate_date_key integer NOT NULL REFERENCES dw.dim_date
        CHECK (fx_rate_date_key > 0 AND fx_rate_date_key <= snapshot_date_key),
    fx_rate_type_code text,
    outstanding_principal_try numeric(28,2) GENERATED ALWAYS AS
        (round(outstanding_principal_original * fx_rate_to_try, 2)) STORED,
    load_batch_id uuid NOT NULL REFERENCES audit.loan_monthly_fact_load,
    source_record_no bigint NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (snapshot_date_key,loan_key),
    UNIQUE (load_batch_id,source_record_no),
    CHECK (past_due_principal_original <= outstanding_principal_original),
    CHECK (loan_status='ACTIVE' OR (outstanding_principal_original=0 AND days_past_due=0)),
    CHECK (fx_rate_type_code IS NOT DISTINCT FROM 'MID' OR
           (fx_rate_type_code IS NULL AND fx_rate_to_try=1 AND fx_rate_date_key=snapshot_date_key)),
    FOREIGN KEY (fx_rate_date_key,currency_key,fx_rate_type_code) REFERENCES dw.fact_fx_rate_daily,
    FOREIGN KEY (load_batch_id,source_record_no) REFERENCES stg.loan (snapshot_id,record_no)
);
