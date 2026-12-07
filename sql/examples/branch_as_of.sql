-- Set fixture_source to the synthetic source in the Week 2 rehearsal report.
WITH snapshots AS (
    SELECT snapshot_id, source_system, source_extract_date, dataset_code
    FROM raw.snapshot
    WHERE source_system = :'fixture_source' AND revision = 1
      AND dataset_code IN ('src_account', 'src_account_branch_history', 'src_loan')
), assignments AS (
    SELECT s.source_system, s.source_extract_date, h.account_id, h.branch_code
    FROM snapshots s JOIN stg.account_branch_history h USING (snapshot_id)
    WHERE s.dataset_code = 'src_account_branch_history'
      AND h.valid_from <= s.source_extract_date
      AND (h.valid_to IS NULL OR s.source_extract_date < h.valid_to)
), observations AS (
    SELECT s.source_system, s.source_extract_date, s.dataset_code, a.snapshot_id, a.record_no,
           a.account_id AS entity_id, a.account_status AS state, a.account_status = 'ACTIVE' AS expected,
           count(h.branch_code) AS assignments,
           CASE WHEN count(h.branch_code) = 1 THEN min(h.branch_code) END AS branch_code
    FROM snapshots s JOIN stg.account a USING (snapshot_id)
    LEFT JOIN assignments h USING (source_system, source_extract_date, account_id)
    WHERE s.dataset_code = 'src_account'
    GROUP BY s.source_system, s.source_extract_date, s.dataset_code, a.snapshot_id, a.record_no,
             a.account_id, a.account_status
    UNION ALL
    SELECT s.source_system, s.source_extract_date, s.dataset_code, l.snapshot_id, l.record_no,
           l.loan_id, 'LOAN', true, 1, l.branch_code
    FROM snapshots s JOIN stg.loan l USING (snapshot_id)
    WHERE s.dataset_code = 'src_loan'
), matches AS (
    SELECT o.*, d.versions, d.region_code
    FROM observations o
    CROSS JOIN LATERAL (
        SELECT count(*) AS versions, CASE WHEN count(*) = 1 THEN min(region_code) END AS region_code
        FROM dw.dim_branch b
        WHERE b.branch_key > 0 AND b.source_system = o.source_system AND b.branch_code = o.branch_code
          AND o.source_extract_date <@ daterange(b.effective_from, b.effective_to, '[)')
    ) d
)
SELECT dataset_code, state, branch_code, region_code, count(*) AS daily_rows,
       count(*) FILTER (WHERE assignments <> expected::int) AS assignment_errors,
       count(*) FILTER (WHERE versions <> expected::int) AS version_errors,
       count(*) FILTER (WHERE expected AND versions = 0) AS missing,
       count(*) FILTER (WHERE versions > 1 OR assignments > 1) AS ambiguous
FROM matches GROUP BY dataset_code, state, branch_code, region_code
ORDER BY dataset_code, state, branch_code, region_code;
