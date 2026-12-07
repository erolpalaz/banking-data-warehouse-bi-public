import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import yaml

from banking_dw.staging_rules import classify, typed_value


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = yaml.safe_load((ROOT / "metadata/source_contracts.yml").read_text(encoding="utf8"))["datasets"]
DAY = date(2025, 2, 1)
CUTOFF = datetime(2025, 2, 1, 21, tzinfo=timezone.utc)


def classify_rows(dataset, *rows):
    return classify(dataset, SCHEMAS[dataset], enumerate(rows, 1), DAY, CUTOFF)


class StagingRuleTest(unittest.TestCase):
    def test_exact_values_and_postgres_bounds(self):
        self.assertEqual(typed_value(Decimal("9999999999999999.99"), "decimal_18_2"),
                         Decimal("9999999999999999.99"))
        self.assertEqual(typed_value(Decimal("0.0000000001"), "decimal_20_10"), Decimal("1e-10"))
        for value, kind in [(Decimal("0.005"), "decimal_18_2"), (Decimal("1e16"), "decimal_18_2"),
                            ("1.00", "decimal_18_2"), (True, "integer"), (2**31, "integer"), (1, "boolean"),
                            ("2025-02-29", "date"), ("2025-01-01T00:00:00", "timestamp_tz"),
                            ("2025-01-01T00:00:00.1234567+03:00", "timestamp_tz")]:
            with self.subTest(kind=kind, value=value), self.assertRaises(ValueError):
                typed_value(value, kind)

    def test_duplicate_balance_marks_both_including_otherwise_invalid_row(self):
        balance = dict(account_id="A", balance_date="2025-02-01", currency_code="TRY",
                       ledger_balance=Decimal("42.12"), available_balance=10)
        rows = classify_rows("src_daily_account_balance", balance, dict(balance, ledger_balance="bad"))
        self.assertEqual(rows[0].errors, {"ACC-004"})
        self.assertEqual(rows[1].errors, {"ACC-004", "CON-002"})

    def test_nested_overlaps_and_touching_intervals(self):
        base = dict(customer_id="SYN-C", segment_code="MASS")
        bounds = [("2025-01-01", "2025-01-20"), ("2025-01-02", "2025-01-03"),
                  ("2025-01-04", "2025-01-06"), ("2025-01-20", None)]
        rows = classify_rows("src_customer_segment_history",
                             *(dict(base, valid_from=start, valid_to=end) for start, end in bounds))
        self.assertEqual([r.errors for r in rows], [{"CUS-005"}, {"CUS-005"}, {"CUS-005"}, set()])

    def test_enum_required_and_istanbul_cutoff(self):
        tx = dict(transaction_id="T", account_id="A", customer_id=None, channel_code="ATM",
                  transaction_type_code="FEE", transaction_timestamp="2025-02-01T21:00:00+00:00",
                  transaction_status="UNKNOWN", currency_code="TRY", amount=-1, direction="DEBIT",
                  is_customer_initiated=True, original_transaction_id=None)
        self.assertEqual(classify_rows("src_transaction", tx)[0].errors,
                         {"TRX-003", "TRX-004", "TRX-005", "TRX-007"})
        valid = dict(tx, transaction_status="SUCCESS", amount=10, is_customer_initiated=False,
                     transaction_timestamp="2025-02-01T20:59:59+00:00")
        self.assertFalse(classify_rows("src_transaction", valid)[0].errors)

    def test_missing_and_unexpected_fields(self):
        rows = classify_rows("src_customer", dict(customer_id="", uncontracted_column="X"))
        self.assertEqual(rows[0].errors, {"CUS-001", "CON-001", "CON-002"})

    def test_invalid_rates_and_unit(self):
        rate = dict(rate_date="2025-02-01", currency_code="TRY", rate_type_code="MID",
                    rate_to_try=0, source_published_at="2025-02-01T18:00:00+03:00")
        self.assertEqual(classify_rows("src_fx_rate", rate)[0].errors, {"REF-006", "REF-007"})
        indicator = dict(indicator_code="SYN", observation_date="2025-02-01", revision_number=1,
                         observation_value=24, unit_code="", source_label="synthetic")
        self.assertEqual(classify_rows("src_macro_indicator", indicator)[0].errors, {"CON-001", "REF-009"})

    def test_future_contractual_maturity_allowed(self):
        loan = dict(loan_id="L", customer_id="C", product_code="P", branch_code="B", currency_code="TRY",
                    disbursement_date="2025-01-01", disbursed_principal=123, maturity_date="2025-06-30",
                    loan_status="ACTIVE")
        self.assertFalse(classify_rows("src_loan", loan)[0].errors)
