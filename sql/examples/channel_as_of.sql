-- psql: supply fixture_source from the Week 2 synthetic rehearsal report.
-- Revision 1 is the published revision of this rehearsal. Count every staged event,
-- including reversals and failures, when testing dimensional coverage.
WITH matches AS (
    SELECT t.snapshot_id, t.record_no, count(c.channel_key) AS versions,
           bool_or(c.is_digital) AS digital
    FROM raw.snapshot s
    JOIN stg.transaction t USING (snapshot_id)
    LEFT JOIN dw.dim_channel c
      ON c.source_system = s.source_system AND c.channel_code = t.channel_code
     AND c.channel_key > 0
     AND (t.transaction_timestamp AT TIME ZONE 'Europe/Istanbul')::date >= c.effective_from
     AND (t.transaction_timestamp AT TIME ZONE 'Europe/Istanbul')::date < c.effective_to
    WHERE s.source_system = :'fixture_source' AND s.dataset_code = 'src_transaction' AND s.revision = 1
    GROUP BY t.snapshot_id, t.record_no
)
SELECT count(*) AS events, count(*) FILTER (WHERE versions = 0) AS missing,
       count(*) FILTER (WHERE versions > 1) AS ambiguous,
       count(*) FILTER (WHERE versions = 1 AND digital) AS digital_events,
       count(*) FILTER (WHERE versions = 1 AND NOT digital) AS other_events
FROM matches;
