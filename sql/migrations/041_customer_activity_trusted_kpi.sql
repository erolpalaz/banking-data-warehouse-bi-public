CREATE VIEW audit.customer_activity_trusted_kpi AS
SELECT pointer.bank_source, pointer.latest_as_of_date, pointer.latest_decision,
       pointer.freshness_warning, pointer.trusted_as_of_date, activity.active_customer_count
FROM audit.customer_activity_publication_pointer pointer
LEFT JOIN audit.transaction_fact_load pinned_load
    ON pinned_load.snapshot_id = pointer.transaction_snapshot_id
LEFT JOIN raw.snapshot pinned_snapshot
    ON pinned_snapshot.snapshot_id = pinned_load.snapshot_id
    AND pinned_snapshot.dataset_code = 'src_transaction'
    AND pinned_snapshot.source_system = pointer.bank_source
    AND pinned_snapshot.source_extract_date <= pointer.trusted_as_of_date
    AND pinned_load.completed_at <= pointer.trusted_decided_at
LEFT JOIN LATERAL (
    WITH trusted_window AS MATERIALIZED (
        SELECT fact.transaction_id, fact.original_transaction_id, fact.customer_key,
               fact.eligible_transaction_count, fact.transaction_status_code
        FROM dw.fact_transaction fact
        JOIN audit.transaction_fact_load load ON load.snapshot_id = fact.load_batch_id
        JOIN raw.snapshot snapshot ON snapshot.snapshot_id = load.snapshot_id
            AND snapshot.source_system = fact.source_system
            AND snapshot.dataset_code = 'src_transaction'
        JOIN dw.dim_date day ON day.date_key = fact.transaction_date_key
        WHERE fact.source_system = pointer.bank_source
          AND day.full_date BETWEEN pointer.trusted_as_of_date - 29 AND pointer.trusted_as_of_date
          AND snapshot.source_extract_date <= pinned_snapshot.source_extract_date
          AND load.completed_at <= pinned_load.completed_at
    )
    SELECT count(DISTINCT customer.customer_id) AS active_customer_count
    FROM trusted_window activity
    JOIN dw.dim_customer customer ON customer.customer_key = activity.customer_key
    WHERE activity.eligible_transaction_count = 1
      AND NOT EXISTS (
          SELECT 1 FROM trusted_window reversal
          WHERE reversal.transaction_status_code = 'REVERSAL'
            AND reversal.original_transaction_id = activity.transaction_id
      )
    HAVING pinned_snapshot.snapshot_id IS NOT NULL
) activity ON true;
