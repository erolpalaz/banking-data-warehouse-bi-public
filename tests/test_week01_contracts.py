import tempfile
import unittest
from pathlib import Path

from scripts.validate_week01_contracts import read_yaml, validate


ROOT = Path(__file__).resolve().parents[1]


class ContractValidationTest(unittest.TestCase):
    def test_real_contracts_pass(self):
        self.assertEqual(validate(ROOT), [])

    def test_missing_source_field_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "metadata").mkdir()
            for name in (
                "source_contracts.yml",
                "source_to_target.yml",
                "synthetic_scenarios.yml",
                "data_quality_rules.yml",
                "dimensional_model.yml",
            ):
                content = (ROOT / "metadata" / name).read_text(encoding="utf-8")
                if name == "source_to_target.yml":
                    content = content.replace(
                        "src_daily_account_balance.ledger_balance",
                        "src_daily_account_balance.nonexistent_balance",
                        1,
                    )
                (root / "metadata" / name).write_text(content, encoding="utf-8")
            self.assertTrue(
                any("unknown source field" in e for e in validate(root))
            )

    def test_yaml_duplicate_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "duplicate.yml"
            path.write_text("version: 1\nversion: 2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate YAML key"):
                read_yaml(path)


if __name__ == "__main__":
    unittest.main()
