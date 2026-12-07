CREATE VIEW audit.sector_publication_pointer AS
WITH decisions AS (
    SELECT d.*, request #>> '{src_macro_indicator,0}' AS macro_source,
           request #>> '{src_sector_benchmark,0}' AS sector_source
    FROM audit.publish_decision d
    WHERE data_product_code = 'mart_sector_context_monthly'
), latest AS (
    SELECT DISTINCT ON (macro_source, sector_source) *
    FROM decisions
    ORDER BY macro_source, sector_source, as_of_date DESC, decided_at DESC, decision_id DESC
), trusted AS (
    SELECT DISTINCT ON (macro_source, sector_source) *
    FROM decisions
    WHERE decision IN ('PASS', 'WARN')
    ORDER BY macro_source, sector_source, as_of_date DESC, decided_at DESC, decision_id DESC
)
SELECT l.macro_source, l.sector_source, l.decision_id AS latest_decision_id,
       l.as_of_date AS latest_as_of_date, l.decision AS latest_decision,
       l.blocking_rule_codes, l.warning_rule_codes,
       l.decision = 'BLOCKED' AS freshness_warning,
       t.decision_id AS trusted_decision_id, t.as_of_date AS trusted_as_of_date,
       t.decision AS trusted_decision, t.decided_at AS trusted_decided_at,
       (t.evidence #>> '{src_macro_indicator,snapshot}')::uuid AS macro_snapshot_id,
       (t.evidence #>> '{src_sector_benchmark,snapshot}')::uuid AS sector_snapshot_id
FROM latest l LEFT JOIN trusted t USING (macro_source, sector_source);
