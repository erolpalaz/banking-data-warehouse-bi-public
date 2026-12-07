import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.sync_status_docs import END_MARKER, START_MARKER, check_docs, sync_docs

ROOT = Path(__file__).resolve().parents[1]


class StatusDocsSyncTest(unittest.TestCase):
    def test_repo_status_docs_are_in_sync(self):
        self.assertEqual(check_docs(ROOT), [])

    def test_new_migration_without_metadata_update_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._copy_minimal_repo(root)
            migrations = root / "sql/migrations"
            latest_number = max(int(path.stem.split("_", 1)[0]) for path in migrations.glob("[0-9]*_*.sql"))
            new_migration = migrations / f"{latest_number + 1:03d}_status_sync_test.sql"
            new_migration.write_text("-- dummy\n", encoding="utf-8")
            errors = check_docs(root)
            self.assertTrue(any("latest_migration" in err and new_migration.name in err for err in errors))

    def test_stale_readme_block_is_detected_and_repaired(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._copy_minimal_repo(root)
            readme = root / "README.md"
            readme.write_text(
                f"# Demo\n\n## Current status\n\n{START_MARKER}\nStale Week 3 text.\n{END_MARKER}\n",
                encoding="utf-8",
            )
            errors = check_docs(root)
            self.assertTrue(any("README.md" in err and "out of sync" in err for err in errors))
            changed = sync_docs(root)
            self.assertEqual([p.name for p in changed], ["README.md"])
            self.assertEqual(check_docs(root), [])

    def _copy_minimal_repo(self, dest: Path) -> None:
        (dest / "metadata").mkdir(parents=True)
        shutil.copy2(ROOT / "metadata/project_status.yml", dest / "metadata/project_status.yml")
        shutil.copy2(ROOT / "PROJECT_STATUS.md", dest / "PROJECT_STATUS.md")
        shutil.copy2(ROOT / "README.md", dest / "README.md")
        shutil.copytree(ROOT / "sql/migrations", dest / "sql/migrations")
        shutil.copytree(ROOT / "dbt/models", dest / "dbt/models")
        shutil.copytree(ROOT / "dbt/tests", dest / "dbt/tests")


if __name__ == "__main__":
    unittest.main()
