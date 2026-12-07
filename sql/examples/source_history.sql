-- Run only after the two SYNTHETIC_CRM sample loads.
SELECT source_system, dataset_code, source_extract_date, revision,
       row_count, status, completed_at
FROM audit.snapshot_inventory
WHERE source_system = 'SYNTHETIC_CRM'
ORDER BY source_extract_date, revision;

SELECT record_no, payload->>'customer_id' AS customer_id,
       payload->>'city_code' AS city_code
FROM raw.source_record
WHERE snapshot_id = raw.snapshot_as_of('SYNTHETIC_CRM','src_customer','2025-01-01')
ORDER BY record_no;

SELECT source_extract_date, status, rows_loaded, error_code
FROM audit.pipeline_run
WHERE source_system = 'SYNTHETIC_CRM'
ORDER BY started_at;

-- Must return zero mismatches.
SELECT s.snapshot_id, s.row_count, count(r.record_no) AS actual_rows
FROM raw.snapshot s
LEFT JOIN raw.source_record r USING(snapshot_id)
GROUP BY s.snapshot_id, s.row_count
HAVING s.row_count <> count(r.record_no);
