CREATE TABLE audit.fx_rate_fact_load (
    snapshot_id uuid PRIMARY KEY REFERENCES audit.staging_run,
    matched_count bigint NOT NULL CHECK (matched_count >= 0),
    inserted_count bigint NOT NULL CHECK (inserted_count BETWEEN 0 AND matched_count),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE dw.fact_fx_rate_daily (
    rate_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (rate_date_key > 0),
    currency_key bigint NOT NULL REFERENCES dw.dim_currency CHECK (currency_key > 0),
    rate_type_code text NOT NULL CHECK (rate_type_code ~ '[^[:space:]]'),
    rate_to_try numeric(20,10) NOT NULL CHECK (rate_to_try > 0 AND rate_to_try < 10000000000),
    publication_timestamp timestamptz NOT NULL,
    is_fallback_eligible boolean NOT NULL,
    load_batch_id uuid NOT NULL REFERENCES audit.fx_rate_fact_load DEFERRABLE INITIALLY DEFERRED,
    source_record_no bigint NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (rate_date_key, currency_key, rate_type_code),
    UNIQUE (load_batch_id, source_record_no),
    FOREIGN KEY (load_batch_id, source_record_no) REFERENCES stg.fx_rate (snapshot_id, record_no)
);
