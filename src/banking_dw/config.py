"""Environment-backed configuration. Never print connection strings."""

import os
import subprocess
from pathlib import Path

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo


def test_cluster_id(root: Path) -> str:
    command = ["docker", "compose", "--profile", "test", "exec", "-T", "postgres-test", "psql", "-XAt",
               "-U", "banking_test", "-d", "banking_dw_test", "-c", "SELECT system_identifier FROM pg_control_system()"]
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=30)
    cluster = result.stdout.strip()
    if result.returncode or not cluster.isdecimal():
        raise ValueError("Cannot identify the postgres-test Compose service")
    return cluster


def verify_test_connection(conn, cluster: str) -> None:
    target = conn.execute("SELECT current_database(), current_user, system_identifier::text "
                          "FROM pg_control_system()").fetchone()
    if target != ("banking_dw_test", "banking_test", cluster):
        raise ValueError("Database, role or cluster differs from postgres-test")


def test_connection_info(root: Path) -> str:
    load_dotenv(root / ".env", override=False)
    password = os.environ.get("POSTGRES_TEST_PASSWORD")
    if not password:
        raise ValueError("POSTGRES_TEST_PASSWORD is required")
    return make_conninfo(host="localhost", port=os.environ.get("POSTGRES_TEST_PORT", "55432"),
                         dbname="banking_dw_test", user="banking_test", password=password, connect_timeout=5)


def connection_info(root: Path) -> str:
    load_dotenv(root / ".env", override=False)
    password = os.environ.get("POSTGRES_PASSWORD", "")
    if not password or password == "change_me":
        raise ValueError("Set POSTGRES_PASSWORD in the environment or local .env.")
    port = int(os.environ.get("POSTGRES_PORT", "5432"))
    if not 1 <= port <= 65535:
        raise ValueError("POSTGRES_PORT must be between 1 and 65535.")
    return make_conninfo(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=port,
        dbname=os.environ.get("POSTGRES_DB", "banking_dw"),
        user=os.environ.get("POSTGRES_USER", "banking_dev"),
        password=password,
        connect_timeout=5,
        application_name="banking_dw",
    )
