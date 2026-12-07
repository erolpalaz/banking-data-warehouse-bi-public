"""WF-1: verify the isolated test warehouse and replay a synthetic rehearsal."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import psycopg
import yaml
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from banking_dw.account import load_account
from banking_dw.catalogue import load_catalogue
from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.customer import load_customer
from banking_dw.dq_rule import load_dq_rules
from banking_dw.loan import load_loan
from banking_dw.rehearsal import rehearse


ROOT = Path(__file__).resolve().parents[1]
METADATA = ROOT / "metadata"


class GateError(RuntimeError):
    """Gate diagnostics safe to include in the report."""


def test_session():
    dsn = test_connection_info(ROOT)
    if conninfo_to_dict(dsn)["port"] != "55432":
        raise GateError("WF-1 requires postgres-test on port 55432")
    cluster = test_cluster_id(ROOT)
    conn = psycopg.connect(dsn, autocommit=True)
    try:
        verify_test_connection(conn, cluster)
    except Exception:
        conn.close()
        raise
    return conn


def quick():
    try:
        with test_session():
            print("Verified postgres-test:55432 / banking_dw_test / banking_test", flush=True)
        verified = True
    except (OSError, ValueError, GateError, subprocess.SubprocessError, psycopg.Error) as exc:
        print(f"Test target verification failed ({type(exc).__name__}). Integration tests were NOT run.",
              file=sys.stderr, flush=True)
        verified = False
    checks = [["scripts/validate_week01_contracts.py"], ["scripts/run_tests.py"]]
    if verified:
        checks.append(["scripts/run_tests.py", "--integration"])
    passed = verified
    for args in checks:
        print("Running", *args, flush=True)
        result = subprocess.run([sys.executable, *args], cwd=ROOT)
        if result.returncode:
            passed = False
    return 0 if passed else 1


def scenario(output, max_days):
    config = METADATA / "synthetic_scenarios.yml"
    doc = yaml.safe_load(config.read_text(encoding="utf-8"))
    repro = doc["reproducibility"]
    start = repro["business_date_start"]
    days = (repro["business_date_end"] - start).days + 1
    if max_days is not None:
        if not 1 <= max_days <= days:
            raise GateError(f"--max-days must be between 1 and {days}")
        days = max_days
        repro["business_date_end"] = start + timedelta(days=days - 1)
        config = output / "scenario.yml"
        config.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return config, [(start + timedelta(days=i)).isoformat() for i in range(days)]


def snapshot_index(journal, expected_count):
    snapshots = {}
    with journal.open(encoding="utf-8") as stream:
        for line in stream:
            entry = json.loads(line)
            key = entry["file"]
            if key in snapshots:
                raise GateError(f"Duplicate journal entry: {key}")
            snapshots[key] = UUID(entry["snapshot_id"])
    if len(snapshots) != expected_count:
        raise GateError("Journal count differs from the audited rehearsal")
    return snapshots


def dimension_loads(snapshots, dates):
    def snapshot(day, kind):
        return snapshots[f"{day}/src_{kind}.jsonl"]

    first = dates[0]
    yield "currency", first, load_currency, (snapshot(first, "currency"), METADATA)
    for kind in ("channel", "transaction_type", "product", "branch"):
        yield kind, first, load_catalogue, (snapshot(first, kind), METADATA, kind)
    for kind, companion, loader in (
        ("customer", "customer_segment_history", load_customer),
        ("account", "account_branch_history", load_account),
        ("loan", "loan_status_event", load_loan),
    ):
        for day in dates:
            yield kind, day, loader, (snapshot(day, kind), snapshot(day, companion))
    yield "dq_rule", None, load_dq_rules, (METADATA / "data_quality_rules.yml",)


def load_dimensions(conn, snapshots, dates, results, replay):
    for kind, day, loader, args in dimension_loads(snapshots, dates):
        try:
            result = loader(conn, *args)
        except Exception as exc:
            raise GateError(f"{kind} {day or ''} load failed ({type(exc).__name__})") from exc
        counts = results.setdefault(kind, dict(loads=0, matched=0, inserted=0))
        counts["loads"] += 1
        counts["matched"] += result["matched"]
        counts["inserted"] += result["inserted"]
        if replay and (result["inserted"] != 0 or result.get("closed", 0) != 0
                       or (kind != "dq_rule" and result["status"] != "REPLAYED")):
            raise GateError(f"Dimension replay changed history: {kind} {day or ''}")


def as_of_checks(conn, source, results):
    paths = sorted((ROOT / "sql/examples").glob("*_as_of.sql"))
    if not paths:
        raise GateError("No as-of SQL examples found")
    for path in paths:
        query = path.read_text(encoding="utf-8").replace(":'fixture_source'", "%s")
        with conn.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(query, (source,)).fetchall()
        if not rows:
            raise GateError(f"No observation groups: {path.name}")
        count = next(name for name in ("observations", "daily_rows", "events") if name in rows[0])
        metrics = ["missing", "ambiguous", *(key for key in (
            "inconsistent", "wrong_domain", "assignment_errors", "version_errors") if key in rows[0])]
        totals = {key: sum(row[key] for row in rows) for key in metrics}
        observed = sum(row[count] for row in rows)
        results[path.name] = dict(observations=observed, **totals)
    if any(not row["observations"] or any(value for key, value in row.items() if key != "observations")
           for row in results.values()):
        raise GateError("As-of coverage failed; see per-query counts")


def full_rehearsal(max_days):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "data/generated" / f"gate-{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    report = dict(synthetic=True, status="FAILED", phase="scenario", passes={}, as_of={})
    try:
        config, dates = scenario(output, max_days)
        report.update(days=len(dates), start=dates[0], end=dates[-1])
        report["phase"] = "verify postgres-test"
        with test_session() as conn:
            first_snapshots = None
            for mode in ("first", "replay"):
                report["phase"] = f"{mode}/rehearse-week02"
                folder = output / mode
                raw = rehearse(ROOT, folder, config)
                run = report["passes"][mode] = dict(rehearsal=f"{mode}/report.json", totals=raw["totals"],
                                                    dimensions={})
                snapshots = snapshot_index(folder / "attempts.jsonl", raw["audited_attempts"])
                if mode == "first":
                    report["source"] = raw["source"]
                    first_snapshots = snapshots
                elif (raw["source"] != report["source"] or snapshots != first_snapshots
                      or raw["totals"]["inserted"] != 0
                      or raw["raw_status"] != {"REPLAYED": len(snapshots)}
                      or raw["stage_status"] != {"REPLAYED": len(snapshots)}):
                    raise GateError("Raw/staging replay differs from the first pass")
                report["phase"] = f"{mode}/dimensions"
                load_dimensions(conn, snapshots, dates, run["dimensions"], mode == "replay")
            report["phase"] = "as-of"
            as_of_checks(conn, report["source"], report["as_of"])
        report.update(status="SUCCEEDED", phase="complete")
    except Exception as exc:
        report["error"] = str(exc) if isinstance(exc, GateError) else type(exc).__name__
    pending = output / "report.pending"
    pending.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    pending.rename(output / "report.json")
    print(f"{report['status']} ({report['phase']}) {output / 'report.json'}")
    if "error" in report:
        print(report["error"], file=sys.stderr)
    return 0 if report["status"] == "SUCCEEDED" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--quick", action="store_true")
    modes.add_argument("--full-rehearsal", action="store_true")
    parser.add_argument("--max-days", type=int, help="Limit the synthetic scenario calendar (default: all days)")
    args = parser.parse_args()
    if args.max_days is not None and (args.quick or args.max_days < 1):
        parser.error("--max-days requires --full-rehearsal and a positive integer")
    return quick() if args.quick else full_rehearsal(args.max_days)


if __name__ == "__main__":
    raise SystemExit(main())
