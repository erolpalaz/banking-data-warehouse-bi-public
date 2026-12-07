import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

import yaml

from banking_dw.day02_contract import Settings
from banking_dw.synthetic import generate_day02
from banking_dw.synthetic_validation import validate_day02


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "metadata/source_contracts.yml"
SCENARIOS = ROOT / "metadata/synthetic_scenarios.yml"
SMALL = replace(Settings.load(SCENARIOS), customers=5, accounts=9, end=date(2025, 1, 7))


class SyntheticDay02Test(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "first"
        generate_day02(self.output, SMALL)

    def validate(self):
        return validate_day02(self.output, SMALL, CONTRACT)

    def path(self, day, source):
        return self.output / f"2025-01-{day:02d}" / f"src_{source}.jsonl"

    def edit(self, day, source, mutation):
        path = self.path(day, source)
        rows = [json.loads(line) for line in path.read_bytes().splitlines()]
        mutation(rows)
        data = b"".join((json.dumps(row) + "\n").encode() for row in rows)
        path.write_bytes(data)
        # Keep transport evidence correct so rejection must come from a business rule.
        manifest_path = self.output / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["files"][path.relative_to(self.output).as_posix()] = {
            "rows": len(rows), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    def test_same_config_same_bytes(self):
        other = self.root / "second"
        generate_day02(other, SMALL)
        def files(folder):
            return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        self.assertEqual(files(self.output), files(other))

    def test_different_seed_changes_source_bytes(self):
        other = self.root / "second"
        generate_day02(other, replace(SMALL, seed=SMALL.seed + 1))
        path = self.path(7, "account")
        self.assertNotEqual(path.read_bytes(), (other / path.relative_to(self.output)).read_bytes())

    def test_healthy_snapshots(self):
        result = self.validate()
        self.assertEqual(result["files"], 7 * 4 + 5)
        first = json.loads(self.path(1, "account").read_bytes().splitlines()[0])
        last = json.loads(self.path(7, "account").read_bytes().splitlines()[0])
        self.assertIsNone(first["closed_at"])
        self.assertEqual(last["account_status"], "CLOSED")
        for source, owner, field in (("customer_segment_history", "customer_id", "segment_code"),
                                     ("account_branch_history", "account_id", "branch_code")):
            rows = [json.loads(line) for line in self.path(7, source).read_bytes().splitlines()]
            periods = sorted((row for row in rows if row[owner] == rows[0][owner]),
                             key=lambda row: row["valid_from"])
            before, after = periods
            self.assertNotEqual(before[field], after[field])
            self.assertEqual(before["valid_to"], after["valid_from"])
            self.assertIsNone(json.loads(self.path(1, source).read_bytes().splitlines()[0])["valid_to"])

    def test_bad_reference(self):
        self.edit(1, "account", lambda rows: rows[0].update(product_code="UNKNOWN"))
        with self.assertRaisesRegex(ValueError, "unknown product reference"):
            self.validate()

    def test_duplicate_key(self):
        self.edit(2, "customer", lambda rows: rows.append(rows[0].copy()))
        with self.assertRaisesRegex(ValueError, "duplicate business key"):
            self.validate()

    def edit_first_segment_end(self, end):
        self.edit(7, "customer_segment_history", lambda rows: rows[0].update(valid_to=end))

    def test_overlap(self):
        self.edit_first_segment_end("2025-01-05")
        with self.assertRaisesRegex(ValueError, "overlap or gap"):
            self.validate()

    def test_gap(self):
        self.edit_first_segment_end("2025-01-03")
        with self.assertRaisesRegex(ValueError, "overlap or gap"):
            self.validate()

    def test_future_leak(self):
        self.edit(1, "account", lambda rows: rows[0].update(closed_at="2025-01-07"))
        with self.assertRaisesRegex(ValueError, "future date closed_at"):
            self.validate()

    def test_service_branch_coverage_ends_on_close(self):
        def extend_service(rows):
            periods = [r for r in rows if r["account_id"] == rows[0]["account_id"]]
            max(periods, key=lambda r: r["valid_from"])["valid_to"] = None
        self.edit(7, "account_branch_history", extend_service)
        with self.assertRaisesRegex(ValueError, "terminal gap account_id"):
            self.validate()

    def test_rewritten_segment(self):
        def rewrite(rows):
            rows[0]["segment_code"] = "MASS" if rows[0]["segment_code"] == "AFFLUENT" else "AFFLUENT"
        self.edit(2, "customer_segment_history", rewrite)
        with self.assertRaisesRegex(ValueError, "rewritten history"):
            self.validate()

    def test_opening_before_acquisition(self):
        self.edit(1, "account", lambda rows: rows[0].update(opened_at="2024-12-31"))
        with self.assertRaisesRegex(ValueError, "opening before acquisition"):
            self.validate()

    def test_required_field_type_and_enum(self):
        for mutation, message in [
            (lambda rows: rows[0].pop("currency_code"), "missing or unexpected field"),
            (lambda rows: rows[0].update(is_technical=1), "expected boolean"),
            (lambda rows: rows[0].update(account_status="PENDING"), "invalid enum"),
        ]:
            with self.subTest(message=message):
                self.output = self.root / message.replace(" ", "-")
                generate_day02(self.output, SMALL)
                self.edit(1, "account", mutation)
                with self.assertRaisesRegex(ValueError, message):
                    self.validate()

    def test_missing_file(self):
        self.path(1, "branch").unlink()
        with self.assertRaisesRegex(ValueError, "missing or unexpected file"):
            self.validate()

    def test_changed_file_with_same_size(self):
        path = self.path(1, "branch")
        path.write_bytes(path.read_bytes().replace(b"SYN-", b"BAD-"))
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.validate()

    def test_invalid_settings(self):
        for changes in ({"seed": True}, {"accounts": 0}, {"customers": 2.5},
                        {"end": date(2024, 1, 1)}, {"currencies": ("XYZ",)},
                        {"channels": ("ATM", "ATM")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(SMALL, **changes)

    def test_existing_output_preserved(self):
        contents = (self.output / "manifest.json").read_bytes()
        with self.assertRaises(FileExistsError):
            generate_day02(self.output, replace(SMALL, seed=3))
        self.assertEqual(contents, (self.output / "manifest.json").read_bytes())
        self.validate()

    def test_partial_write_has_no_success_manifest(self):
        other = self.root / "interrupted"
        with patch("banking_dw.synthetic.write_snapshot", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                generate_day02(other, SMALL)
        self.assertFalse((other / "manifest.json").exists())

    def test_cli_without_database_configuration(self):
        metadata = self.root / "metadata"
        metadata.mkdir()
        shutil.copyfile(CONTRACT, metadata / CONTRACT.name)
        config = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))
        config["baseline"].update(customers=2, accounts=3)
        config["reproducibility"]["business_date_end"] = SMALL.start
        (metadata / SCENARIOS.name).write_text(yaml.safe_dump(config), encoding="utf-8")
        output = self.root / "data/generated/cli"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("POSTGRES", "BANKING_", "PG"))}
        for command, flag in (("generate-day02", "--output"), ("validate-day02", "--input")):
            run = subprocess.run([sys.executable, "-m", "banking_dw.cli", "--root", str(self.root),
                                  command, flag, str(output)], cwd=self.root, env=env,
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout)["files"], 9)
