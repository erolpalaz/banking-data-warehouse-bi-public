CREATE TABLE audit.publish_decision (
    decision_id uuid PRIMARY KEY,
    data_product_code text NOT NULL,
    as_of_date date NOT NULL,
    request jsonb NOT NULL,
    evidence jsonb NOT NULL,
    decision text NOT NULL CHECK (decision IN ('PASS','WARN','BLOCKED')),
    blocking_rule_codes text[] NOT NULL,
    warning_rule_codes text[] NOT NULL,
    reconciliation_status text NOT NULL,
    freshness_status text NOT NULL,
    dq_score numeric,
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TRIGGER publish_decision_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON audit.publish_decision
    FOR EACH STATEMENT EXECUTE FUNCTION raw.reject_mutation();
