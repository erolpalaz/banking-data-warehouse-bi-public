with rules as (
    select pipeline_run_id, dataset_code, rule_code, severity_weight, is_blocking_failure,
           records_evaluated, records_failed,
           (records_evaluated - records_failed)::numeric / nullif(records_evaluated, 0) as rule_rate
    from {{ source('warehouse', 'fact_data_quality_result') }}
), expected as (
    select pipeline_run_id, dataset_code,
           count(*) filter (where records_evaluated > 0) as expected_count,
           sum(case when records_evaluated > 0 then severity_weight else 0 end) as expected_weight,
           100 * sum(rule_rate * severity_weight)
               / nullif(sum(severity_weight) filter (where records_evaluated > 0), 0) as expected_pct,
           case when bool_or(is_blocking_failure) then 'BLOCKED'
                when bool_or(records_failed > 0) then 'WARN'
                when bool_or(records_evaluated > 0) then 'PASS' end as expected_decision,
           array_agg(rule_code order by rule_code) filter (where is_blocking_failure) as expected_blockers
    from rules
    group by pipeline_run_id, dataset_code
), mart as (
    select *, count(*) over (partition by pipeline_run_id, dataset_code) as mart_rows
    from {{ ref('kpi_010_data_quality_score') }}
)
select pipeline_run_id, dataset_code, m.mart_rows,
       e.expected_count, m.evaluated_rule_count, e.expected_weight, m.evaluated_weight,
       e.expected_pct, m.quality_score_pct, e.expected_decision, m.publish_decision,
       e.expected_blockers, m.blocking_rule_codes
from expected as e
full outer join mart as m using (pipeline_run_id, dataset_code)
where e.pipeline_run_id is null or m.pipeline_run_id is null or m.mart_rows <> 1
   or e.expected_count is distinct from m.evaluated_rule_count
   or e.expected_weight is distinct from m.evaluated_weight
   or (e.expected_pct is null) <> (m.quality_score_pct is null)
   or abs(e.expected_pct - m.quality_score_pct) > 100 * 0.00000001
   or e.expected_decision is distinct from m.publish_decision
   or e.expected_blockers is distinct from m.blocking_rule_codes
