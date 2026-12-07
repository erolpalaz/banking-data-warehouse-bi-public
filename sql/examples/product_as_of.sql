-- Set the psql variable fixture_source to the source in the synthetic Week 2 report.
WITH snapshots AS (
    SELECT snapshot_id, source_system, dataset_code, source_extract_date
    FROM raw.snapshot
    WHERE source_system = :'fixture_source' AND revision = 1
      AND dataset_code IN ('src_account', 'src_loan')
), observations AS (
    SELECT s.*, a.record_no, a.account_id AS entity_id, a.product_code, 'DEPOSIT' AS expected_domain
    FROM snapshots s JOIN stg.account a USING (snapshot_id)
    WHERE s.dataset_code = 'src_account'
    UNION ALL
    SELECT s.*, l.record_no, l.loan_id, l.product_code, 'LOAN'
    FROM snapshots s JOIN stg.loan l USING (snapshot_id)
    WHERE s.dataset_code = 'src_loan'
), matches AS (
    SELECT o.dataset_code, o.product_code, o.entity_id, o.snapshot_id, o.record_no,
           count(d.product_key) AS versions,
           bool_and(d.product_domain = o.expected_domain) AS correct_domain
    FROM observations o
    LEFT JOIN dw.dim_product d ON d.source_system = o.source_system AND d.product_code = o.product_code
      AND d.product_key > 0 AND o.source_extract_date <@ daterange(d.effective_from, d.effective_to, '[)')
    GROUP BY o.dataset_code, o.product_code, o.entity_id, o.snapshot_id, o.record_no
)
SELECT dataset_code, product_code, count(*) AS daily_rows, count(DISTINCT entity_id) AS entities,
       count(*) FILTER (WHERE versions = 0) AS missing,
       count(*) FILTER (WHERE versions > 1) AS ambiguous,
       count(*) FILTER (WHERE versions = 1 AND NOT correct_domain) AS wrong_domain
FROM matches GROUP BY dataset_code, product_code ORDER BY dataset_code, product_code;
