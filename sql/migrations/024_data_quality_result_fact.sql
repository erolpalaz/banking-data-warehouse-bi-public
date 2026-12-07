ALTER TABLE audit.pipeline_run ADD UNIQUE (pipeline_run_id,dataset_code);
ALTER TABLE dw.dim_dq_rule ADD UNIQUE (dq_rule_key,rule_code,severity_weight);
ALTER TABLE raw.snapshot ADD UNIQUE (snapshot_id,pipeline_run_id);

CREATE TABLE dw.fact_data_quality_result (
    pipeline_run_id uuid NOT NULL,
    dataset_code text NOT NULL,
    rule_code text NOT NULL,
    dq_rule_key bigint NOT NULL CHECK (dq_rule_key > 0),
    run_date_key integer NOT NULL REFERENCES dw.dim_date CHECK (run_date_key > 0),
    records_evaluated bigint NOT NULL CHECK (records_evaluated >= 0),
    records_failed bigint NOT NULL CHECK (records_failed BETWEEN 0 AND records_evaluated),
    pass_rate numeric GENERATED ALWAYS AS
        ((records_evaluated - records_failed)::numeric / nullif(records_evaluated, 0)) STORED,
    severity_weight integer NOT NULL,
    is_blocking_failure boolean NOT NULL CHECK (NOT is_blocking_failure OR records_failed > 0),
    status text GENERATED ALWAYS AS (
        CASE WHEN records_evaluated = 0 THEN 'NOT_EVALUATED'
             WHEN records_failed = 0 THEN 'PASS'
             WHEN is_blocking_failure THEN 'FAIL'
             ELSE 'WARN' END
    ) STORED,
    quarantine_snapshot_id uuid CHECK (quarantine_snapshot_id IS NULL OR records_failed > 0),
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (pipeline_run_id,dataset_code,rule_code),
    FOREIGN KEY (pipeline_run_id,dataset_code) REFERENCES audit.pipeline_run (pipeline_run_id,dataset_code),
    FOREIGN KEY (dq_rule_key,rule_code,severity_weight)
        REFERENCES dw.dim_dq_rule (dq_rule_key,rule_code,severity_weight),
    FOREIGN KEY (quarantine_snapshot_id,pipeline_run_id) REFERENCES raw.snapshot (snapshot_id,pipeline_run_id)
);

CREATE FUNCTION dw.reject_dq_result_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Published quality results are immutable';
END;
$$;
CREATE TRIGGER dq_result_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON dw.fact_data_quality_result
    FOR EACH STATEMENT EXECUTE FUNCTION dw.reject_dq_result_change();
