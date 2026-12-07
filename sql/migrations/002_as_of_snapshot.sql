-- Exact-date lookup. No silent forward-fill across missing daily extracts.
CREATE FUNCTION raw.snapshot_as_of(
    p_source text, p_dataset text, p_date date,
    p_known_at timestamptz DEFAULT 'infinity'
) RETURNS uuid LANGUAGE plpgsql STABLE AS $$
DECLARE result_id uuid;
BEGIN
    SELECT s.snapshot_id INTO result_id
    FROM raw.snapshot s
    JOIN audit.pipeline_run r USING (pipeline_run_id)
    WHERE s.source_system=p_source AND s.dataset_code=p_dataset
      AND s.source_extract_date=p_date
      AND r.status='SUCCEEDED' AND r.completed_at <= p_known_at
    ORDER BY s.revision DESC LIMIT 1;
    IF result_id IS NULL THEN
        RAISE EXCEPTION 'No completed snapshot for requested source/date/knowledge cutoff';
    END IF;
    RETURN result_id;
END;
$$;
