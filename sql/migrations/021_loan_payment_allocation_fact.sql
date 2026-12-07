CREATE TABLE audit.loan_payment_allocation_fact_load (
    allocation_snapshot_id uuid PRIMARY KEY REFERENCES audit.staging_run,
    payment_snapshot_id uuid NOT NULL REFERENCES audit.staging_run,
    source_system text NOT NULL,
    extract_date date NOT NULL,
    matched_count bigint NOT NULL CHECK (matched_count >= 0),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (source_system,extract_date),
    UNIQUE (allocation_snapshot_id,payment_snapshot_id,source_system)
);

CREATE TABLE dw.fact_loan_payment_allocation (
    source_system text NOT NULL,
    payment_id text NOT NULL,
    allocation_seq integer NOT NULL CHECK (allocation_seq > 0),
    installment_no integer NOT NULL CHECK (installment_no > 0),
    payment_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (payment_date_key > 0),
    loan_key bigint NOT NULL REFERENCES dw.dim_loan CHECK (loan_key > 0),
    customer_key bigint NOT NULL REFERENCES dw.dim_customer CHECK (customer_key > 0),
    account_key bigint REFERENCES dw.dim_account CHECK (account_key > 0),
    product_key bigint NOT NULL REFERENCES dw.dim_product CHECK (product_key > 0),
    branch_key bigint NOT NULL REFERENCES dw.dim_branch CHECK (branch_key > 0),
    channel_key bigint NOT NULL REFERENCES dw.dim_channel CHECK (channel_key > 0),
    currency_key bigint NOT NULL REFERENCES dw.dim_currency CHECK (currency_key > 0),
    source_transaction_id text,
    principal_paid_original numeric(18,2) NOT NULL CHECK (principal_paid_original >= 0),
    interest_paid_original numeric(18,2) NOT NULL CHECK (interest_paid_original >= 0),
    fee_paid_original numeric(18,2) NOT NULL CHECK (fee_paid_original >= 0),
    total_allocation_original numeric(18,2) GENERATED ALWAYS AS
        (principal_paid_original + interest_paid_original + fee_paid_original) STORED,
    fx_rate_to_try numeric(20,10) NOT NULL CHECK (fx_rate_to_try > 0 AND fx_rate_to_try < 10000000000),
    fx_rate_date_key integer NOT NULL REFERENCES dw.dim_date
        CHECK (fx_rate_date_key > 0 AND fx_rate_date_key <= payment_date_key),
    fx_rate_type_code text,
    total_allocation_try numeric(28,2) GENERATED ALWAYS AS
        (round((principal_paid_original + interest_paid_original + fee_paid_original) * fx_rate_to_try, 2)) STORED,
    load_batch_id uuid NOT NULL,
    allocation_record_no bigint NOT NULL,
    payment_snapshot_id uuid NOT NULL,
    payment_record_no bigint NOT NULL,
    installment_snapshot_id uuid NOT NULL,
    installment_record_no bigint NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (source_system,payment_id,allocation_seq),
    UNIQUE (load_batch_id,allocation_record_no),
    CHECK (total_allocation_original > 0),
    CHECK ((source_transaction_id IS NULL) = (account_key IS NULL)),
    CHECK (fx_rate_type_code IS NOT DISTINCT FROM 'MID' OR
           (fx_rate_type_code IS NULL AND fx_rate_to_try=1 AND fx_rate_date_key=payment_date_key)),
    FOREIGN KEY (source_system,source_transaction_id) REFERENCES dw.fact_transaction,
    FOREIGN KEY (fx_rate_date_key,currency_key,fx_rate_type_code) REFERENCES dw.fact_fx_rate_daily,
    FOREIGN KEY (load_batch_id,payment_snapshot_id,source_system)
        REFERENCES audit.loan_payment_allocation_fact_load (allocation_snapshot_id,payment_snapshot_id,source_system),
    FOREIGN KEY (load_batch_id,allocation_record_no) REFERENCES stg.loan_payment_allocation (snapshot_id,record_no),
    FOREIGN KEY (payment_snapshot_id,payment_record_no) REFERENCES stg.loan_payment (snapshot_id,record_no),
    FOREIGN KEY (installment_snapshot_id,installment_record_no) REFERENCES stg.loan_installment (snapshot_id,record_no)
);
