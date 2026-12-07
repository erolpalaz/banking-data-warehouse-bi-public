CREATE FUNCTION dw.check_dq_result_severity() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    rule_severity text;
BEGIN
    SELECT severity INTO rule_severity FROM dw.dim_dq_rule WHERE dq_rule_key = NEW.dq_rule_key;
    IF (rule_severity = 'Critical' AND NEW.records_failed > 0 AND NOT NEW.is_blocking_failure)
        OR (rule_severity = 'Medium' AND NEW.is_blocking_failure) THEN
        RAISE EXCEPTION 'Quality result conflicts with severity policy' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER dq_result_severity BEFORE INSERT ON dw.fact_data_quality_result
    FOR EACH ROW EXECUTE FUNCTION dw.check_dq_result_severity();
