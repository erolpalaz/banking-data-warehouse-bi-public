CREATE OR REPLACE VIEW audit.channel_trusted_kpi AS
SELECT pointer.bank_source, pointer.fx_source, pointer.latest_as_of_date, pointer.latest_decision,
       pointer.freshness_warning, pointer.trusted_as_of_date,
       activity.digital_transaction_count, activity.eligible_transaction_count,
       activity.eligible_transaction_amount_try
FROM audit.channel_publication_pointer pointer
LEFT JOIN audit.transaction_fact_load pinned_load
    ON pinned_load.snapshot_id = pointer.transaction_snapshot_id
    AND pinned_load.completed_at <= pointer.trusted_decided_at
LEFT JOIN raw.snapshot pinned_snapshot
    ON pinned_snapshot.snapshot_id = pinned_load.snapshot_id
    AND pinned_snapshot.dataset_code = 'src_transaction'
    AND pinned_snapshot.source_system = pointer.bank_source
    AND pinned_snapshot.source_extract_date <= pointer.trusted_as_of_date
LEFT JOIN LATERAL (
    WITH trusted_month AS MATERIALIZED (
        SELECT fact.transaction_id, fact.original_transaction_id, fact.channel_key,
               fact.eligible_transaction_count, fact.transaction_status_code, fact.amount_try
        FROM dw.fact_transaction fact
        JOIN audit.transaction_fact_load load ON load.snapshot_id = fact.load_batch_id
        JOIN raw.snapshot snapshot ON snapshot.snapshot_id = load.snapshot_id
            AND snapshot.source_system = fact.source_system
            AND snapshot.dataset_code = 'src_transaction'
        JOIN dw.dim_date day ON day.date_key = fact.transaction_date_key
        WHERE fact.source_system = pointer.bank_source
          AND day.full_date BETWEEN date_trunc('month', pointer.trusted_as_of_date::timestamp)::date
                                AND pointer.trusted_as_of_date
          AND snapshot.source_extract_date <= pinned_snapshot.source_extract_date
          AND load.completed_at <= pinned_load.completed_at
    )
    SELECT count(*) FILTER (WHERE channel.is_digital) AS digital_transaction_count,
           count(*) AS eligible_transaction_count,
           COALESCE(sum(original.amount_try), 0) AS eligible_transaction_amount_try
    FROM trusted_month original
    JOIN dw.dim_channel channel ON channel.channel_key = original.channel_key
    WHERE original.eligible_transaction_count = 1
      AND NOT EXISTS (
          SELECT 1 FROM trusted_month reversal
          WHERE reversal.transaction_status_code = 'REVERSAL'
            AND reversal.original_transaction_id = original.transaction_id
      )
    HAVING pinned_snapshot.snapshot_id IS NOT NULL
) activity ON true;
