-- Set fixture_source to the source in the synthetic Week 2 rehearsal report.
-- Daily extracts use their observation date. Events use their Istanbul business date.
WITH snapshots AS (
    SELECT snapshot_id,source_system,source_extract_date,dataset_code
    FROM raw.snapshot WHERE source_system=:'fixture_source' AND revision=1
      AND dataset_code IN ('src_account','src_transaction')
), observations AS (
    SELECT s.dataset_code,s.source_system,s.snapshot_id,a.record_no,s.source_extract_date AS business_date,
           a.account_id,a.customer_id,a.currency_code,a.account_status AS expected_status
    FROM snapshots s JOIN stg.account a USING (snapshot_id) WHERE s.dataset_code='src_account'
    UNION ALL
    SELECT s.dataset_code,s.source_system,s.snapshot_id,t.record_no,
           (t.transaction_timestamp AT TIME ZONE 'Europe/Istanbul')::date,t.account_id,t.customer_id,t.currency_code,'ACTIVE'
    FROM snapshots s JOIN stg.transaction t USING (snapshot_id) WHERE s.dataset_code='src_transaction'
), matches AS (
    SELECT o.dataset_code,o.snapshot_id,o.record_no,count(d.account_key) AS versions,
           bool_and(d.account_status=o.expected_status AND d.currency_code=o.currency_code
                    AND (o.customer_id IS NULL OR d.customer_id=o.customer_id)) AS consistent
    FROM observations o LEFT JOIN dw.dim_account d
      ON d.source_system=o.source_system AND d.account_id=o.account_id AND d.account_key>0
     AND o.business_date <@ daterange(d.effective_from,d.effective_to,'[)')
    GROUP BY o.dataset_code,o.snapshot_id,o.record_no
)
SELECT dataset_code,count(*) AS observations,count(*) FILTER (WHERE versions=0) AS missing,
       count(*) FILTER (WHERE versions>1) AS ambiguous,
       count(*) FILTER (WHERE versions=1 AND NOT consistent) AS inconsistent
FROM matches GROUP BY dataset_code ORDER BY dataset_code;
