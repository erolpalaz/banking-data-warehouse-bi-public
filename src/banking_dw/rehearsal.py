"""Reproduce the Week 2 synthetic sources and reconcile a test-only raw/staging load."""

import hashlib
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from uuid import UUID

import psycopg

from .config import test_cluster_id, test_connection_info, verify_test_connection
from .day03_contract import CATALOGS, LendingSettings, ParentFixture
from .ingestion import ingest_snapshot
from .lending_validation import validate_day03
from .migrations import migrate
from .staging import stage_with_contracts, staging_contracts
from .synthetic import generate_day02
from .synthetic_lending import generate_day03


def fixture_inventory(output, cfg, metadata):
    base, lending = output / "day02", output / "day03"
    contracts = metadata / "source_contracts.yml"
    generate_day02(base, cfg.cohort)
    parent = ParentFixture.load(base, cfg, contracts)
    generate_day03(lending, cfg, parent)
    validate_day03(lending, cfg, parent, contracts)

    # Only the two extended Day 3 catalogues may replace a Day 2 source/date.
    inventory = {}
    allowed_overlap = {f"{cfg.cohort.start}/{name}.jsonl" for name in CATALOGS}
    for folder in (base, lending):
        manifest = (folder / "manifest.json").read_bytes()
        entries = json.loads(manifest)["files"]
        if folder == lending and inventory.keys() & entries.keys() != allowed_overlap:
            raise ValueError("Unexpected catalogue overlap")
        inventory.update({key: (folder / key, entry) for key, entry in entries.items()})
    # The child manifest also contains the validated parent manifest digest.
    return inventory, hashlib.sha256(manifest).hexdigest()


def audit_attempts(conn, source, expected):
    """Match this invocation's attempt IDs to persisted raw and staging evidence."""
    records = conn.execute("""
        SELECT a.pipeline_run_id, s.snapshot_id, a.dataset_code, a.source_extract_date, s.source_sha256,
               a.status, a.rows_loaded, s.row_count, g.raw_count, g.accepted_count, g.quarantined_count
        FROM audit.pipeline_run a
        JOIN raw.snapshot s USING (source_system, dataset_code, source_extract_date, revision)
        JOIN audit.staging_run g USING (snapshot_id)
        WHERE a.source_system=%s AND a.pipeline_run_id=ANY(%s) AND a.completed_at IS NOT NULL
    """, (source, list(expected))).fetchall()
    observed = {row[0]: row[1:] for row in records}
    if observed != expected:
        raise RuntimeError("Persisted load audit differs from the selected manifest files")
    stored = conn.execute("SELECT count(*) FROM raw.snapshot WHERE source_system=%s", (source,)).fetchone()[0]
    if stored != len(expected):
        raise RuntimeError("Unexpected snapshot inventory for this fixture")


def load_inventory(connections, source, inventory, metadata, journal):
    schemas, severity = staging_contracts(metadata)
    allowed = set(schemas)
    raw_status, stage_status = Counter(), Counter()
    by_dataset, attempts = defaultdict(Counter), {}

    def load_one(conn, key):
        path, entry = inventory[key]
        dataset, day = path.stem, date.fromisoformat(path.parent.name)
        content = path.read_bytes()
        if len(content) != entry["bytes"] or hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError(f"Manifest mismatch before ingest: {key}")
        loaded = ingest_snapshot(conn, source=source, dataset=dataset, extract_date=day, revision=1,
                                 content=content, allowed_datasets=allowed)
        staged = stage_with_contracts(conn, loaded["snapshot_id"], schemas, severity)
        return key, loaded, staged

    def record(key, loaded, staged):
        path, entry = inventory[key]
        dataset, day = path.stem, date.fromisoformat(path.parent.name)
        journal.write(json.dumps(dict(file=key, **loaded, staging=staged)) + "\n")
        if staged["raw"] != entry["rows"] or staged["accepted"] != entry["rows"] or staged["quarantined"]:
            raise RuntimeError(f"Healthy fixture staging reconciliation failed: {key}")
        new_rows = entry["rows"] if loaded["status"] == "SUCCEEDED" else 0
        if loaded["rows_loaded"] != new_rows:
            raise RuntimeError(f"Ingestion count mismatch: {key}")
        attempts[UUID(loaded["pipeline_run_id"])] = (
            UUID(loaded["snapshot_id"]), dataset, day, entry["sha256"], loaded["status"], new_rows,
            entry["rows"], staged["raw"], staged["accepted"], staged["quarantined"])
        raw_status[loaded["status"]] += 1
        stage_status[staged["status"]] += 1
        by_dataset[dataset].update(files=1, raw=staged["raw"], accepted=staged["accepted"],
                                   quarantined=staged["quarantined"], inserted=new_rows, bytes=entry["bytes"])

    # Each slot has a verified session of its own. Only the caller writes the audit journal.
    keys = sorted(inventory)
    with ThreadPoolExecutor(max_workers=len(connections)) as executor:
        for start in range(0, len(keys), len(connections)):
            batch = keys[start:start + len(connections)]
            for result in executor.map(load_one, connections, batch):
                record(*result)
    if len(attempts) != len(inventory):
        raise RuntimeError("Missing or repeated pipeline attempt")
    audit_attempts(connections[0], source, attempts)
    totals = Counter()
    for counts in by_dataset.values():
        totals.update(counts)
    return dict(totals=dict(totals), raw_status=dict(raw_status), stage_status=dict(stage_status),
                datasets=dict(by_dataset), audited_attempts=len(attempts))


def rehearse(root: Path, output: Path, config: Path):
    started = time.monotonic()
    output = output.resolve()
    generated = (root / "data/generated").resolve()
    if generated not in output.parents or any((p / name).is_file() for p in output.parents
                                              for name in ("manifest.json", "report.json")):
        raise ValueError("Choose a new rehearsal directory below data/generated outside an existing fixture")
    if output.exists():
        raise FileExistsError("Rehearsal output already exists")
    cfg = LendingSettings.load(config)
    metadata = root / "metadata"
    cluster = test_cluster_id(root)
    dsn = test_connection_info(root)
    with ExitStack() as sessions:
        connections = []
        for _ in range(4):
            conn = sessions.enter_context(psycopg.connect(dsn, autocommit=True))
            verify_test_connection(conn, cluster)
            connections.append(conn)
        output.mkdir(parents=True, exist_ok=False)
        inventory, digest = fixture_inventory(output, cfg, metadata)
        source = "SYN-WEEK02-" + digest
        applied = migrate(connections[0], root / "sql/migrations")
        with (output / "attempts.jsonl").open("x", encoding="utf-8", buffering=1) as journal:
            result = load_inventory(connections, source, inventory, metadata, journal)
    report = dict(status="SUCCEEDED", synthetic=True, source=source, day03_manifest_sha256=digest,
                  settings=cfg.manifest_settings(), applied_migrations=applied,
                  duration_seconds=round(time.monotonic() - started, 3), **result)
    pending = output / "report.pending"
    pending.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    pending.rename(output / "report.json")
    return report
