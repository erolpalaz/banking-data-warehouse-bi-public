import io
import json
import os
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import psycopg

from dbt_test_support import ensure_dbt_built

from banking_dw.account import load_account
from banking_dw.account_balance import AccountBalanceLoadError, load_account_balances
from banking_dw.catalogue import load_catalogue
from banking_dw.cli import main
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.customer import load_customer
from banking_dw.fx_rate import load_fx_rates
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
START = "2025-09-05"
TRANSFER = "2025-09-06"
SUNDAY = "2025-09-07"
BALANCES = "src_daily_account_balance"
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def balance(day, account="SYN-USD", code="USD", ledger="1.01", available="-1.01"):
    return (f'{{"account_id":"{account}","balance_date":"{day}","currency_code":"{code}",'
            f'"ledger_balance":{ledger},"available_balance":{available}}}\n').encode()


def fx(day, rate, kind="MID"):
    return (f'{{"rate_date":"{day}","currency_code":"USD","rate_type_code":"{kind}",'
            f'"rate_to_try":{rate},"source_published_at":"{day}T10:00:00+03:00"}}\n').encode()


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class AccountBalanceFactIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-BALANCE-" + uuid4().hex

    def snapshot(self, dataset, rows, day=START, revision=1):
        content = rows if isinstance(rows, bytes) else b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        snapshot = ingest_snapshot(self.conn, source=self.source, dataset=dataset, extract_date=date.fromisoformat(day),
                                   revision=revision, content=content, allowed_datasets={dataset})["snapshot_id"]
        stage_snapshot(self.conn, snapshot, META)
        return snapshot

    def dimensions(self, include_product=True, close_try=False, extra_accounts=(), extra_products=(),
                   days=(START, TRANSFER, SUNDAY)):
        start, transfer, closure = days
        load_currency(self.conn, self.snapshot("src_currency", [
            dict(currency_code="USD", iso_numeric_code="840"), dict(currency_code="TRY", iso_numeric_code="949"),
        ], start), META)
        if include_product:
            products = [dict(product_code=code, product_family="DEPOSIT", valid_from=start, valid_to=None)
                        for code in ("SYN-DEMAND", "SYN-TERM")]
            products.extend(dict(product_code=code, product_family=family, valid_from=start, valid_to=None)
                            for code, family in extra_products)
            load_catalogue(self.conn, self.snapshot("src_product", products, start), META, "product")
        branches = [dict(branch_code=code, region_code="SYN-R1", valid_from=start, valid_to=None)
                    for code in ("SYN-B01", "SYN-B02")]
        load_catalogue(self.conn, self.snapshot("src_branch", branches, start), META, "branch")
        customers = [dict(customer_id=code, acquisition_date=start, customer_type="INDIVIDUAL",
                          city_code="34", customer_status="ACTIVE") for code in ("SYN-C1", "SYN-C2")]
        segments = [dict(customer_id=row["customer_id"], valid_from=start, valid_to=None, segment_code="MASS")
                    for row in customers]
        load_customer(self.conn, self.snapshot("src_customer", customers, start),
                      self.snapshot("src_customer_segment_history", segments, start))
        accounts = [
            dict(account_id=f"SYN-{code}", customer_id="SYN-C1", currency_code=code, product_code="SYN-DEMAND",
                 opened_at=start, closed_at=None, account_status="ACTIVE", is_technical=False)
            for code in ("USD", "TRY")
        ]
        accounts.extend(dict(accounts[1], **fields) for fields in extra_accounts)
        history = [dict(account_id=row["account_id"], branch_code="SYN-B01", valid_from=start, valid_to=None)
                   for row in accounts]
        load_account(self.conn, self.snapshot("src_account", accounts, start),
                     self.snapshot("src_account_branch_history", history, start))
        accounts[0].update(customer_id="SYN-C2", product_code="SYN-TERM")
        history[0]["valid_to"] = transfer
        history.append(dict(account_id="SYN-USD", branch_code="SYN-B02", valid_from=transfer, valid_to=None))
        load_account(self.conn, self.snapshot("src_account", accounts, transfer),
                     self.snapshot("src_account_branch_history", history, transfer))
        if close_try:
            accounts[1].update(account_status="CLOSED", closed_at=closure)
            history[1]["valid_to"] = closure
            load_account(self.conn, self.snapshot("src_account", accounts, closure),
                         self.snapshot("src_account_branch_history", history, closure))
        return accounts, history

    def rates(self, content, revision=1):
        load_fx_rates(self.conn, self.snapshot("src_fx_rate", content, revision=revision))

    def cli(self, snapshot):
        stdout, stderr = io.StringIO(), io.StringIO()
        args = ["banking_dw", "--root", str(ROOT), "load-account-balances", "--test-db", "--snapshot-id", snapshot]
        with (patch("sys.argv", args), patch("banking_dw.cli.psycopg.connect", return_value=nullcontext(self.conn)),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            return main(), stdout.getvalue(), stderr.getvalue()

    def test_historical_dimensions_fx_priority_rounding_and_cli_replay(self):
        self.dimensions()
        self.rates(fx(START, "1.5000000000") + fx(TRANSFER, "2.5000000000") + fx(SUNDAY, "9", "SELL"))
        content = (balance(START) + balance(TRANSFER) + balance(SUNDAY) +
                   balance(SUNDAY, account="SYN-TRY", code="TRY", ledger="9999999999999999.99"))
        snapshot = self.snapshot(BALANCES, content)
        result = load_account_balances(self.conn, snapshot)
        self.assertEqual((result["status"], result["matched"], result["inserted"]), ("LOADED", 4, 4))
        rows = self.conn.execute("""
            SELECT f.balance_date_key, c.customer_id, p.product_code, b.branch_code,
                   f.fx_rate_date_key, f.fx_rate_type_code, f.ledger_balance_original,
                   f.ledger_balance_try, f.available_balance_try, f.record_count
            FROM dw.fact_account_balance_daily f
            JOIN dw.dim_customer c USING (customer_key)
            JOIN dw.dim_product p USING (product_key)
            JOIN dw.dim_branch b USING (branch_key)
            WHERE f.load_batch_id=%s ORDER BY f.source_record_no
        """, (snapshot,)).fetchall()
        self.assertEqual(rows, [
            (20250905, "SYN-C1", "SYN-DEMAND", "SYN-B01", 20250905, "MID", Decimal("1.01"),
             Decimal("1.52"), Decimal("-1.52"), 1),
            (20250906, "SYN-C2", "SYN-TERM", "SYN-B02", 20250906, "MID", Decimal("1.01"),
             Decimal("2.53"), Decimal("-2.53"), 1),
            (20250907, "SYN-C2", "SYN-TERM", "SYN-B02", 20250905, "MID", Decimal("1.01"),
             Decimal("1.52"), Decimal("-1.52"), 1),
            (20250907, "SYN-C1", "SYN-DEMAND", "SYN-B01", 20250907, None, Decimal("9999999999999999.99"),
             Decimal("9999999999999999.99"), Decimal("-1.01"), 1),
        ])
        source_totals = self.conn.execute("""
            SELECT balance_date, currency_code, count(*), sum(ledger_balance), sum(available_balance)
            FROM stg.daily_account_balance WHERE snapshot_id=%s GROUP BY 1,2 ORDER BY 1,2
        """, (snapshot,)).fetchall()
        fact_totals = self.conn.execute("""
            SELECT d.full_date, c.currency_code, sum(f.record_count),
                   sum(f.ledger_balance_original), sum(f.available_balance_original)
            FROM dw.fact_account_balance_daily f
            JOIN dw.dim_date d ON d.date_key=f.balance_date_key
            JOIN dw.dim_currency c USING (currency_key)
            WHERE f.load_batch_id=%s GROUP BY 1,2 ORDER BY 1,2
        """, (snapshot,)).fetchall()
        self.assertEqual(fact_totals, source_totals)
        self.rates(fx(SUNDAY, "3"), revision=2)
        duplicate = self.snapshot(BALANCES, content, revision=2)
        result = load_account_balances(self.conn, duplicate)
        self.assertEqual((result["status"], result["inserted"]), ("LOADED", 0))
        code, stdout, stderr = self.cli(snapshot)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(json.loads(stdout), dict(snapshot_id=snapshot, status="REPLAYED", matched=4, inserted=0))
        self.assertEqual(load_account_balances(self.conn, duplicate)["status"], "REPLAYED")
        discrepancies = """
            SELECT snapshot_id::text, balance_date::text, currency_code, expected_count, actual_count
            FROM audit.account_balance_discrepancy WHERE snapshot_id IN (%s,%s)
        """
        self.assertEqual(self.conn.execute(discrepancies, (snapshot, duplicate)).fetchall(), [])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_account_balance_daily SET ledger_balance_original=ledger_balance_original+0.01
                WHERE load_batch_id=%s AND source_record_no=1
            """, (snapshot,))
            self.assertEqual(self.conn.execute(discrepancies, (snapshot, duplicate)).fetchall(), [])
            self.conn.execute("""
                UPDATE dw.fact_account_balance_daily SET available_balance_original=available_balance_original-0.02
                WHERE load_batch_id=%s AND source_record_no=2
            """, (snapshot,))
            self.conn.execute("""
                DELETE FROM dw.fact_account_balance_daily WHERE load_batch_id=%s AND source_record_no=4
            """, (snapshot,))
            self.assertCountEqual(self.conn.execute(discrepancies, (snapshot, duplicate)).fetchall(), [
                (key, day, currency, 1, count)
                for key in (snapshot, duplicate)
                for day, currency, count in ((TRANSFER, "USD", 1), (SUNDAY, "TRY", 0))
            ])
        self.assertEqual(self.conn.execute("""
            SELECT matched_count, inserted_count FROM audit.account_balance_fact_load
            WHERE snapshot_id IN (%s,%s) ORDER BY inserted_count DESC
        """, (snapshot, duplicate)).fetchall(), [(4, 4), (4, 0)])
        self.assertEqual(self.conn.execute("""
            SELECT source_record_no, fx_rate_date_key FROM dw.fact_account_balance_daily
            WHERE load_batch_id=%s ORDER BY source_record_no
        """, (snapshot,)).fetchall(), [(1, 20250905), (2, 20250906), (3, 20250905), (4, 20250907)])

    def test_five_calendar_day_boundary_and_atomic_rejections(self):
        self.dimensions(close_try=True)
        self.rates(fx(START, "2") + fx("2025-09-11", "9", "SELL") + fx("2025-09-12", "9"))
        five_days = balance("2025-09-10")
        first = self.snapshot(BALANCES, five_days)
        self.assertEqual(load_account_balances(self.conn, first)["inserted"], 1)
        valid = balance(TRANSFER, account="SYN-TRY", code="TRY")
        cases = (
            (balance("2025-09-11"), "REF-008"),
            (balance(SUNDAY, account="SYN-TRY", code="TRY"), "ACC-005"),
            (balance(START, code="TRY"), "ACC-006"),
            (balance("2025-09-10", ledger="2"), "REC-002"),
            (valid, "REC-001"),
        )
        for revision, (invalid, expected) in enumerate(cases, start=2):
            with self.subTest(rule=expected):
                snapshot = self.snapshot(BALANCES, valid + invalid, revision=revision)
                with self.assertRaisesRegex(AccountBalanceLoadError, expected):
                    load_account_balances(self.conn, snapshot)
                self.assertIsNone(self.conn.execute(
                    "SELECT 1 FROM audit.account_balance_fact_load WHERE snapshot_id=%s", (snapshot,)).fetchone())
                self.assertIsNone(self.conn.execute("""
                    SELECT 1 FROM dw.fact_account_balance_daily f JOIN dw.dim_account a USING (account_key)
                    WHERE a.source_system=%s AND f.balance_date_key=20250906
                """, (self.source,)).fetchone())
        self.conn.execute("DELETE FROM dw.fact_account_balance_daily WHERE load_batch_id=%s", (first,))
        with self.assertRaisesRegex(AccountBalanceLoadError, "Previously loaded balance is missing"):
            load_account_balances(self.conn, first)
        replacement = self.snapshot(BALANCES, five_days, revision=7)
        self.assertEqual(load_account_balances(self.conn, replacement)["inserted"], 1)
        with self.assertRaisesRegex(AccountBalanceLoadError, "Previously loaded balance lineage"):
            load_account_balances(self.conn, first)

    def test_missing_dimension_and_staging_drift_block_load(self):
        self.dimensions(include_product=False)
        snapshot = self.snapshot(BALANCES, balance(START, account="SYN-TRY", code="TRY"))
        code, stdout, stderr = self.cli(snapshot)
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("DWH-004", stderr)
        self.conn.execute("UPDATE stg.daily_account_balance SET ledger_balance=0 WHERE snapshot_id=%s", (snapshot,))
        with self.assertRaisesRegex(AccountBalanceLoadError, "REC-001"):
            load_account_balances(self.conn, snapshot)

    def test_golden_kpi_001_synthetic_month_end_total_deposits(self):
        ensure_dbt_built()
        report_day = "2025-09-30"
        previous_day = "2025-09-29"
        next_month = "2025-10-01"
        accounts, history = self.dimensions(close_try=True, extra_accounts=(
            dict(account_id="SYN-ACTIVE-TRY"),
            dict(account_id="SYN-TECH", is_technical=True),
            dict(account_id="SYN-LOAN", product_code="SYN-PERSONAL"),
        ), extra_products=(("SYN-PERSONAL", "LOAN"),), days=("2025-09-28", previous_day, report_day))
        accounts[0]["product_code"] = "SYN-PERSONAL"
        load_account(self.conn, self.snapshot("src_account", accounts, next_month),
                     self.snapshot("src_account_branch_history", history, next_month))
        fx_snapshot = self.snapshot("src_fx_rate", fx(previous_day, "31.25") + fx(report_day, "99", "SELL"),
                                    report_day)
        self.assertEqual(load_fx_rates(self.conn, fx_snapshot)["inserted"], 2)
        content = (
            balance(previous_day, "SYN-TRY", "TRY", ledger="800.00")
            + balance(previous_day, ledger="700.00")
            + balance(report_day, ledger="3.46")
            + balance(report_day, "SYN-ACTIVE-TRY", "TRY", ledger="125.10")
            + balance(report_day, "SYN-TECH", "TRY", ledger="1000.00")
            + balance(report_day, "SYN-LOAN", "TRY", ledger="2000.00")
        )
        snapshot = self.snapshot(BALANCES, content, report_day)
        self.assertEqual(load_account_balances(self.conn, snapshot),
                         dict(snapshot_id=snapshot, status="LOADED", matched=6, inserted=6))
        october = "2025-10-31"
        later = self.snapshot(BALANCES, balance(october, "SYN-ACTIVE-TRY", "TRY", ledger="10000.00"),
                              october)
        self.assertEqual(load_account_balances(self.conn, later)["inserted"], 1)

        # MAP-007 eligibility, evaluated from the date-specific dimension keys on the facts.
        aggregate = """
            SELECT count(*), array_agg(a.account_id ORDER BY a.account_id),
                   sum(f.ledger_balance_original) FILTER (WHERE c.currency_code='TRY'),
                   sum(f.ledger_balance_original) FILTER (WHERE c.currency_code='USD'),
                   sum(f.ledger_balance_try)
            FROM dw.fact_account_balance_daily f
            JOIN dw.dim_date d ON d.date_key=f.balance_date_key
            JOIN dw.dim_account a USING (account_key)
            JOIN dw.dim_product p USING (product_key)
            JOIN dw.dim_currency c USING (currency_key)
            WHERE a.source_system=%s AND d.full_date=%s AND d.is_month_end
              AND a.account_status='ACTIVE' AND NOT a.is_technical_account
              AND a.open_date <= d.full_date AND (a.close_date IS NULL OR d.full_date < a.close_date)
              AND p.product_domain='DEPOSIT'
        """
        lineage = """
            SELECT a.account_id, a.is_current, p.product_code, f.account_key, f.product_key,
                   f.balance_date_key, f.ledger_balance_original,
                   f.ledger_balance_try, f.fx_rate_to_try, f.fx_rate_date_key, f.fx_rate_type_code,
                   f.load_batch_id, f.source_record_no
            FROM dw.fact_account_balance_daily f
            JOIN dw.dim_account a USING (account_key)
            JOIN dw.dim_product p USING (product_key)
            WHERE a.source_system=%s ORDER BY f.balance_date_key, a.account_id
        """
        # TRY 125.10 + round(USD 3.46 × 31.25, 2) = TRY 233.23.
        golden = (2, ["SYN-ACTIVE-TRY", "SYN-USD"], Decimal("125.10"), Decimal("3.46"), Decimal("233.23"))
        monthly_view = """
            SELECT month_end, eligible_account_count, total_deposits_try, is_synthetic
            FROM analytics_test.kpi_001_monthly_deposits WHERE source_system=%s ORDER BY month_end
        """
        expected_months = [(date.fromisoformat(report_day), 2, Decimal("233.23"), True),
                           (date.fromisoformat(october), 1, Decimal("10000.00"), True)]
        self.assertEqual(self.conn.execute(monthly_view, (self.source,)).fetchall(), expected_months)
        self.assertEqual(self.conn.execute(aggregate, (self.source, report_day)).fetchone(), golden)
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_001_deposit_reconciliation.sql"
        ).read_text(encoding="utf-8")
        discrepancies = f"""
            SELECT month_end, expected_account_count, mart_account_count,
                   expected_deposits_try, mart_deposits_try
            FROM ({compiled_test}) AS rec WHERE source_system=%s ORDER BY month_end
        """
        self.assertEqual(self.conn.execute(discrepancies, (self.source,)).fetchall(), [])
        # Replace the mart in a savepoint so the compiled dbt test sees controlled drift.
        with self.conn.transaction(force_rollback=True), psycopg.ClientCursor(self.conn) as cursor:
            cursor.execute("""
                CREATE OR REPLACE VIEW analytics_test.kpi_001_monthly_deposits AS
                SELECT * FROM (VALUES
                    (true, %s::text, %s::date, 2::bigint, 233.24::numeric),
                    (true, %s::text, %s::date, 1::bigint, 10000.00::numeric)
                ) AS m(is_synthetic, source_system, month_end, eligible_account_count, total_deposits_try)
            """, (self.source, report_day, self.source, october))
            self.assertEqual(self.conn.execute(discrepancies, (self.source,)).fetchall(), [])
            cursor.execute("""
                CREATE OR REPLACE VIEW analytics_test.kpi_001_monthly_deposits AS
                SELECT * FROM (VALUES
                    (true, %s::text, %s::date, 2::bigint, 233.25::numeric),
                    (true, %s::text, DATE '2025-11-30', 1::bigint, 5.00::numeric)
                ) AS m(is_synthetic, source_system, month_end, eligible_account_count, total_deposits_try)
            """, (self.source, report_day, self.source))
            self.assertEqual(self.conn.execute(discrepancies, (self.source,)).fetchall(), [
                (date.fromisoformat(report_day), 2, 2, Decimal("233.23"), Decimal("233.25")),
                (date.fromisoformat(october), 1, None, Decimal("10000.00"), None),
                (date(2025, 11, 30), None, 1, None, Decimal("5.00")),
            ])
        self.assertEqual(self.conn.execute(aggregate, (self.source, previous_day)).fetchone(),
                         (0, None, None, None, None))
        self.assertEqual(self.conn.execute(aggregate, (self.source, october)).fetchone(),
                         (1, ["SYN-ACTIVE-TRY"], Decimal("10000.00"), None, Decimal("10000.00")))
        before = self.conn.execute(lineage, (self.source,)).fetchall()
        usd_month_end, = [row for row in before if row[0] == "SYN-USD" and row[5] == 20250930]
        self.assertEqual(usd_month_end[1:3], (False, "SYN-TERM"))
        self.assertEqual(usd_month_end[6:11],
                         (Decimal("3.46"), Decimal("108.13"), Decimal("31.25"), 20250929, "MID"))

        for revision, bad_content, error in (
            (2, b"{}\n", "REC-001"),
            (3, balance(report_day, "SYN-TRY", "TRY", ledger="4000.00"),
             "ACC-005: Balance falls outside the active account lifecycle"),
        ):
            with self.subTest(error=error):
                rejected = self.snapshot(BALANCES, bad_content, report_day, revision)
                with self.assertRaisesRegex(AccountBalanceLoadError, error):
                    load_account_balances(self.conn, rejected)
                self.assertEqual(self.conn.execute("""
                    SELECT accepted_count, quarantined_count FROM audit.staging_run WHERE snapshot_id=%s
                """, (rejected,)).fetchone(), (0, 1) if revision == 2 else (1, 0))
                self.assertIsNone(self.conn.execute(
                    "SELECT 1 FROM audit.account_balance_fact_load WHERE snapshot_id=%s", (rejected,)).fetchone())
                self.assertEqual(self.conn.execute(lineage, (self.source,)).fetchall(), before)

        late_fx = self.snapshot("src_fx_rate", fx(report_day, "40"), report_day, revision=2)
        self.assertEqual(load_fx_rates(self.conn, late_fx)["inserted"], 1)
        self.assertEqual(load_account_balances(self.conn, snapshot),
                         dict(snapshot_id=snapshot, status="REPLAYED", matched=6, inserted=0))
        self.assertEqual(self.conn.execute(lineage, (self.source,)).fetchall(), before)
        self.assertEqual(self.conn.execute(monthly_view, (self.source,)).fetchall(), expected_months)
        self.assertEqual(self.conn.execute(aggregate, (self.source, report_day)).fetchone(), golden)
