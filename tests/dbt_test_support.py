import subprocess
import sys
from pathlib import Path
from threading import Lock


ROOT = Path(__file__).resolve().parents[1]
_build_lock = Lock()
_build_result = None


def ensure_dbt_built() -> None:
    """Run the full test-target build once and share its outcome across KPI tests."""
    global _build_result
    with _build_lock:
        if _build_result is None:
            _build_result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/build_dbt.py"), "--test-db"],
                cwd=ROOT,
            )
        _build_result.check_returncode()
