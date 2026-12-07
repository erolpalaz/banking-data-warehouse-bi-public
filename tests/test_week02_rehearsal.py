import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

import yaml

from banking_dw import rehearsal


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "metadata/synthetic_scenarios.yml"


class RehearsalTest(unittest.TestCase):
    def test_refuses_wrong_database_role_or_cluster(self):
        conn = Mock()
        for target in (("banking_dw", "banking_test", "123"), ("banking_dw_test", "banking_dev", "123"),
                       ("banking_dw_test", "banking_test", "456")):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "differs"):
                conn.execute.return_value.fetchone.return_value = target
                rehearsal.verify_test_connection(conn, "123")

    def test_existing_output_and_fixture_subdirectories_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            existing = root / "data/generated/preserved"
            existing.mkdir(parents=True)
            marker = existing / "manifest.json"
            marker.write_bytes(b"untouched")
            for path, error in [(existing, FileExistsError), (existing / "child", ValueError),
                                (root / "outside", ValueError)]:
                with self.subTest(path=path), self.assertRaises(error):
                    rehearsal.rehearse(root, path, CONFIG)
            self.assertEqual(marker.read_bytes(), b"untouched")

    def test_changed_file_rejected_before_ingestion(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "2025-01-01" / "src_customer.jsonl"
            path.parent.mkdir()
            path.write_bytes(b"{}\n")
            inventory = {"2025-01-01/src_customer.jsonl": (path, {"bytes": 3, "sha256": "0" * 64})}
            with patch.object(rehearsal, "ingest_snapshot") as ingest, self.assertRaisesRegex(ValueError, "Manifest"):
                rehearsal.load_inventory([Mock()], "synthetic", inventory, ROOT / "metadata", Mock())
            ingest.assert_not_called()


@unittest.skipUnless(os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and os.environ.get("BANKING_TEST_DSN"),
                     "Dedicated PostgreSQL integration test opt-in is not configured")
class RehearsalIntegrationTest(unittest.TestCase):
    def test_interrupted_run_recovers_and_replays_without_new_rows(self):
        generated = ROOT / "data/generated"
        generated.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=generated) as directory:
            folder = Path(directory)
            cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
            cfg["baseline"].update(customers=2, accounts=3, loans=2, transactions=5)
            cfg["reproducibility"].update(random_seed=uuid4().int, business_date_end=date(2025, 1, 1))
            config = folder / "small.yml"
            config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
            with patch.object(rehearsal, "stage_with_contracts", side_effect=RuntimeError("interruption")):
                with self.assertRaisesRegex(RuntimeError, "interruption"):
                    rehearsal.rehearse(ROOT, folder / "partial", config)
            self.assertFalse((folder / "partial/report.json").exists())
            first = rehearsal.rehearse(ROOT, folder / "first", config)
            second = rehearsal.rehearse(ROOT, folder / "second", config)
            # Workers can commit raw input before the first staging exception reaches the caller.
            self.assertIn(first["raw_status"]["REPLAYED"], range(1, 5))
            self.assertEqual(sum(first["raw_status"].values()), 15)
            self.assertEqual(first["stage_status"], {"STAGED": 15})
            self.assertEqual(first["source"], second["source"])
            self.assertEqual(second["raw_status"], {"REPLAYED": 15})
            self.assertEqual(second["stage_status"], {"REPLAYED": 15})
            self.assertEqual(second["totals"]["inserted"], 0)
            self.assertEqual(second["totals"]["raw"], second["totals"]["accepted"])
            self.assertEqual(second["totals"]["quarantined"], 0)
            self.assertEqual(second["audited_attempts"], 15)
            self.assertEqual(json.loads((folder / "second/report.json").read_bytes()), second)
            files = [json.loads(line)["file"] for line in (folder / "second/attempts.jsonl").read_bytes().splitlines()]
            self.assertEqual(len(set(files)), 15)
            self.assertEqual(second["datasets"]["src_product"]["raw"], 3)
            self.assertEqual(second["datasets"]["src_transaction_type"]["raw"], 3)
