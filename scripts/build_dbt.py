"""Build synthetic reporting views on the verified Compose test cluster."""

import argparse
import os
import subprocess
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection


def build(root: Path) -> None:
    dsn = test_connection_info(root)
    settings = conninfo_to_dict(dsn)
    if settings["port"] != "55432":
        raise ValueError("dbt requires postgres-test on port 55432")
    cluster = test_cluster_id(root)
    with psycopg.connect(dsn) as conn:
        verify_test_connection(conn, cluster)
    environment = {
        **os.environ,
        "BANKING_DBT_CLUSTER": cluster,
        "BANKING_DBT_HOST": settings["host"],
        "BANKING_DBT_PORT": settings["port"],
        "BANKING_DBT_DATABASE": settings["dbname"],
        "BANKING_DBT_USER": settings["user"],
        "DBT_ENV_SECRET_BANKING_TEST_PASSWORD": settings["password"],
        "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
    }
    executable = root / "dbt" / ".venv" / ("Scripts/dbt.exe" if os.name == "nt" else "bin/dbt")
    subprocess.run(
        [str(executable), "build", "--project-dir", ".",
         "--profiles-dir", ".", "--target", "test"],
        cwd=root / "dbt", env=environment, check=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-db", action="store_true", required=True)
    parser.parse_args()
    build(Path(__file__).resolve().parents[1])
