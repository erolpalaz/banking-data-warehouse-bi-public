-- Use the synthetic Week 2 report's source as the psql variable fixture_source.
WITH extracts AS (
    SELECT snapshot_id,source_system,dataset_code,source_extract_date
    FROM raw.snapshot WHERE source_system=:'fixture_source' AND revision=1
      AND dataset_code IN ('src_loan','src_loan_installment','src_loan_status_event',
                           'src_loan_payment','src_loan_payment_allocation')
), payments AS (
    SELECT s.*,p.record_no,p.payment_id,p.loan_id,p.payment_date
    FROM extracts s JOIN stg.loan_payment p USING (snapshot_id) WHERE s.dataset_code='src_loan_payment'
), observations AS (
    SELECT s.source_system,s.dataset_code,s.snapshot_id,l.record_no,l.loan_id,s.source_extract_date AS business_date
    FROM extracts s JOIN stg.loan l USING (snapshot_id) WHERE s.dataset_code='src_loan'
    UNION ALL
    SELECT s.source_system,s.dataset_code,s.snapshot_id,i.record_no,i.loan_id,s.source_extract_date
    FROM extracts s JOIN stg.loan_installment i USING (snapshot_id) WHERE s.dataset_code='src_loan_installment'
    UNION ALL
    SELECT s.source_system,s.dataset_code,s.snapshot_id,e.record_no,e.loan_id,
           (e.event_timestamp AT TIME ZONE 'Europe/Istanbul')::date
    FROM extracts s JOIN stg.loan_status_event e USING (snapshot_id) WHERE s.dataset_code='src_loan_status_event'
    UNION ALL
    SELECT source_system,dataset_code,snapshot_id,record_no,loan_id,payment_date FROM payments
    UNION ALL
    SELECT s.source_system,s.dataset_code,s.snapshot_id,a.record_no,p.loan_id,p.payment_date
    FROM extracts s JOIN stg.loan_payment_allocation a USING (snapshot_id)
    LEFT JOIN payments p ON p.source_system=s.source_system AND p.source_extract_date=s.source_extract_date
                        AND p.payment_id=a.payment_id
    WHERE s.dataset_code='src_loan_payment_allocation'
), matches AS (
    SELECT o.dataset_code,o.snapshot_id,o.record_no,count(d.loan_key) AS versions
    FROM observations o LEFT JOIN dw.dim_loan d
      ON d.source_system=o.source_system AND d.loan_id=o.loan_id AND d.loan_key>0
     AND o.business_date <@ daterange(d.effective_from,d.effective_to,'[)')
    GROUP BY o.dataset_code,o.snapshot_id,o.record_no
)
SELECT dataset_code,count(*) AS observations,count(*) FILTER (WHERE versions=0) AS missing,
       count(*) FILTER (WHERE versions>1) AS ambiguous
FROM matches GROUP BY dataset_code ORDER BY dataset_code;
