-- Foundation only: analytical fact/dimension DDL follows staging validation.
CREATE SCHEMA raw;
CREATE SCHEMA stg;
CREATE SCHEMA dw;
CREATE SCHEMA mart;

CREATE TABLE audit.pipeline_run (
    pipeline_run_id uuid PRIMARY KEY,
    source_system text NOT NULL CHECK (length(source_system) > 0),
    dataset_code text NOT NULL CHECK (length(dataset_code) > 0),
    source_extract_date date NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    status text NOT NULL CHECK (status IN ('RUNNING','SUCCEEDED','FAILED','REPLAYED')),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    completed_at timestamptz,
    rows_loaded bigint NOT NULL DEFAULT 0 CHECK (rows_loaded >= 0),
    error_code text,
    CHECK ((status = 'RUNNING' AND completed_at IS NULL)
        OR (status <> 'RUNNING' AND completed_at IS NOT NULL))
);

CREATE TABLE raw.snapshot (
    snapshot_id uuid PRIMARY KEY,
    pipeline_run_id uuid NOT NULL UNIQUE REFERENCES audit.pipeline_run,
    source_system text NOT NULL,
    dataset_code text NOT NULL,
    source_extract_date date NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[a-f0-9]{64}$'),
    source_bytes bytea NOT NULL,
    row_count bigint NOT NULL CHECK (row_count >= 0),
    ingested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (source_system,dataset_code,source_extract_date,revision)
);

CREATE TABLE raw.source_record (
    snapshot_id uuid NOT NULL REFERENCES raw.snapshot,
    record_no bigint NOT NULL CHECK (record_no > 0),
    payload_text text NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    source_record_hash text NOT NULL CHECK (source_record_hash ~ '^[a-f0-9]{64}$'),
    PRIMARY KEY (snapshot_id,record_no)
);
-- Business duplicates intentionally survive raw; later DQ must detect them.
CREATE INDEX snapshot_lookup_idx
    ON raw.snapshot(source_system,dataset_code,source_extract_date,revision DESC);

CREATE FUNCTION raw.reject_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Raw records are append-only; load a new revision';
END;
$$;
CREATE TRIGGER snapshot_immutable
    BEFORE UPDATE OR DELETE OR TRUNCATE ON raw.snapshot
    FOR EACH STATEMENT EXECUTE FUNCTION raw.reject_mutation();
CREATE TRIGGER record_immutable
    BEFORE UPDATE OR DELETE OR TRUNCATE ON raw.source_record
    FOR EACH STATEMENT EXECUTE FUNCTION raw.reject_mutation();

CREATE VIEW audit.snapshot_inventory AS
SELECT s.snapshot_id, s.source_system, s.dataset_code,
       s.source_extract_date, s.revision, s.row_count,
       s.source_sha256, r.status, r.completed_at
FROM raw.snapshot s JOIN audit.pipeline_run r USING (pipeline_run_id);
