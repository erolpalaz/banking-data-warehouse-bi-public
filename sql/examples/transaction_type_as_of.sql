-- psql variable fixture_source is the source from the synthetic Week 2 report.
-- Include every event in revision 1, irrespective of status or initiator.
WITH event_matches AS (
    SELECT t.snapshot_id, t.record_no, t.transaction_type_code,
           count(d.transaction_type_key) AS versions,
           bool_or(d.is_financial) AS financial,
           bool_or(d.is_active_customer_eligible) AS type_eligible
    FROM raw.snapshot s
    JOIN stg.transaction t USING (snapshot_id)
    LEFT JOIN dw.dim_transaction_type d
      ON d.source_system = s.source_system AND d.transaction_type_code = t.transaction_type_code
     AND d.transaction_type_key > 0
     AND (t.transaction_timestamp AT TIME ZONE 'Europe/Istanbul')::date <@
         daterange(d.effective_from, d.effective_to, '[)')
    WHERE s.source_system = :'fixture_source' AND s.dataset_code = 'src_transaction' AND s.revision = 1
    GROUP BY t.snapshot_id, t.record_no, t.transaction_type_code
)
SELECT transaction_type_code, count(*) AS events,
       count(*) FILTER (WHERE versions = 0) AS missing,
       count(*) FILTER (WHERE versions > 1) AS ambiguous,
       count(*) FILTER (WHERE versions = 1 AND financial) AS financial_events,
       count(*) FILTER (WHERE versions = 1 AND type_eligible) AS events_with_eligible_type
FROM event_matches GROUP BY transaction_type_code ORDER BY transaction_type_code;
