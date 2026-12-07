"""Run unit tests, or explicitly opt in to the isolated local PostgreSQL suite."""

import argparse
import os
import sys
import unittest
from pathlib import Path
from subprocess import SubprocessError

import psycopg

from banking_dw.config import test_cluster_id, test_connection_info, verify_test_connection


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--integration", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    if args.integration:
        try:
            dsn = test_connection_info(root)
            cluster = test_cluster_id(root)
            with psycopg.connect(dsn, autocommit=True) as conn:
                verify_test_connection(conn, cluster)
        except (OSError, SubprocessError, ValueError, psycopg.Error) as exc:
            print(f"Cannot verify postgres-test / banking_dw_test / banking_test ({type(exc).__name__}). "
                  "Integration tests were NOT run.")
            return 2
        os.environ["BANKING_TEST_DSN"] = dsn
        os.environ["BANKING_ALLOW_DB_TESTS"] = "1"
    else:
        # Default suite must never accidentally use inherited database credentials.
        os.environ.pop("BANKING_ALLOW_DB_TESTS", None)
        os.environ.pop("BANKING_TEST_DSN", None)
    suite = unittest.defaultTestLoader.discover(str(root / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or (args.integration and result.skipped):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
