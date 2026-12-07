-- Set fixture_source to the source in the synthetic Week 2 rehearsal report.
WITH snapshots AS (
    SELECT snapshot_id, source_system, source_extract_date, dataset_code
    FROM raw.snapshot WHERE source_system = :'fixture_source' AND revision = 1
      AND dataset_code IN ('src_customer','src_account','src_loan')
), observations AS (
    SELECT s.*, c.record_no, c.customer_id FROM snapshots s
    JOIN stg.customer c USING (snapshot_id) WHERE s.dataset_code='src_customer'
    UNION ALL
    SELECT s.*, a.record_no, a.customer_id FROM snapshots s
    JOIN stg.account a USING (snapshot_id) WHERE s.dataset_code='src_account'
    UNION ALL
    SELECT s.*, l.record_no, l.customer_id FROM snapshots s
    JOIN stg.loan l USING (snapshot_id) WHERE s.dataset_code='src_loan'
), matches AS (
    SELECT o.dataset_code, o.snapshot_id, o.record_no, count(d.customer_key) AS versions
    FROM observations o LEFT JOIN dw.dim_customer d
      ON d.source_system=o.source_system AND d.customer_id=o.customer_id AND d.customer_key>0
     AND o.source_extract_date <@ daterange(d.effective_from,d.effective_to,'[)')
    GROUP BY o.dataset_code, o.snapshot_id, o.record_no
)
SELECT dataset_code, count(*) AS daily_rows, count(*) FILTER (WHERE versions=0) AS missing,
       count(*) FILTER (WHERE versions>1) AS ambiguous
FROM matches GROUP BY dataset_code ORDER BY dataset_code;
