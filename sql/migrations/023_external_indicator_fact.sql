CREATE TABLE audit.external_indicator_fact_load (
    snapshot_id uuid PRIMARY KEY REFERENCES audit.staging_run,
    source_system text NOT NULL,
    dataset_code text NOT NULL CHECK (dataset_code IN ('src_macro_indicator','src_sector_benchmark')),
    matched_count bigint NOT NULL CHECK (matched_count >= 0),
    inserted_count bigint NOT NULL CHECK (inserted_count BETWEEN 0 AND matched_count),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (snapshot_id,source_system,dataset_code)
);

CREATE TABLE dw.fact_external_indicator_observation (
    source_system text NOT NULL,
    dataset_code text NOT NULL,
    indicator_code text NOT NULL,
    observation_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (observation_date_key > 0),
    revision_number integer NOT NULL CHECK (revision_number >= 0),
    indicator_key bigint NOT NULL REFERENCES dw.dim_indicator CHECK (indicator_key > 0),
    publication_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (publication_date_key > 0),
    published_at timestamptz NOT NULL,
    observation_value numeric(20,10) NOT NULL CHECK (observation_value <> 'NaN'::numeric),
    unit_code text NOT NULL,
    source_label text NOT NULL CHECK (btrim(source_label) <> ''),
    load_batch_id uuid NOT NULL,
    source_record_no bigint NOT NULL,
    source_observation_id text GENERATED ALWAYS AS (load_batch_id::text || ':' || source_record_no::text) STORED,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (source_system,dataset_code,indicator_code,observation_date_key,revision_number),
    UNIQUE (load_batch_id,source_record_no),
    FOREIGN KEY (load_batch_id,source_system,dataset_code)
        REFERENCES audit.external_indicator_fact_load (snapshot_id,source_system,dataset_code),
    FOREIGN KEY (load_batch_id,source_record_no) REFERENCES raw.source_record (snapshot_id,record_no)
);

CREATE VIEW dw.v_external_indicator_observation AS
SELECT f.*,
       revision_number = max(revision_number) OVER (
           PARTITION BY source_system,dataset_code,indicator_code,observation_date_key
       ) AS is_latest_revision
FROM dw.fact_external_indicator_observation f;
