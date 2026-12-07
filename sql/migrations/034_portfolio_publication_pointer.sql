CREATE VIEW audit.portfolio_publication_pointer AS
WITH decisions AS (
    SELECT decision_id, as_of_date, decision, decided_at, blocking_rule_codes, warning_rule_codes, evidence,
           request #>> '{src_loan,0}' AS bank_source,
           request #>> '{src_fx_rate,0}' AS fx_source
    FROM audit.publish_decision
    WHERE data_product_code = 'mart_portfolio_quality_monthly'
), latest AS (
    SELECT DISTINCT ON (bank_source, fx_source) *
    FROM decisions
    ORDER BY bank_source, fx_source, as_of_date DESC, decided_at DESC, decision_id DESC
), trusted AS (
    SELECT DISTINCT ON (bank_source, fx_source) *
    FROM decisions
    WHERE decision IN ('PASS', 'WARN')
    ORDER BY bank_source, fx_source, as_of_date DESC, decided_at DESC, decision_id DESC
)
SELECT l.bank_source, l.fx_source, l.decision_id AS latest_decision_id,
       l.as_of_date AS latest_as_of_date, l.decision AS latest_decision, l.decided_at AS latest_decided_at,
       l.blocking_rule_codes AS latest_blocking_rule_codes,
       l.warning_rule_codes AS latest_warning_rule_codes,
       l.decision = 'BLOCKED' AS freshness_warning,
       t.decision_id AS trusted_decision_id, t.as_of_date AS trusted_as_of_date,
       t.decision AS trusted_decision, t.decided_at AS trusted_decided_at,
       (t.evidence #>> '{src_loan,snapshot}')::uuid AS loan_snapshot_id,
       (t.evidence #>> '{src_loan_installment,snapshot}')::uuid AS loan_installment_snapshot_id,
       (t.evidence #>> '{src_loan_payment,snapshot}')::uuid AS loan_payment_snapshot_id,
       (t.evidence #>> '{src_loan_payment_allocation,snapshot}')::uuid AS loan_payment_allocation_snapshot_id,
       (t.evidence #>> '{src_fx_rate,snapshot}')::uuid AS fx_rate_snapshot_id,
       (t.evidence #>> '{src_customer_segment_history,snapshot}')::uuid AS customer_segment_history_snapshot_id
FROM latest l LEFT JOIN trusted t USING (bank_source, fx_source);
