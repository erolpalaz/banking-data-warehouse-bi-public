CREATE VIEW audit.sector_trusted_observations AS
SELECT pointer.macro_source, pointer.sector_source, pointer.latest_decision, pointer.latest_as_of_date,
       pointer.freshness_warning, pointer.trusted_decision, pointer.trusted_as_of_date,
       pointer.trusted_decision_id IS NOT NULL AND NOT trusted.valid AS observation_data_warning,
       trusted.dataset_code, trusted.extract_date, trusted.indicator_code, trusted.indicator_name_tr,
       trusted.observation_date, trusted.revision_number, trusted.publication_date,
       trusted.unit_code, trusted.observation_value
FROM audit.sector_publication_pointer pointer
CROSS JOIN LATERAL (
    WITH resolved AS (
        SELECT feed.dataset_code, load.snapshot_id, load.matched_count, snapshot.source_extract_date AS extract_date,
               staged.record_no, staged.indicator_code, indicator.indicator_name_tr, staged.observation_date,
               fact.revision_number, publication.full_date AS publication_date, fact.unit_code, fact.observation_value
        FROM (VALUES
            ('src_macro_indicator', pointer.macro_source, pointer.macro_snapshot_id),
            ('src_sector_benchmark', pointer.sector_source, pointer.sector_snapshot_id)
        ) feed(dataset_code, source_system, snapshot_id)
        LEFT JOIN raw.snapshot snapshot ON (snapshot.snapshot_id, snapshot.dataset_code, snapshot.source_system)
            = (feed.snapshot_id, feed.dataset_code, feed.source_system)
        LEFT JOIN audit.external_indicator_fact_load load ON load.snapshot_id = snapshot.snapshot_id
            AND (load.source_system, load.dataset_code, load.matched_count)
                = (feed.source_system, feed.dataset_code, snapshot.row_count)
            AND load.matched_count > 0
        LEFT JOIN LATERAL (
            SELECT record_no, indicator_code, observation_date, revision_number,
                   observation_value, unit_code, published_at, source_label
            FROM stg.macro_indicator WHERE snapshot_id = load.snapshot_id AND feed.dataset_code = 'src_macro_indicator'
            UNION ALL
            SELECT record_no, indicator_code, observation_date, revision_number,
                   observation_value, unit_code, published_at, source_label
            FROM stg.sector_benchmark WHERE snapshot_id = load.snapshot_id AND feed.dataset_code = 'src_sector_benchmark'
        ) staged ON true
        LEFT JOIN dw.dim_date observation ON observation.full_date = staged.observation_date
        -- A repeated observation can belong to an earlier fact batch. Use the full observation key.
        LEFT JOIN dw.fact_external_indicator_observation fact
            ON (fact.source_system, fact.dataset_code, fact.indicator_code, fact.observation_date_key, fact.revision_number)
             = (feed.source_system, feed.dataset_code, staged.indicator_code, observation.date_key, staged.revision_number)
            AND (fact.observation_value, fact.unit_code, fact.published_at, fact.source_label)
              = (staged.observation_value, staged.unit_code, staged.published_at, staged.source_label)
        LEFT JOIN dw.dim_indicator indicator ON indicator.indicator_key = fact.indicator_key
        LEFT JOIN dw.dim_date publication ON publication.date_key = fact.publication_date_key
    ), integrity AS (
        SELECT bool_and(valid) AS valid
        FROM (
            SELECT snapshot_id IS NOT NULL AND count(record_no) = max(matched_count)
                AND count(revision_number) = max(matched_count) AS valid
            FROM resolved GROUP BY dataset_code, snapshot_id
        ) feeds
    ), latest_observations AS (
        SELECT DISTINCT ON (dataset_code, indicator_code, observation_date)
               dataset_code, extract_date, indicator_code, indicator_name_tr, observation_date,
               revision_number, publication_date, unit_code, observation_value
        FROM resolved
        ORDER BY dataset_code, indicator_code, observation_date, revision_number DESC
    )
    SELECT integrity.valid, latest_observations.*
    FROM integrity LEFT JOIN latest_observations ON integrity.valid
) trusted;
