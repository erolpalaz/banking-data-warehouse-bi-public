CREATE TABLE audit.account_balance_fact_load (
    snapshot_id uuid PRIMARY KEY REFERENCES audit.staging_run,
    matched_count bigint NOT NULL CHECK (matched_count >= 0),
    inserted_count bigint NOT NULL CHECK (inserted_count BETWEEN 0 AND matched_count),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX fact_fx_rate_daily_mid_lookup
    ON dw.fact_fx_rate_daily (currency_key, rate_date_key DESC)
    WHERE rate_type_code = 'MID';

CREATE TABLE dw.fact_account_balance_daily (
    balance_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (balance_date_key > 0),
    account_key bigint NOT NULL REFERENCES dw.dim_account CHECK (account_key > 0),
    customer_key bigint NOT NULL REFERENCES dw.dim_customer CHECK (customer_key > 0),
    product_key bigint NOT NULL REFERENCES dw.dim_product CHECK (product_key > 0),
    branch_key bigint NOT NULL REFERENCES dw.dim_branch CHECK (branch_key > 0),
    currency_key bigint NOT NULL REFERENCES dw.dim_currency CHECK (currency_key > 0),
    ledger_balance_original numeric(18,2) NOT NULL,
    available_balance_original numeric(18,2) NOT NULL,
    fx_rate_to_try numeric(20,10) NOT NULL CHECK (fx_rate_to_try > 0 AND fx_rate_to_try < 10000000000),
    fx_rate_date_key integer NOT NULL REFERENCES dw.dim_date
        CHECK (fx_rate_date_key > 0 AND fx_rate_date_key <= balance_date_key),
    fx_rate_type_code text,
    ledger_balance_try numeric(28,2) GENERATED ALWAYS AS
        (round(ledger_balance_original * fx_rate_to_try, 2)) STORED,
    available_balance_try numeric(28,2) GENERATED ALWAYS AS
        (round(available_balance_original * fx_rate_to_try, 2)) STORED,
    record_count smallint GENERATED ALWAYS AS (1) STORED,
    load_batch_id uuid NOT NULL REFERENCES audit.account_balance_fact_load,
    source_record_no bigint NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (account_key, balance_date_key, currency_key),
    UNIQUE (load_batch_id, source_record_no),
    CHECK (fx_rate_type_code IS NOT DISTINCT FROM 'MID' OR
           (fx_rate_type_code IS NULL AND fx_rate_to_try = 1 AND fx_rate_date_key = balance_date_key)),
    FOREIGN KEY (fx_rate_date_key, currency_key, fx_rate_type_code)
        REFERENCES dw.fact_fx_rate_daily (rate_date_key, currency_key, rate_type_code),
    FOREIGN KEY (load_batch_id, source_record_no)
        REFERENCES stg.daily_account_balance (snapshot_id, record_no)
);
