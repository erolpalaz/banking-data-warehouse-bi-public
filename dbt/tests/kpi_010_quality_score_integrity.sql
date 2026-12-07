select pipeline_run_id, dataset_code
from {{ ref('kpi_010_data_quality_score') }}
group by pipeline_run_id, dataset_code
having count(*) <> 1
    or bool_or(
        (evaluated_rule_count = 0) <> (evaluated_weight = 0)
        or (evaluated_rule_count = 0) <> (quality_score_pct is null)
        or (evaluated_rule_count = 0) <> (publish_decision is null)
        or quality_score_pct not between 0 and 100
        or (publish_decision is not distinct from 'BLOCKED') <> (blocking_rule_codes is not null)
    )
