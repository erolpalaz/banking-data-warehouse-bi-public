CREATE TABLE audit.transaction_fact_load (
    snapshot_id uuid PRIMARY KEY REFERENCES audit.staging_run,
    matched_count bigint NOT NULL CHECK (matched_count >= 0),
    inserted_count bigint NOT NULL CHECK (inserted_count BETWEEN 0 AND matched_count),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE dw.fact_transaction (
    source_system text NOT NULL,
    transaction_id text NOT NULL,
    original_transaction_id text,
    transaction_timestamp timestamptz NOT NULL,
    transaction_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (transaction_date_key > 0),
    account_key bigint NOT NULL REFERENCES dw.dim_account CHECK (account_key > 0),
    customer_key bigint NOT NULL REFERENCES dw.dim_customer CHECK (customer_key >= 0),
    product_key bigint NOT NULL REFERENCES dw.dim_product CHECK (product_key > 0),
    branch_key bigint NOT NULL REFERENCES dw.dim_branch CHECK (branch_key > 0),
    channel_key bigint NOT NULL REFERENCES dw.dim_channel CHECK (channel_key > 0),
    currency_key bigint NOT NULL REFERENCES dw.dim_currency CHECK (currency_key > 0),
    transaction_type_key bigint NOT NULL REFERENCES dw.dim_transaction_type CHECK (transaction_type_key > 0),
    transaction_status_code text NOT NULL CHECK (transaction_status_code IN ('SUCCESS','FAILED','CANCELLED','REVERSAL')),
    debit_credit_code text NOT NULL CHECK (debit_credit_code IN ('DEBIT','CREDIT')),
    is_customer_initiated boolean NOT NULL,
    amount_original numeric(18,2) NOT NULL CHECK (amount_original > 0 AND amount_original < 10000000000000000),
    signed_amount_original numeric(18,2) GENERATED ALWAYS AS
        (CASE WHEN debit_credit_code='DEBIT' THEN -amount_original ELSE amount_original END) STORED,
    fx_rate_to_try numeric(20,10) NOT NULL CHECK (fx_rate_to_try > 0 AND fx_rate_to_try < 10000000000),
    fx_rate_date_key integer NOT NULL REFERENCES dw.dim_date
        CHECK (fx_rate_date_key > 0 AND fx_rate_date_key <= transaction_date_key),
    fx_rate_type_code text,
    amount_try numeric(28,2) GENERATED ALWAYS AS (round(amount_original * fx_rate_to_try, 2)) STORED,
    signed_amount_try numeric(28,2) GENERATED ALWAYS AS
        (round(CASE WHEN debit_credit_code='DEBIT' THEN -amount_original ELSE amount_original END
               * fx_rate_to_try, 2)) STORED,
    eligible_transaction_count smallint NOT NULL CHECK (eligible_transaction_count IN (0,1)),
    load_batch_id uuid NOT NULL REFERENCES audit.transaction_fact_load,
    source_record_no bigint NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (source_system, transaction_id),
    UNIQUE (load_batch_id, source_record_no),
    UNIQUE (source_system, original_transaction_id),
    CHECK ((transaction_status_code='REVERSAL') = (original_transaction_id IS NOT NULL)),
    CHECK (eligible_transaction_count=0 OR
           (transaction_status_code='SUCCESS' AND is_customer_initiated AND customer_key>0)),
    CHECK (fx_rate_type_code IS NOT DISTINCT FROM 'MID' OR
           (fx_rate_type_code IS NULL AND fx_rate_to_try=1 AND fx_rate_date_key=transaction_date_key)),
    FOREIGN KEY (source_system, original_transaction_id) REFERENCES dw.fact_transaction,
    FOREIGN KEY (fx_rate_date_key, currency_key, fx_rate_type_code) REFERENCES dw.fact_fx_rate_daily,
    FOREIGN KEY (load_batch_id, source_record_no) REFERENCES stg.transaction (snapshot_id, record_no)
);
