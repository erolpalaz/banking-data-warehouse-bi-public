import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import check_migration_bytes as check


class PublishedMigrationTest(unittest.TestCase):
    def test_source_sql_matches_published_content(self):
        files = json.loads(check.MANIFEST.read_text(encoding="utf-8"))["files"]
        issues = check.compare(check.ROOT / "sql/migrations", files)
        # Private and published checkouts have different historical EOL conventions.
        for kind in ("missing", "extra", "content"):
            self.assertEqual(issues[kind], [], kind)


class MigrationBytesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.root = self.repo / "sql/migrations"
        self.root.mkdir(parents=True)
        self.sql = self.root / "001_case.sql"
        data = b"SELECT 1;\r\nSELECT 2;\n"
        self.sql.write_bytes(data)
        manifest = self.root / "manifest.json"
        hashes = {"sha256": hashlib.sha256(data).hexdigest(),
                  "lf_sha256": hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()}
        manifest.write_text(json.dumps({"commit": "fixture", "files": {self.sql.name: hashes}}))
        self.enterContext(patch.object(check, "MANIFEST", manifest))

    def run_check(self, code, *options):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(check.main([str(self.root), *options]), code)
        return out.getvalue()

    def test_index_detects_normalization_before_checkout(self):
        def git(*args):
            subprocess.run(["git", "-C", str(self.root), "-c", "core.safecrlf=false",
                            *args], check=True)

        git("init", "-q", str(self.repo))
        attributes = self.repo / ".gitattributes"
        attributes.write_bytes(b"*.sql text eol=lf\n")
        git("add", "001_case.sql")
        self.assertIn("exact=1", self.run_check(0))
        self.assertIn("line_endings=1", self.run_check(1, "--index"))
        attributes.write_bytes(b"*.sql -text\n")
        git("add", "--renormalize", "001_case.sql")
        self.sql.write_bytes(b"other")
        self.assertIn("exact=1", self.run_check(0, "--index"))
        self.assertIn("content=1", self.run_check(1))

    def test_preserves_mixed_bytes_and_rejects_conversion(self):
        self.assertIn("exact=1", self.run_check(0))
        for ending in (b"\n", b"\r\n"):
            data = ending.join([b"SELECT 1;", b"SELECT 2;", b""])
            self.sql.write_bytes(data)
            self.assertIn("line_endings: 001_case.sql", self.run_check(1))
            self.assertEqual(self.sql.read_bytes(), data)

    def test_content_change_including_final_newline(self):
        for data in (b"SELECT 1;\nSELECT 2;", b"SELECT 9;\nSELECT 2;\n"):
            self.sql.write_bytes(data)
            self.assertIn("content: 001_case.sql", self.run_check(1))

    def test_rename_reports_both_names(self):
        self.sql.rename(self.root / "002_other.sql")
        (self.root / "48_typo.SQL").write_bytes(b"SELECT 3;")
        output = self.run_check(1)
        self.assertIn("missing: 001_case.sql", output)
        self.assertIn("extra: 002_other.sql", output)
        self.assertIn("extra: 48_typo.SQL", output)
        self.assertIn("extra=2", output)
