-- Keep revisions separate. The raw record key supplies the source, date, run and hash.
CREATE TABLE audit.staging_run (
    snapshot_id uuid PRIMARY KEY REFERENCES raw.snapshot,
    raw_count bigint NOT NULL CHECK (raw_count >= 0),
    accepted_count bigint NOT NULL CHECK (accepted_count >= 0),
    quarantined_count bigint NOT NULL CHECK (quarantined_count >= 0),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (raw_count = accepted_count + quarantined_count)
);

CREATE TABLE audit.quarantine_record (
    quarantine_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    failed_rule_codes text[] NOT NULL CHECK (cardinality(failed_rule_codes) > 0),
    highest_severity text NOT NULL CHECK (highest_severity IN ('Critical','High','Medium')),
    status text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','TRIAGED','FIXED_SOURCE','WAIVED','REPROCESSED','CLOSED')),
    owner_name text,
    resolution_note text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    resolved_at timestamptz,
    UNIQUE (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record
);

CREATE VIEW audit.quarantine_inventory AS
SELECT q.*, s.source_system, s.dataset_code, s.source_extract_date, s.revision,
       s.pipeline_run_id, r.source_record_hash AS payload_hash
FROM audit.quarantine_record q
JOIN raw.source_record r USING (snapshot_id, record_no)
JOIN raw.snapshot s USING (snapshot_id);

CREATE TABLE stg.customer (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    customer_id text NOT NULL,
    customer_type text NOT NULL,
    acquisition_date date NOT NULL,
    customer_status text NOT NULL,
    city_code text NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, customer_id)
);

CREATE TABLE stg.customer_segment_history (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    customer_id text NOT NULL,
    segment_code text NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, customer_id, valid_from)
);

CREATE TABLE stg.account (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    account_id text NOT NULL,
    customer_id text NOT NULL,
    product_code text NOT NULL,
    currency_code text NOT NULL,
    opened_at date NOT NULL,
    closed_at date,
    account_status text NOT NULL,
    is_technical boolean NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, account_id)
);

CREATE TABLE stg.daily_account_balance (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    account_id text NOT NULL,
    balance_date date NOT NULL,
    currency_code text NOT NULL,
    ledger_balance numeric(18,2) NOT NULL,
    available_balance numeric(18,2) NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, account_id, balance_date, currency_code)
);

CREATE TABLE stg.account_branch_history (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    account_id text NOT NULL,
    branch_code text NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, account_id, valid_from)
);

CREATE TABLE stg.loan (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    loan_id text NOT NULL,
    customer_id text NOT NULL,
    product_code text NOT NULL,
    branch_code text NOT NULL,
    currency_code text NOT NULL,
    disbursement_date date NOT NULL,
    disbursed_principal numeric(18,2) NOT NULL,
    maturity_date date NOT NULL,
    loan_status text NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, loan_id)
);

CREATE TABLE stg.loan_installment (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    loan_id text NOT NULL,
    installment_no integer NOT NULL,
    due_date date NOT NULL,
    scheduled_principal numeric(18,2) NOT NULL,
    scheduled_interest numeric(18,2) NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, loan_id, installment_no)
);

CREATE TABLE stg.loan_payment (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    payment_id text NOT NULL,
    loan_id text NOT NULL,
    payment_date date NOT NULL,
    payment_total numeric(18,2) NOT NULL,
    currency_code text NOT NULL,
    channel_code text NOT NULL,
    source_transaction_id text,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, payment_id)
);

CREATE TABLE stg.loan_payment_allocation (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    payment_id text NOT NULL,
    allocation_seq integer NOT NULL,
    installment_no integer NOT NULL,
    principal_paid numeric(18,2) NOT NULL,
    interest_paid numeric(18,2) NOT NULL,
    fee_paid numeric(18,2) NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, payment_id, allocation_seq)
);

CREATE TABLE stg.loan_status_event (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    loan_id text NOT NULL,
    event_timestamp timestamptz NOT NULL,
    event_type text NOT NULL,
    principal_writeoff numeric(18,2) NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, loan_id, event_timestamp, event_type)
);

CREATE TABLE stg.transaction (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    transaction_id text NOT NULL,
    account_id text NOT NULL,
    customer_id text,
    transaction_timestamp timestamptz NOT NULL,
    transaction_type_code text NOT NULL,
    channel_code text NOT NULL,
    transaction_status text NOT NULL,
    currency_code text NOT NULL,
    amount numeric(18,2) NOT NULL,
    direction text NOT NULL,
    is_customer_initiated boolean NOT NULL,
    original_transaction_id text,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, transaction_id)
);

CREATE TABLE stg.product (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    product_code text NOT NULL,
    product_family text NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, product_code, valid_from)
);

CREATE TABLE stg.branch (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    branch_code text NOT NULL,
    region_code text NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, branch_code, valid_from)
);

CREATE TABLE stg.channel (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    channel_code text NOT NULL,
    channel_class text NOT NULL,
    is_digital boolean NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, channel_code, valid_from)
);

CREATE TABLE stg.transaction_type (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    transaction_type_code text NOT NULL,
    is_financial boolean NOT NULL,
    is_kpi_eligible boolean NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, transaction_type_code, valid_from)
);

CREATE TABLE stg.currency (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    currency_code text NOT NULL,
    iso_numeric_code text NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, currency_code)
);

CREATE TABLE stg.fx_rate (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    rate_date date NOT NULL,
    currency_code text NOT NULL,
    rate_type_code text NOT NULL,
    rate_to_try numeric(20,10) NOT NULL,
    source_published_at timestamptz NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, rate_date, currency_code, rate_type_code)
);

CREATE TABLE stg.macro_indicator (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    indicator_code text NOT NULL,
    observation_date date NOT NULL,
    revision_number integer NOT NULL,
    observation_value numeric(20,10) NOT NULL,
    unit_code text NOT NULL,
    published_at timestamptz NOT NULL,
    source_label text NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, indicator_code, observation_date, revision_number)
);

CREATE TABLE stg.sector_benchmark (
    snapshot_id uuid NOT NULL,
    record_no bigint NOT NULL,
    indicator_code text NOT NULL,
    observation_date date NOT NULL,
    revision_number integer NOT NULL,
    observation_value numeric(20,10) NOT NULL,
    unit_code text NOT NULL,
    published_at timestamptz NOT NULL,
    source_label text NOT NULL,
    PRIMARY KEY (snapshot_id, record_no),
    FOREIGN KEY (snapshot_id, record_no) REFERENCES raw.source_record,
    UNIQUE (snapshot_id, indicator_code, observation_date, revision_number)
);
