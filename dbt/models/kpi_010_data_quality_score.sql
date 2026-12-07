with scores as (
    select
        true as is_synthetic,
        pipeline_run_id,
        dataset_code,
        count(pass_rate) as evaluated_rule_count,
        coalesce(sum(severity_weight) filter (where pass_rate is not null), 0) as evaluated_weight,
        100 * sum(severity_weight * pass_rate)
            / nullif(sum(severity_weight) filter (where pass_rate is not null), 0) as quality_score_pct,
        case
            when bool_or(is_blocking_failure) then 'BLOCKED'
            when bool_or(status = 'WARN') then 'WARN'
            when count(pass_rate) > 0 then 'PASS'
        end as publish_decision,
        array_agg(rule_code order by rule_code) filter (where is_blocking_failure) as blocking_rule_codes
    from {{ source('warehouse', 'fact_data_quality_result') }}
    group by pipeline_run_id, dataset_code
)
select
    scores.*,
    run.source_system,
    run.source_extract_date,
    run.revision,
    scores.pipeline_run_id::text as pipeline_run_key,
    array_to_string(scores.blocking_rule_codes, ', ') as blocking_rule_codes_text
from scores
join {{ source('audit', 'pipeline_run') }} as run using (pipeline_run_id, dataset_code)
