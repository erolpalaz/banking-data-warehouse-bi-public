"""Keep PROJECT_STATUS.md and README.md top status summaries synced with repo artifacts."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.validate_week01_contracts import read_yaml

STATUS_YAML = Path("metadata/project_status.yml")
START_MARKER = "<!-- status-sync:start -->"
END_MARKER = "<!-- status-sync:end -->"
MIGRATION_RE = re.compile(r"^(\d+)_.*\.sql$")


def _collect_live_artifacts(root: Path) -> dict[str, object]:
    migrations_dir = root / "sql/migrations"
    migrations: list[tuple[int, str]] = []
    if migrations_dir.is_dir():
        for path in migrations_dir.glob("*.sql"):
            match = MIGRATION_RE.match(path.name)
            if match:
                migrations.append((int(match.group(1)), path.name))
    migrations.sort(key=lambda item: (item[0], item[1]))
    latest_migration = migrations[-1][1] if migrations else ""

    dbt_models_dir = root / "dbt/models"
    dbt_models = sorted(p.name for p in dbt_models_dir.rglob("*.sql")) if dbt_models_dir.is_dir() else []

    dbt_tests_dir = root / "dbt/tests"
    dbt_tests = sorted(p.name for p in dbt_tests_dir.rglob("*.sql")) if dbt_tests_dir.is_dir() else []

    return {
        "migration_count": len(migrations),
        "latest_migration": latest_migration,
        "dbt_model_count": len(dbt_models),
        "dbt_singular_test_count": len(dbt_tests),
    }


def validate_status_metadata(root: Path) -> tuple[dict | None, dict[str, object], list[str]]:
    live = _collect_live_artifacts(root)
    yaml_path = root / STATUS_YAML
    if not yaml_path.is_file():
        return None, live, [f"Missing status source of truth: {STATUS_YAML}"]

    status = read_yaml(yaml_path)
    errors: list[str] = []
    if not isinstance(status, dict):
        return None, live, [f"{STATUS_YAML}: root document must be a YAML mapping"]

    for field in (
        "updated_at",
        "stage_tr",
        "stage_en",
        "latest_migration",
        "summary_tr",
        "summary_en",
        "next_step_tr",
        "next_step_en",
    ):
        value = status.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{STATUS_YAML}: required non-empty string field missing: {field}")

    verification = status.get("verification")
    if not isinstance(verification, dict):
        errors.append(f"{STATUS_YAML}: required mapping missing: verification")
    else:
        for field in ("recorded_date", "recorded_migration", "rehearsal_181d_note_tr", "rehearsal_181d_note_en"):
            value = verification.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{STATUS_YAML}: verification.{field} must be a non-empty string")
        for field in ("integration_passed", "integration_skipped", "dbt_models_built", "dbt_data_tests_passed"):
            value = verification.get(field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                errors.append(f"{STATUS_YAML}: verification.{field} must be a non-negative integer")

    if status.get("latest_migration") != live["latest_migration"]:
        errors.append(
            f"{STATUS_YAML}: latest_migration is {status.get('latest_migration')!r}, "
            f"but sql/migrations/ ends at {live['latest_migration']!r}. "
            "Update metadata/project_status.yml and run `python scripts/sync_status_docs.py`."
        )
    if status.get("dbt_model_count") != live["dbt_model_count"]:
        errors.append(
            f"{STATUS_YAML}: dbt_model_count is {status.get('dbt_model_count')!r}, "
            f"but dbt/models/ contains {live['dbt_model_count']} SQL models. "
            "Update metadata/project_status.yml and run `python scripts/sync_status_docs.py`."
        )
    if status.get("dbt_singular_test_count") != live["dbt_singular_test_count"]:
        errors.append(
            f"{STATUS_YAML}: dbt_singular_test_count is {status.get('dbt_singular_test_count')!r}, "
            f"but dbt/tests/ contains {live['dbt_singular_test_count']} singular SQL tests. "
            "Update metadata/project_status.yml and run `python scripts/sync_status_docs.py`."
        )
    return status, live, errors


def render_project_status_block(status: dict, live: dict[str, object]) -> str:
    v = status["verification"]
    lines = [
        START_MARKER,
        f"**{status['stage_tr']}** *(Güncelleme: {status['updated_at']} · Son migrasyon: `{live['latest_migration']}`, toplam {live['migration_count']} migrasyon, {live['dbt_model_count']} dbt modeli, {live['dbt_singular_test_count']} tekil dbt testi.)*",
        "",
        status["summary_tr"].strip(),
        "",
        f"- **Son kaydedilen doğrulama ({v['recorded_date']}, `{v['recorded_migration']}`):** İzole `postgres-test:55432` üzerinde tam entegrasyon paketi **{v['integration_passed']}/{v['integration_passed']}** (`{v['integration_skipped']}` atlama), dbt build **{v['dbt_models_built']} görünüm** ve **{v['dbt_data_tests_passed']}/{v['dbt_data_tests_passed']} veri testi** geçti.",
        f"- **181 günlük prova kaydı:** {v['rehearsal_181d_note_tr'].strip()}",
        f"- **Sıradaki adım:** {status['next_step_tr'].strip()}",
        END_MARKER,
    ]
    return "\n".join(lines)


def render_readme_status_block(status: dict, live: dict[str, object]) -> str:
    v = status["verification"]
    lines = [
        START_MARKER,
        f"**{status['stage_en']}** *(Updated: {status['updated_at']} · Latest migration: `{live['latest_migration']}`, {live['migration_count']} SQL migrations, {live['dbt_model_count']} dbt models, {live['dbt_singular_test_count']} singular dbt tests.)*",
        "",
        status["summary_en"].strip(),
        "",
        f"- **Last recorded verification ({v['recorded_date']}, `{v['recorded_migration']}`):** Against isolated `postgres-test` on port `55432`, the full integration suite passed **{v['integration_passed']}/{v['integration_passed']}** (`{v['integration_skipped']}` skipped) and dbt built **{v['dbt_models_built']} views** with **{v['dbt_data_tests_passed']}/{v['dbt_data_tests_passed']} data tests** passing.",
        "- **Quick verification.** Run `python scripts/verify_dw_gate.py --quick` (runs Week 1 contract checks, offline unit tests including status-doc drift checks, and isolated PostgreSQL integration tests when `postgres-test:55432` is reachable).",
        f"- **Full rehearsal (historical evidence).** Run `python scripts/verify_dw_gate.py --full-rehearsal`. {v['rehearsal_181d_note_en'].strip()}",
        f"- **Next step:** {status['next_step_en'].strip()}",
        END_MARKER,
    ]
    return "\n".join(lines)


def _extract_block(text: str, rel_path: str) -> tuple[int, int] | str:
    start_count = text.count(START_MARKER)
    end_count = text.count(END_MARKER)
    if start_count != 1 or end_count != 1:
        return (
            f"{rel_path}: expected exactly one `{START_MARKER}` and one `{END_MARKER}` marker "
            f"(found start={start_count}, end={end_count})."
        )
    start = text.index(START_MARKER)
    end = text.index(END_MARKER) + len(END_MARKER)
    if end <= start:
        return f"{rel_path}: `{END_MARKER}` appears before `{START_MARKER}`."
    return start, end


def _target_specs(status: dict, live: dict[str, object]) -> list[tuple[str, str]]:
    return [
        ("PROJECT_STATUS.md", render_project_status_block(status, live)),
        ("README.md", render_readme_status_block(status, live)),
    ]


def check_docs(root: Path) -> list[str]:
    status, live, errors = validate_status_metadata(root)
    if errors or status is None:
        return errors

    for rel_path, expected in _target_specs(status, live):
        path = root / rel_path
        if not path.is_file():
            errors.append(f"Missing target documentation file: {rel_path}")
            continue
        raw = path.read_text(encoding="utf-8")
        normalized = raw.replace("\r\n", "\n")
        span = _extract_block(normalized, rel_path)
        if isinstance(span, str):
            errors.append(span)
            continue
        actual = normalized[span[0] : span[1]]
        if actual != expected:
            errors.append(
                f"{rel_path}: status block is out of sync with {STATUS_YAML}. "
                "Run `python scripts/sync_status_docs.py`."
            )
    return errors


def sync_docs(root: Path) -> list[Path]:
    status, live, errors = validate_status_metadata(root)
    if errors or status is None:
        raise ValueError("\n".join(errors))

    changed: list[Path] = []
    for rel_path, expected in _target_specs(status, live):
        path = root / rel_path
        raw_bytes = path.read_bytes()
        newline = "\r\n" if b"\r\n" in raw_bytes else "\n"
        text = raw_bytes.decode("utf-8").replace("\r\n", "\n")
        span = _extract_block(text, rel_path)
        if isinstance(span, str):
            raise ValueError(span)
        updated = text[: span[0]] + expected + text[span[1] :]
        if updated != text:
            path.write_bytes(updated.replace("\n", newline).encode("utf-8"))
            changed.append(path)
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true", help="Fail if docs or status metadata drifted.")
    args = parser.parse_args(argv)

    if args.check:
        errors = check_docs(args.root)
        if errors:
            for error in errors:
                print(f"FAIL: {error}", file=sys.stderr)
            return 1
        print("PASS: PROJECT_STATUS.md and README.md status blocks match metadata/project_status.yml and live artifacts.")
        return 0

    try:
        changed = sync_docs(args.root)
    except ValueError as exc:
        print(f"FAIL:\n{exc}", file=sys.stderr)
        return 1

    if changed:
        names = ", ".join(p.relative_to(args.root).as_posix() for p in changed)
        print(f"UPDATED: {names}")
    else:
        print("UNCHANGED: status blocks already in sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
