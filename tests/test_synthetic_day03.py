import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import yaml

from banking_dw.cli import main
from banking_dw.day03_contract import LendingSettings, ParentFixture
from banking_dw.lending_validation import validate_day03
from banking_dw.synthetic import generate_day02
from banking_dw.synthetic_lending import encode_record, generate_day03


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "metadata/source_contracts.yml"
SCENARIOS = ROOT / "metadata/synthetic_scenarios.yml"


class Day03Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        original = LendingSettings.load(SCENARIOS)
        cls.cfg = LendingSettings(replace(original.cohort, start=date(2025, 1, 31),
                                          end=date(2025, 5, 31), customers=3, accounts=4), 6, 80)
        cls.base = cls.root / "base"
        generate_day02(cls.base, cls.cfg.cohort)
        cls.parent = ParentFixture.load(cls.base, cls.cfg, CONTRACT)
        cls.out = cls.root / "output"
        generate_day03(cls.out, cls.cfg, cls.parent)

    def validate(self):
        return validate_day03(self.out, self.cfg, self.parent, CONTRACT)

    def rows(self, day, source):
        path = self.out / day / f"src_{source}.jsonl"
        return [json.loads(line, parse_float=Decimal) for line in path.read_bytes().splitlines()]

    def edit(self, day, source, mutate):
        path = self.out / day / f"src_{source}.jsonl"
        manifest = self.out / "manifest.json"
        self.addCleanup(path.write_bytes, path.read_bytes())
        self.addCleanup(manifest.write_bytes, manifest.read_bytes())
        rows = self.rows(day, source)
        mutate(rows)
        content = "".join(encode_record(r) + "\n" for r in rows).encode()
        path.write_bytes(content)
        doc = json.loads(manifest.read_bytes())
        doc["files"][path.relative_to(self.out).as_posix()] = dict(
            bytes=len(content), rows=len(rows), sha256=hashlib.sha256(content).hexdigest())
        manifest.write_text(json.dumps(doc), encoding="utf-8")

    def test_healthy_and_reproducible(self):
        result = self.validate()
        self.assertEqual(result["loans"], 6)
        self.assertEqual(result["rows_by_source"]["src_transaction"], 80)
        self.assertGreater(result["reversals"], 0)
        other = self.root / "repeat"
        generate_day03(other, self.cfg, self.parent)
        for path in self.out.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (other / path.relative_to(self.out)).read_bytes())
        with self.assertRaises(FileExistsError):
            generate_day03(other, self.cfg, self.parent)

    def test_month_end_schedule_partial_and_writeoff(self):
        first = self.rows("2025-01-31", "loan")[0]
        plan = [r for r in self.rows("2025-01-31", "loan_installment") if r["loan_id"] == first["loan_id"]]
        self.assertEqual([r["due_date"] for r in plan[:3]], ["2025-02-28", "2025-03-31", "2025-04-30"])
        self.assertEqual(sum(r["scheduled_principal"] for r in plan), first["disbursed_principal"])
        payments = [p for p in self.rows("2025-02-28", "loan_payment") if p["loan_id"] == first["loan_id"]]
        self.assertEqual(len(payments), 1)
        allocated = next(r for r in self.rows("2025-02-28", "loan_payment_allocation")
                         if r["payment_id"] == payments[0]["payment_id"])
        self.assertLess(allocated["principal_paid"], plan[0]["scheduled_principal"])
        later_payments = [p for day in self.cfg.cohort.dates() if day > "2025-02-28"
                          for p in self.rows(day, "loan_payment") if p["loan_id"] == first["loan_id"]]
        self.assertEqual(later_payments, [])
        second = self.rows("2025-01-31", "loan")[1]["loan_id"]
        for day, expected in (("2025-02-28", "ACTIVE"), ("2025-03-31", "WRITTEN_OFF")):
            self.assertEqual(next(r["loan_status"] for r in self.rows(day, "loan") if r["loan_id"] == second), expected)

    def test_payment_allocation_discrepancy(self):
        self.edit("2025-02-28", "loan_payment", lambda rows: rows[0].update(
            payment_total=rows[0]["payment_total"] + Decimal("0.02")))
        with self.assertRaisesRegex(ValueError, "payment allocation reconciliation"):
            self.validate()

    def test_invalid_schedule_total(self):
        self.edit("2025-01-31", "loan_installment", lambda rows: rows[0].update(
            scheduled_principal=rows[0]["scheduled_principal"] + Decimal("0.01")))
        with self.assertRaisesRegex(ValueError, "scheduled principal reconciliation"):
            self.validate()

    def test_invalid_due_date(self):
        self.edit("2025-01-31", "loan_installment", lambda rows: rows[0].update(due_date="2025-03-01"))
        with self.assertRaisesRegex(ValueError, "installment calendar"):
            self.validate()

    def test_overpayment(self):
        self.edit("2025-02-28", "loan_payment_allocation", lambda rows: rows[0].update(principal_paid=10**12))
        with self.assertRaisesRegex(ValueError, "overpaid installment"):
            self.validate()

    def test_premature_written_off_snapshot(self):
        self.edit("2025-02-01", "loan", lambda rows: rows[1].update(loan_status="WRITTEN_OFF"))
        with self.assertRaisesRegex(ValueError, "loan status reconciliation"):
            self.validate()

    def test_invalid_writeoff(self):
        self.edit("2025-03-17", "loan_status_event", lambda rows: next(
            r for r in rows if r["event_type"] == "WRITE_OFF").update(principal_writeoff=0))
        with self.assertRaisesRegex(ValueError, "write-off reconciliation"):
            self.validate()

    def test_orphan_reversal(self):
        self.edit("2025-02-01", "transaction", lambda rows: next(
            r for r in rows if r["transaction_status"] == "REVERSAL").update(original_transaction_id="MISSING"))
        with self.assertRaisesRegex(ValueError, "invalid or repeated reversal"):
            self.validate()

    def test_wrong_currency(self):
        self.edit("2025-01-31", "transaction", lambda rows: rows[0].update(currency_code="INVALID"))
        with self.assertRaisesRegex(ValueError, "transaction money"):
            self.validate()

    def test_non_numeric_payment_amount(self):
        self.edit("2025-02-28", "loan_payment", lambda rows: rows[0].update(payment_total="123.45"))
        with self.assertRaisesRegex(ValueError, "invalid decimal payment_total"):
            self.validate()

    def test_transaction_on_closed_account(self):
        account = next(r for r in self.parent.accounts.values() if r["closed_at"] == "2025-05-31")
        row = dict(self.rows("2025-01-31", "transaction")[0], transaction_id="SYN-EXTRA",
                   account_id=account["account_id"], transaction_timestamp="2025-05-31T10:00:00+03:00")
        self.edit("2025-05-31", "transaction", lambda rows: rows.append(row))
        with self.assertRaisesRegex(ValueError, "inactive transaction account"):
            self.validate()

    def test_manifest_and_parent_identity(self):
        with self.assertRaisesRegex(ValueError, "parent manifest mismatch"):
            validate_day03(self.out, self.cfg, replace(self.parent, digest="0" * 64), CONTRACT)
        path = self.out / "2025-01-31" / "src_loan.jsonl"
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        path.write_bytes(original + b"\n")
        with self.assertRaisesRegex(ValueError, "byte count mismatch"):
            self.validate()

    def test_cli_single_day_offline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            meta = root / "metadata"
            meta.mkdir()
            shutil.copyfile(CONTRACT, meta / CONTRACT.name)
            doc = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))
            doc["baseline"].update(customers=1, accounts=1, loans=1, transactions=2)
            doc["reproducibility"]["business_date_end"] = doc["reproducibility"]["business_date_start"]
            config = meta / SCENARIOS.name
            config.write_text(yaml.safe_dump(doc), encoding="utf-8")
            cfg = LendingSettings.load(config)
            generate_day02(root / "base", cfg.cohort)
            out = root / "data/generated/day03"
            for cmd, flag in (("generate-day03", "--output"), ("validate-day03", "--input")):
                argv = ["dw", "--root", str(root), cmd, "--day02", str(root / "base"), flag, str(out)]
                with patch.object(sys, "argv", argv), patch("banking_dw.cli.connection_info",
                                                           side_effect=AssertionError), redirect_stdout(StringIO()):
                    self.assertEqual(main(), 0)
