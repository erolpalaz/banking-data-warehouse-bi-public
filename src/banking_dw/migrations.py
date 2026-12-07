"""Checksum-guarded, transactional migrations; connection must be autocommit."""

import hashlib
from pathlib import Path


def migrate(conn, directory: Path) -> list[str]:
    if not conn.autocommit:
        raise ValueError("Use an autocommit connection.")
    files = sorted(directory.glob("[0-9][0-9][0-9]_*.sql"))
    if not files:
        raise ValueError("No migration files found.")
    applied = []
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(610201)")
        conn.execute("CREATE SCHEMA IF NOT EXISTS audit")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit.schema_migration (
                name text PRIMARY KEY,
                sha256 text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
            )
        """)
        for path in files:
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            existing = conn.execute(
                "SELECT sha256 FROM audit.schema_migration WHERE name=%s",
                (path.name,),
            ).fetchone()
            if existing:
                if existing[0] != digest:
                    raise ValueError(f"Applied migration changed: {path.name}")
                continue
            conn.execute(content.decode("utf-8"), prepare=False)
            conn.execute(
                "INSERT INTO audit.schema_migration(name,sha256) VALUES (%s,%s)",
                (path.name, digest),
            )
            applied.append(path.name)
    return applied
