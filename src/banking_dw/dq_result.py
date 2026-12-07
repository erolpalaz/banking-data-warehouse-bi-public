"""Publish explicit evaluator counts against immutable rule versions."""

from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID


class QualityResultError(ValueError):
    pass


REQUIRED_FIELDS = {"rule_code", "rule_version", "records_evaluated", "records_failed"}
EXTERNAL_DATASETS = {"src_macro_indicator", "src_sector_benchmark"}


def _validate_batch(results):
    if not isinstance(results, list) or not results:
        raise QualityResultError("Provide a non-empty array of quality results.")
    codes = set()
    for row in results:
        if (not isinstance(row, dict) or not REQUIRED_FIELDS <= row.keys()
                or row.keys() - REQUIRED_FIELDS - {"threshold_exceeded"}):
            raise QualityResultError("Invalid quality result fields.")
        code, version = row["rule_code"], row["rule_version"]
        if (not isinstance(code, str) or not code.strip() or code in codes
                or type(version) is not int or not 1 <= version < 2**31):
            raise QualityResultError("Invalid or duplicate quality rule identity.")
        codes.add(code)
        evaluated, failed = row["records_evaluated"], row["records_failed"]
        if (type(evaluated) is not int or type(failed) is not int
                or not 0 <= failed <= evaluated < 2**63):
            raise QualityResultError("Invalid quality result counts.")
        if "threshold_exceeded" in row and type(row["threshold_exceeded"]) is not bool:
            raise QualityResultError("threshold_exceeded must be a boolean.")


def _threshold_number(threshold, maximum=None):
    try:
        value = Decimal(str(threshold["value"]))
    except (KeyError, InvalidOperation) as exc:
        raise QualityResultError("The published row threshold must be a number.") from exc
    if not value.is_finite() or value < 0 or (maximum is not None and value > maximum):
        raise QualityResultError("The published row threshold is outside its allowed range.")
    return value


def _row_is_blocking(severity, policy, threshold, row):
    failed = row["records_failed"]
    supplied = row.get("threshold_exceeded")
    if failed == 0:
        blocking = False
    elif severity in ("Critical", "Medium"):
        blocking = severity == "Critical"
    elif policy is not None:
        blocking = policy
    else:
        if not isinstance(threshold, dict):
            raise QualityResultError("The published rule has an invalid threshold definition.")
        kind, operator = threshold.get("type"), threshold.get("operator")
        if (kind, operator) == ("failed_records", "eq"):
            blocking = failed != _threshold_number(threshold)
        elif (kind, operator) == ("failure_rate", "lte"):
            blocking = failed > row["records_evaluated"] * _threshold_number(threshold, maximum=1)
        elif kind == "warning":
            blocking = False
        elif kind not in ("absolute_difference", "dynamic", "schedule", "referenced_control"):
            raise QualityResultError("The published threshold has an unsupported type or operator.")
        elif supplied is not None:
            return supplied
        else:
            raise QualityResultError("This failed rule requires an evaluator threshold outcome.")
    if supplied is not None and supplied != blocking:
        raise QualityResultError("The supplied threshold outcome conflicts with the rule policy.")
    return blocking


def load_dq_results(conn, pipeline_run_id, run_date, results):
    if not conn.autocommit:
        raise ValueError("Use an autocommit connection.")
    if type(run_date) is not date:
        raise QualityResultError("The quality run date must be a date.")
    pipeline_run_id = UUID(str(pipeline_run_id))
    _validate_batch(results)
    inserted = 0
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 24))", (str(pipeline_run_id),))
        run = conn.execute("""
            SELECT dataset_code, source_extract_date FROM audit.pipeline_run
            WHERE pipeline_run_id = %s AND status IN ('SUCCEEDED', 'FAILED')
        """, (pipeline_run_id,)).fetchone()
        if run is None:
            raise QualityResultError("Expected a completed original pipeline run.")
        dataset, extract_date = run
        if run_date < extract_date:
            raise QualityResultError("The quality run date precedes the source extract date.")
        day = conn.execute("SELECT date_key FROM dw.dim_date WHERE full_date = %s", (run_date,)).fetchone()
        if day is None:
            raise QualityResultError("The quality run date is outside the date dimension.")
        date_key, = day
        if conn.execute("""
            SELECT 1 FROM dw.fact_data_quality_result
            WHERE pipeline_run_id = %s AND run_date_key <> %s LIMIT 1
        """, (pipeline_run_id, date_key)).fetchone():
            raise QualityResultError("The quality run date differs from the published run date.")
        for row in results:
            code, version = row["rule_code"], row["rule_version"]
            rule = conn.execute("""
                SELECT dq_rule_key, severity, severity_weight, is_blocking, threshold_definition, target_dataset
                FROM dw.dim_dq_rule WHERE rule_code = %s AND rule_version = %s
            """, (code, version)).fetchone()
            if rule is None:
                raise QualityResultError("Expected a published quality rule version.")
            rule_key, severity, weight, policy, threshold, target = rule
            if ((target.startswith("src_") and target != dataset)
                    or (target == "external_indicator_sources" and dataset not in EXTERNAL_DATASETS)):
                raise QualityResultError("The quality rule does not apply to the pipeline dataset.")
            evaluated, failed = row["records_evaluated"], row["records_failed"]
            blocking = _row_is_blocking(severity, policy, threshold, row)
            identity = (pipeline_run_id, dataset, code)
            known = conn.execute("""
                SELECT dq_rule_key, run_date_key, records_evaluated, records_failed,
                       severity_weight, is_blocking_failure
                FROM dw.fact_data_quality_result WHERE (pipeline_run_id, dataset_code, rule_code) = (%s, %s, %s)
            """, identity).fetchone()
            values = (rule_key, date_key, evaluated, failed, weight, blocking)
            if known is not None:
                if known != values:
                    raise QualityResultError("A published result differs from the supplied evaluation.")
                continue
            evidence = conn.execute("""
                SELECT s.snapshot_id, count(q.record_no)
                FROM raw.snapshot s
                JOIN audit.quarantine_record q ON q.snapshot_id = s.snapshot_id
                WHERE s.pipeline_run_id = %s AND %s = ANY(q.failed_rule_codes)
                GROUP BY s.snapshot_id
            """, (pipeline_run_id, code)).fetchone()
            if evidence and evidence[1] > failed:
                raise QualityResultError("The reported failures are fewer than the matching quarantine records.")
            conn.execute("""
                INSERT INTO dw.fact_data_quality_result
                    (pipeline_run_id, dataset_code, rule_code, dq_rule_key, run_date_key, records_evaluated,
                     records_failed, severity_weight, is_blocking_failure, quarantine_snapshot_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (*identity, *values, evidence[0] if evidence else None))
            inserted += 1
    return {"status": "PUBLISHED" if inserted else "REPLAYED", "matched": len(results), "inserted": inserted}
