import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import yaml

from dbt_test_support import ensure_dbt_built

from banking_dw.account import load_account
from banking_dw.account_balance import load_account_balances
from banking_dw.catalogue import load_catalogue
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.customer import load_customer
from banking_dw.daily import DailyLoadError
from banking_dw.dq_result import load_dq_results
from banking_dw.dq_rule import load_dq_rules
from banking_dw.fx_rate import load_fx_rates
from banking_dw.ingestion import ingest_snapshot
from banking_dw.loan import load_loan
from banking_dw.loan_monthly import _balances, load_loan_monthly
from banking_dw.loan_payment_allocation import load_loan_payment_allocations
from banking_dw.migrations import migrate
from banking_dw.publication import (
    BRANCH_FEEDS, EXECUTIVE_FEEDS, PORTFOLIO_FEEDS, decide_branch, decide_executive, decide_portfolio,
)
from banking_dw.staging import stage_snapshot
from banking_dw.transaction import load_transactions


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
FRIDAY = date(2025, 5, 30)
MONTH_END = date(2025, 5, 31)
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


class LoanMonthlyMeasuresTest(unittest.TestCase):
    def test_oldest_due_installment_and_exact_cent_threshold(self):
        issued = MONTH_END - timedelta(days=120)
        loans = [(MONTH_END, "L", issued, Decimal("100"), "TRY", "ACTIVE")]
        history = {
            "loan_installment": [
                (issued, "L", 1, MONTH_END - timedelta(days=100), Decimal("0.01"), Decimal("0")),
                (issued, "L", 2, MONTH_END - timedelta(days=90), Decimal("29.99"), Decimal("0")),
                (issued, "L", 3, MONTH_END, Decimal("70"), Decimal("5")),
            ],
            "loan_status_event": [(issued, "L", 0, "DISBURSED", 0)],
            "loan_payment": [],
            "loan_payment_allocation": [],
        }
        self.assertEqual(_balances(loans, history, MONTH_END)["L"], ("ACTIVE", 100, 30, 90))

    def test_writeoff_after_restructure_and_terminal_event_guard(self):
        issued = FRIDAY - timedelta(days=60)
        loans = [(MONTH_END, "L", issued, Decimal("100"), "TRY", "WRITTEN_OFF")]
        history = {
            "loan_installment": [(issued, "L", 1, FRIDAY, Decimal("100"), Decimal("0"))],
            "loan_status_event": [
                (issued, "L", 0, "DISBURSED", 0),
                (FRIDAY, "L", 1, "RESTRUCTURED", 0),
                (MONTH_END, "L", 2, "WRITE_OFF", 100),
            ],
            "loan_payment": [],
            "loan_payment_allocation": [],
        }
        self.assertEqual(_balances(loans, history, MONTH_END)["L"], ("WRITTEN_OFF", 0, 0, 0))
        history["loan_status_event"].append((MONTH_END, "L", 3, "CLOSED", 0))
        with self.assertRaisesRegex(DailyLoadError, "terminal"):
            _balances(loans, history, MONTH_END)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class LoanMonthlyIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-MONTHLY-LOAN-" + uuid4().hex
        load_currency(self.conn, self.stage(FRIDAY, "currency", [
            dict(currency_code="USD", iso_numeric_code="840"),
            dict(currency_code="TRY", iso_numeric_code="949"),
        ]), META)
        products = [
            dict(product_code="SYN-PERSONAL", product_family="LOAN"),
            dict(product_code="SYN-DEMAND", product_family="DEPOSIT"),
        ]
        branches = [dict(branch_code="SYN-B01", region_code="SYN-R1")]
        for kind, rows in (("product", products), ("branch", branches)):
            snapshot = self.stage(FRIDAY, kind, [dict(row, valid_from=str(FRIDAY), valid_to=None) for row in rows])
            load_catalogue(self.conn, snapshot, META, kind)
        customer = self.stage(FRIDAY, "customer", [
            dict(customer_id="SYN-C", acquisition_date=str(FRIDAY), customer_type="INDIVIDUAL",
                 city_code="34", customer_status="ACTIVE"),
        ])
        segment = self.stage(FRIDAY, "customer_segment_history", [
            dict(customer_id="SYN-C", valid_from=str(FRIDAY), valid_to=None, segment_code="MASS"),
        ])
        load_customer(self.conn, customer, segment)

    def stage(self, day, name, rows, revision=1):
        dataset = "src_" + name
        content = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        key = ingest_snapshot(self.conn, source=self.source, dataset=dataset, extract_date=day,
                              revision=revision, allowed_datasets={dataset}, content=content)["snapshot_id"]
        stage_snapshot(self.conn, key, META)
        return key

    def rate(self, day, value):
        key = self.stage(day, "fx_rate", [
            dict(rate_date=str(day), currency_code="USD", rate_type_code="MID", rate_to_try=value,
                 source_published_at=f"{day}T10:00:00+03:00"),
        ])
        load_fx_rates(self.conn, key)
        return key

    def test_portfolio_publication_requires_pinned_loads_and_live_reconciliation(self):
        dates = dict.fromkeys(PORTFOLIO_FEEDS, MONTH_END) | {
            "fx_rate": FRIDAY, "customer_segment_history": FRIDAY, "loan_installment": FRIDAY,
        }

        def decide(identity):
            return decide_portfolio(self.conn, identity, MONTH_END, self.source, self.source, dates)

        def pointer():
            return self.conn.execute("""
                SELECT latest_decision_id, latest_decision, freshness_warning, trusted_decision_id,
                       loan_snapshot_id, loan_installment_snapshot_id, loan_payment_snapshot_id,
                       loan_payment_allocation_snapshot_id, customer_segment_history_snapshot_id, fx_rate_snapshot_id
                FROM audit.portfolio_publication_pointer WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        def portfolio():
            return self.conn.execute("""
                SELECT latest_decision, freshness_warning, portfolio_month_end, gross_loan_balance_try,
                       par30_balance_try, npl_balance_try, portfolio_data_warning
                FROM audit.portfolio_trusted_quality WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchone()

        self.assertEqual(pointer(), [])
        self.assertIsNone(portfolio())
        initial = uuid4()
        self.assertIn("SOURCE_LOAD", decide(initial)["blocking_rule_codes"])
        self.assertEqual(pointer(), [(initial, "BLOCKED", True, None, *[None] * 6)])
        self.assertEqual(portfolio(), ("BLOCKED", True, None, None, None, None, False))
        load_catalogue(self.conn, self.stage(FRIDAY, "channel", [
            dict(channel_code="MOBILE", channel_class="DIGITAL", is_digital=True,
                 valid_from=str(FRIDAY), valid_to=None),
        ]), META, "channel")
        self.rate(FRIDAY, 2)
        loans = [dict(loan_id="SYN-L", customer_id="SYN-C", product_code="SYN-PERSONAL", branch_code="SYN-B01",
                      currency_code="USD", disbursement_date=str(FRIDAY), disbursed_principal=100,
                      maturity_date=str(MONTH_END), loan_status="ACTIVE")]
        origin = self.stage(FRIDAY, "loan", loans)
        load_loan(self.conn, origin, self.stage(FRIDAY, "loan_status_event", [
            dict(loan_id="SYN-L", event_timestamp=f"{FRIDAY}T09:00:00+03:00",
                 event_type="DISBURSED", principal_writeoff=0),
        ]))
        self.stage(FRIDAY, "loan_installment", [
            dict(loan_id="SYN-L", installment_no=1, due_date=str(MONTH_END),
                 scheduled_principal=100, scheduled_interest=0),
        ])
        self.stage(FRIDAY, "loan_payment", [])
        self.stage(FRIDAY, "loan_payment_allocation", [])
        loan = self.stage(MONTH_END, "loan", loans)
        load_loan(self.conn, loan, self.stage(MONTH_END, "loan_status_event", []))
        self.stage(MONTH_END, "loan_installment", [])
        payment = self.stage(MONTH_END, "loan_payment", [
            dict(payment_id="SYN-P", loan_id="SYN-L", payment_date=str(MONTH_END), payment_total=20,
                 currency_code="USD", channel_code="MOBILE", source_transaction_id=None),
        ])
        parts = [dict(payment_id="SYN-P", allocation_seq=1, installment_no=1,
                      principal_paid=20, interest_paid=0, fee_paid=0)]
        allocation = self.stage(MONTH_END, "loan_payment_allocation", parts)
        load_loan_monthly(self.conn, loan)
        load_dq_rules(self.conn, META / "data_quality_rules.yml")
        snapshots = {}
        for feed, codes in PORTFOLIO_FEEDS.items():
            run, snapshots[feed] = self.conn.execute("""
                SELECT pipeline_run_id, snapshot_id FROM raw.snapshot
                WHERE dataset_code=%s AND source_system=%s AND source_extract_date=%s
            """, (f"src_{feed}", self.source, dates[feed])).fetchone()
            load_dq_results(self.conn, run, dates[feed], [
                dict(rule_code=code, rule_version=1, records_evaluated=1, records_failed=0) for code in codes
            ])
        self.assertEqual(decide(uuid4())["blocking_rule_codes"], ["SOURCE_LOAD"])
        load_loan_payment_allocations(self.conn, payment, allocation)
        trusted = uuid4()
        self.assertEqual(decide(trusted)["decision"], "PASS")
        self.check_executive_publication(loan, snapshots["fx_rate"])
        trusted_snapshots = tuple(snapshots[feed] for feed in PORTFOLIO_FEEDS)
        self.assertEqual(pointer(), [(trusted, "PASS", False, trusted, *trusted_snapshots)])
        self.assertEqual(portfolio(), ("PASS", False, MONTH_END, 160, 0, 0, False))
        decide_portfolio(self.conn, uuid4(), MONTH_END, self.source, self.source + "-other-fx", dates)
        decide_portfolio(self.conn, uuid4(), FRIDAY, self.source, self.source, dict.fromkeys(dates, FRIDAY))
        self.assertEqual(pointer(), [(trusted, "PASS", False, trusted, *trusted_snapshots)])

        with self.conn.transaction(force_rollback=True), tempfile.TemporaryDirectory() as directory:
            catalogue = yaml.safe_load((META / "data_quality_rules.yml").read_text(encoding="utf-8"))
            rec_005 = next(rule for rule in catalogue["rules"] if rule["id"] == "REC-005")
            catalogue["rules"] = [dict(rec_005, id="REC-999")]
            extra_rule = Path(directory) / "rules.yml"
            extra_rule.write_text(yaml.safe_dump(catalogue), encoding="utf-8")
            load_dq_rules(self.conn, extra_rule)
            self.assertEqual(decide(uuid4())["blocking_rule_codes"], ["REC-999"])

        with self.conn.transaction(force_rollback=True):
            self.conn.execute("DELETE FROM dw.fact_loan_snapshot_monthly WHERE load_batch_id=%s", (loan,))
            self.conn.execute("DELETE FROM dw.fact_loan_payment_allocation WHERE load_batch_id=%s", (allocation,))
            failure = decide(uuid4())
            self.assertEqual(failure["blocking_rule_codes"], ["REC-004", "REC-005"])
            evidence, = self.conn.execute(
                "SELECT evidence FROM audit.publish_decision WHERE decision_id=%s", (failure["decision_id"],)
            ).fetchone()
            self.assertTrue(evidence["src_loan"]["rec_004_discrepancy"])
            self.assertTrue(evidence["src_loan_payment_allocation"]["rec_005_discrepancy"])
            self.assertEqual(pointer(), [
                (UUID(failure["decision_id"]), "BLOCKED", True, trusted, *trusted_snapshots)
            ])
            self.assertEqual(portfolio(), ("BLOCKED", True, MONTH_END, None, None, None, True))

        self.stage(MONTH_END, "loan_payment_allocation", parts, revision=2)
        revised = uuid4()
        self.assertIn("SOURCE_LOAD", decide(revised)["blocking_rule_codes"])
        replay = decide(initial)
        self.assertEqual((replay["decision"], replay["status"], replay["inserted"]), ("BLOCKED", "REPLAYED", 0))
        self.assertEqual(pointer(), [(revised, "BLOCKED", True, trusted, *trusted_snapshots)])
        self.assertEqual(portfolio(), ("BLOCKED", True, MONTH_END, 160, 0, 0, False))

    def check_executive_publication(self, loan, fx):
        dates = dict(daily_account_balance=MONTH_END, loan=MONTH_END, fx_rate=FRIDAY)

        def decide(identity):
            return decide_executive(self.conn, identity, MONTH_END, self.source, self.source, dates)

        def pointer():
            return self.conn.execute("""
                SELECT latest_decision_id, latest_decision, freshness_warning, trusted_decision_id,
                       daily_account_balance_snapshot_id, loan_snapshot_id, fx_rate_snapshot_id
                FROM audit.executive_publication_pointer WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        def trusted_deposits():
            return self.conn.execute("""
                SELECT total_deposits_try FROM audit.executive_trusted_deposits
                WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        def trusted_loans():
            return self.conn.execute("""
                SELECT gross_loan_balance_try FROM audit.executive_trusted_kpis
                WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        def trusted_risk():
            return self.conn.execute("""
                SELECT par30_balance_try, par30_balance_try / nullif(gross_loan_balance_try, 0),
                       npl_balance_try, npl_balance_try / nullif(gross_loan_balance_try, 0)
                FROM audit.executive_trusted_kpis WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        def growth_balances():
            return self.conn.execute("""
                SELECT previous_trusted_as_of_date, previous_deposits_try,
                       current_growth_loan_balance_try, previous_growth_loan_balance_try
                FROM audit.executive_trusted_kpis WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        self.assertEqual(pointer(), [])
        missing = uuid4()
        self.assertIn("SOURCE_LOAD", decide(missing)["blocking_rule_codes"])
        self.assertEqual(pointer(), [(missing, "BLOCKED", True, None, None, None, None)])
        self.assertEqual(trusted_deposits(), [(None,)])
        self.assertEqual(trusted_loans(), [(None,)])
        self.assertEqual(trusted_risk(), [(None, None, None, None)])
        self.assertEqual(growth_balances(), [(None, None, None, None)])
        with self.assertRaisesRegex(ValueError, "shared calendar month-end"):
            decide_executive(self.conn, uuid4(), MONTH_END, self.source, self.source,
                             dict(dates, daily_account_balance=FRIDAY))
        load_account(self.conn, self.stage(FRIDAY, "account", [
            dict(account_id="SYN-EXEC-D", customer_id="SYN-C", currency_code="USD", product_code="SYN-DEMAND",
                 opened_at=str(FRIDAY), closed_at=None, account_status="ACTIVE", is_technical=False),
        ]), self.stage(FRIDAY, "account_branch_history", [
            dict(account_id="SYN-EXEC-D", branch_code="SYN-B01", valid_from=str(FRIDAY), valid_to=None),
        ]))
        balance = self.stage(MONTH_END, "daily_account_balance", [
            dict(account_id="SYN-EXEC-D", balance_date=str(MONTH_END), currency_code="USD",
                 ledger_balance=50, available_balance=50),
        ])
        load_account_balances(self.conn, balance)
        for feed, snapshot in zip(EXECUTIVE_FEEDS, (balance, loan, fx), strict=True):
            run, = self.conn.execute("SELECT pipeline_run_id FROM raw.snapshot WHERE snapshot_id=%s",
                                     (snapshot,)).fetchone()
            already_evaluated = set(PORTFOLIO_FEEDS.get(feed, ()))
            required = set(EXECUTIVE_FEEDS[feed]) | ({"ACC-004", "ACC-005", "ACC-006"}
                                                    if feed == "daily_account_balance" else set())
            if pending := sorted(required - already_evaluated):
                load_dq_results(self.conn, run, dates[feed], [
                    dict(rule_code=code, rule_version=1, records_evaluated=1, records_failed=0)
                    for code in pending
                ])

        trusted = uuid4()
        self.assertEqual(decide(trusted)["decision"], "PASS")
        trusted_snapshots = (UUID(balance), UUID(loan), fx)
        self.assertEqual(pointer(), [(trusted, "PASS", False, trusted, *trusted_snapshots)])
        self.assertEqual(trusted_deposits(), [(Decimal("100.00"),)])
        self.assertEqual(trusted_loans(), [(Decimal("160.00"),)])
        self.assertEqual(trusted_risk(), [(0, 0, 0, 0)])
        self.assertEqual(growth_balances(), [(None, None, 160, None)])
        with self.conn.transaction(force_rollback=True):
            late = decide_executive(self.conn, uuid4(), MONTH_END + timedelta(days=2),
                                    self.source, self.source, dates)
            self.assertEqual(late["decision"], "PASS")
            self.assertEqual(trusted_deposits(), [(100,)])
            self.assertEqual(growth_balances(), [(None, None, 160, None)])
        with self.conn.transaction(force_rollback=True):
            for days_past_due, expected in (
                (29, (0, 0, 0, 0)), (30, (160, 1, 0, 0)),
                (89, (160, 1, 0, 0)), (90, (160, 1, 160, 1)),
            ):
                self.conn.execute("""
                    UPDATE dw.fact_loan_snapshot_monthly
                    SET past_due_principal_original=20, days_past_due=%s WHERE load_batch_id=%s
                """, (days_past_due, loan))
                self.assertEqual(trusted_risk(), [expected])
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly
                SET outstanding_principal_original=0, past_due_principal_original=0, days_past_due=0
                WHERE load_batch_id=%s
            """, (loan,))
            self.assertEqual(trusted_risk(), [(0, None, 0, None)])
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly SET loan_status='WRITTEN_OFF' WHERE load_batch_id=%s
            """, (loan,))
            self.assertEqual(trusted_risk(), [(None, None, None, None)])
            self.assertEqual(growth_balances(), [(None, None, 0, None)])
        decide_executive(self.conn, uuid4(), MONTH_END, self.source, self.source + "-other-fx", dates)
        self.assertEqual(pointer(), [(trusted, "PASS", False, trusted, *trusted_snapshots)])
        with self.conn.transaction(force_rollback=True), tempfile.TemporaryDirectory() as directory:
            catalogue = yaml.safe_load((META / "data_quality_rules.yml").read_text(encoding="utf-8"))
            template = next(rule for rule in catalogue["rules"] if rule["id"] == "REC-006")
            product = "mart_executive_kpi_monthly"
            catalogue["rules"] = [dict(template, id="REC-998", target=product, affected_products=[product])]
            extra_rule = Path(directory) / "rules.yml"
            extra_rule.write_text(yaml.safe_dump(catalogue), encoding="utf-8")
            load_dq_rules(self.conn, extra_rule)
            self.assertEqual(decide(uuid4())["blocking_rule_codes"], ["REC-998"])
            self.assertEqual(trusted_loans(), [(Decimal("160.00"),)])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly SET fx_rate_to_try=3 WHERE load_batch_id=%s
            """, (loan,))
            self.assertEqual(trusted_loans(), [(None,)])
            self.assertEqual(trusted_risk(), [(None, None, None, None)])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_account_balance_daily SET fx_rate_to_try=3 WHERE load_batch_id=%s
            """, (balance,))
            self.assertEqual(trusted_deposits(), [(None,)])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_account_balance_daily
                SET fx_rate_type_code=NULL, fx_rate_to_try=1, fx_rate_date_key=balance_date_key
                WHERE load_batch_id=%s
            """, (balance,))
            self.assertEqual(trusted_deposits(), [(None,)])
            self.assertEqual(decide(uuid4())["blocking_rule_codes"], ["SOURCE_LOAD"])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("DELETE FROM dw.fact_account_balance_daily WHERE load_batch_id=%s", (balance,))
            self.conn.execute("DELETE FROM dw.fact_loan_snapshot_monthly WHERE load_batch_id=%s", (loan,))
            blocked = uuid4()
            self.assertEqual(decide(blocked)["blocking_rule_codes"], ["REC-002", "REC-004"])
            expected = [(blocked, "BLOCKED", True, trusted, *trusted_snapshots)]
            self.assertEqual(pointer(), expected)
            self.assertEqual(trusted_loans(), [(None,)])
            replay = decide(missing)
            self.assertEqual((replay["decision"], replay["status"], replay["inserted"]), ("BLOCKED", "REPLAYED", 0))
            self.assertEqual(pointer(), expected)

        self.check_branch_publication()

    def check_branch_publication(self):
        dates = dict.fromkeys(BRANCH_FEEDS, FRIDAY) | dict(daily_account_balance=MONTH_END, loan=MONTH_END,
                                                         branch=MONTH_END)

        def decide(identity):
            return decide_branch(self.conn, identity, MONTH_END, self.source, self.source, dates)

        def pointer():
            return self.conn.execute("""
                SELECT latest_decision_id, latest_decision, freshness_warning, trusted_decision_id,
                       trusted_decision, daily_account_balance_snapshot_id, loan_snapshot_id,
                       fx_rate_snapshot_id, branch_snapshot_id, account_snapshot_id,
                       account_branch_history_snapshot_id
                FROM audit.branch_publication_pointer WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        self.assertEqual(pointer(), [])
        missing = uuid4()
        self.assertIn("SOURCE_LOAD", decide(missing)["blocking_rule_codes"])
        self.assertEqual(pointer(), [(missing, "BLOCKED", True, None, None, *([None] * 6))])
        with self.assertRaisesRegex(ValueError, "paired account extracts"):
            decide_branch(self.conn, uuid4(), MONTH_END, self.source, self.source,
                          dict(dates, account_branch_history=MONTH_END))
        branch_rows = [
            dict(branch_code=code, region_code="SYN-R1", valid_from=str(start), valid_to=None)
            for code, start in (("SYN-B01", FRIDAY), ("SYN-B02", MONTH_END))
        ]
        branches = self.stage(MONTH_END, "branch", branch_rows)
        load_catalogue(self.conn, branches, META, "branch")

        snapshots = {}
        for feed, required in BRANCH_FEEDS.items():
            run, snapshots[feed] = self.conn.execute("""
                SELECT pipeline_run_id, snapshot_id FROM raw.snapshot
                WHERE dataset_code=%s AND source_system=%s AND source_extract_date=%s
            """, (f"src_{feed}", self.source, dates[feed])).fetchone()
            pending = set(required) - set(EXECUTIVE_FEEDS.get(feed, ())) - {"ACC-004"}
            if pending:
                load_dq_results(self.conn, run, dates[feed], [
                    dict(rule_code=code, rule_version=1, records_evaluated=1, records_failed=0)
                    for code in sorted(pending)
                ])
        trusted = uuid4()
        self.assertEqual(decide(trusted)["decision"], "PASS")
        evidence, = self.conn.execute("SELECT evidence FROM audit.publish_decision WHERE decision_id=%s",
                                     (trusted,)).fetchone()
        self.assertEqual({feed: evidence[f"src_{feed}"]["snapshot"] for feed in BRANCH_FEEDS},
                         {feed: str(snapshot) for feed, snapshot in snapshots.items()})
        trusted_snapshots = tuple(snapshots[feed] for feed in (
            "daily_account_balance", "loan", "fx_rate", "branch", "account", "account_branch_history",
        ))
        published = [(trusted, "PASS", False, trusted, "PASS", *trusted_snapshots)]
        self.assertEqual(pointer(), published)
        other_fx = decide_branch(self.conn, uuid4(), MONTH_END, self.source, self.source + "-other-fx", dates)
        self.assertEqual(other_fx["decision"], "BLOCKED")
        self.assertEqual(pointer(), published)

        with self.conn.transaction(force_rollback=True), tempfile.TemporaryDirectory() as directory:
            catalogue = yaml.safe_load((META / "data_quality_rules.yml").read_text(encoding="utf-8"))
            template = next(rule for rule in catalogue["rules"] if rule["id"] == "REF-009")
            catalogue["rules"] = [dict(template, id="REF-998", target="src_branch",
                                       affected_products=["mart_branch_performance_monthly"])]
            rule_file = Path(directory) / "rules.yml"
            rule_file.write_text(yaml.safe_dump(catalogue), encoding="utf-8")
            load_dq_rules(self.conn, rule_file)
            run, = self.conn.execute("SELECT pipeline_run_id FROM raw.snapshot WHERE snapshot_id=%s",
                                     (branches,)).fetchone()
            load_dq_results(self.conn, run, MONTH_END, [
                dict(rule_code="REF-998", rule_version=1, records_evaluated=1000, records_failed=1),
            ])
            warn = uuid4()
            self.assertEqual(decide(warn)["warning_rule_codes"], ["REF-998"])
            self.assertEqual(pointer(), [(warn, "WARN", False, warn, "WARN", *trusted_snapshots)])

        with self.conn.transaction(force_rollback=True):
            next_month = MONTH_END + timedelta(days=1)
            revised_branch = dict(branch_rows[0], region_code="SYN-R2", valid_from=str(next_month))
            later_catalogue = self.stage(next_month, "branch", [
                dict(branch_rows[0], valid_to=str(next_month)), branch_rows[1], revised_branch,
            ])
            load_catalogue(self.conn, later_catalogue, META, "branch")
            self.assertEqual(decide(uuid4())["decision"], "PASS")

        for feed, fact in (("daily_account_balance", "fact_account_balance_daily"),
                           ("loan", "fact_loan_snapshot_monthly")):
            with self.subTest(feed=feed), self.conn.transaction(force_rollback=True):
                self.conn.execute(f"""
                    UPDATE dw.{fact} SET branch_key=(SELECT branch_key FROM dw.dim_branch
                                                    WHERE source_system=%s AND branch_code='SYN-B02')
                    WHERE load_batch_id=%s
                """, (self.source, snapshots[feed]))
                blocked = decide(uuid4())
                self.assertEqual(blocked["blocking_rule_codes"], ["REF-002"])
                evidence, = self.conn.execute("SELECT evidence FROM audit.publish_decision WHERE decision_id=%s",
                                             (blocked["decision_id"],)).fetchone()
                self.assertTrue(evidence["src_branch"]["ref_002_discrepancy"])

        with self.conn.transaction(force_rollback=True):
            self.conn.execute("DELETE FROM dw.fact_account_balance_daily WHERE load_batch_id=%s",
                              (snapshots["daily_account_balance"],))
            self.conn.execute("DELETE FROM dw.fact_loan_snapshot_monthly WHERE load_batch_id=%s", (snapshots["loan"],))
            self.assertEqual(decide(uuid4())["blocking_rule_codes"], ["REC-002", "REC-004"])

        with self.conn.transaction(force_rollback=True):
            history = self.stage(FRIDAY, "account_branch_history", [
                dict(account_id="SYN-EXEC-D", branch_code="SYN-B01", valid_from=str(FRIDAY), valid_to=None),
            ], revision=2)
            blocked = decide(uuid4())
            self.assertIn("SOURCE_LOAD", blocked["blocking_rule_codes"])
            evidence, = self.conn.execute("SELECT evidence FROM audit.publish_decision WHERE decision_id=%s",
                                         (blocked["decision_id"],)).fetchone()
            self.assertEqual(evidence["src_account_branch_history"]["snapshot"], history)
            self.assertFalse(evidence["src_account_branch_history"]["loaded"])

        revised_branches = self.stage(MONTH_END, "branch", branch_rows, revision=2)
        blocked = uuid4()
        self.assertIn("SOURCE_LOAD", decide(blocked)["blocking_rule_codes"])
        retained = [(blocked, "BLOCKED", True, trusted, "PASS", *trusted_snapshots)]
        self.assertEqual(pointer(), retained)
        replay = decide(trusted)
        self.assertEqual((replay["decision"], replay["status"], replay["inserted"]), ("PASS", "REPLAYED", 0))
        self.assertEqual(pointer(), retained)

        load_catalogue(self.conn, revised_branches, META, "branch")
        revised_run, = self.conn.execute("SELECT pipeline_run_id FROM raw.snapshot WHERE snapshot_id=%s",
                                         (revised_branches,)).fetchone()
        load_dq_results(self.conn, revised_run, MONTH_END, [
            dict(rule_code=code, rule_version=1, records_evaluated=2, records_failed=int(code == "REF-002"))
            for code in BRANCH_FEEDS["branch"]
        ])
        quality_block = uuid4()
        decision = decide(quality_block)
        self.assertEqual((decision["decision"], decision["blocking_rule_codes"]), ("BLOCKED", ["REF-002"]))
        self.assertEqual(pointer(), [(quality_block, "BLOCKED", True, trusted, "PASS", *trusted_snapshots)])

        ensure_dbt_built()
        quality_rows = self.conn.execute("""
            SELECT is_synthetic, evaluated_rule_count, publish_decision, blocking_rule_codes
            FROM analytics_test.kpi_010_data_quality_score
            WHERE pipeline_run_id=%s AND dataset_code='src_branch'
        """, (revised_run,)).fetchall()
        self.assertEqual(quality_rows, [(True, len(BRANCH_FEEDS["branch"]), "BLOCKED", ["REF-002"])])

    def test_payment_allocations_reconcile_and_keep_optional_transaction_and_fx_lineage(self):
        for kind, row in [
            ("channel", dict(channel_code="MOBILE", channel_class="DIGITAL", is_digital=True)),
            ("transaction_type", dict(transaction_type_code="SYN-TRANSFER", is_financial=True, is_kpi_eligible=True)),
        ]:
            key = self.stage(FRIDAY, kind, [dict(row, valid_from=str(FRIDAY), valid_to=None)])
            load_catalogue(self.conn, key, META, kind)
        load_account(self.conn, self.stage(FRIDAY, "account", [
            dict(account_id="SYN-A", customer_id="SYN-C", currency_code="USD", product_code="SYN-PERSONAL",
                 opened_at=str(FRIDAY), closed_at=None, account_status="ACTIVE", is_technical=False),
        ]), self.stage(FRIDAY, "account_branch_history", [
            dict(account_id="SYN-A", branch_code="SYN-B01", valid_from=str(FRIDAY), valid_to=None),
        ]))
        loan = dict(loan_id="SYN-L", customer_id="SYN-C", product_code="SYN-PERSONAL", branch_code="SYN-B01",
                    currency_code="USD", disbursement_date=str(FRIDAY), disbursed_principal=100,
                    maturity_date=str(MONTH_END), loan_status="ACTIVE")
        load_loan(self.conn, self.stage(FRIDAY, "loan", [loan]), self.stage(FRIDAY, "loan_status_event", [
            dict(loan_id="SYN-L", event_timestamp=f"{FRIDAY}T10:00:00+03:00",
                 event_type="DISBURSED", principal_writeoff=0),
        ]))
        schedule = [
            dict(loan_id="SYN-L", installment_no=number, due_date=str(MONTH_END),
                 scheduled_principal=85 if number == 1 else 15, scheduled_interest=5)
            for number in (1, 2)
        ]
        schedule_id = self.stage(FRIDAY, "loan_installment", schedule)
        self.rate(FRIDAY, 2)
        payments = self.stage(MONTH_END, "loan_payment", [
            dict(payment_id=key, loan_id="SYN-L", payment_date=str(MONTH_END), payment_total=amount,
                 currency_code="USD", channel_code="MOBILE", source_transaction_id=transaction)
            for key, amount, transaction in (("SYN-P1", 25.01, "SYN-T"), ("SYN-P2", 5, None))
        ])
        parts = [
            dict(payment_id=key, allocation_seq=seq, installment_no=installment,
                 principal_paid=principal, interest_paid=interest, fee_paid=fee)
            for key, seq, installment, principal, interest, fee in (
                ("SYN-P1", 1, 1, 10, 2, 1), ("SYN-P1", 2, 2, 10, 2, 0), ("SYN-P2", 1, 2, 5, 0, 0)
            )
        ]
        invalid = self.stage(MONTH_END, "loan_payment_allocation", [dict(parts[0], fee_paid=0.99), *parts[1:]])
        with self.assertRaisesRegex(DailyLoadError, "REC-005"):
            load_loan_payment_allocations(self.conn, payments, invalid)
        allocations = self.stage(MONTH_END, "loan_payment_allocation", parts, revision=2)
        with self.assertRaisesRegex(DailyLoadError, "Source transaction"):
            load_loan_payment_allocations(self.conn, payments, allocations)
        self.assertIsNone(self.conn.execute("""
            SELECT 1 FROM audit.loan_payment_allocation_fact_load WHERE source_system=%s
        """, (self.source,)).fetchone())
        load_transactions(self.conn, self.stage(MONTH_END, "transaction", [
            dict(transaction_id="SYN-T", account_id="SYN-A", customer_id="SYN-C",
                 transaction_timestamp=f"{MONTH_END}T10:00:00+03:00", transaction_type_code="SYN-TRANSFER",
                 channel_code="MOBILE", transaction_status="SUCCESS", currency_code="USD", amount=25.01,
                 direction="DEBIT", is_customer_initiated=True, original_transaction_id=None),
        ]))
        excess = self.stage(MONTH_END, "loan_payment_allocation", [
            dict(parts[0], principal_paid=8, fee_paid=3),
            dict(parts[1], principal_paid=12, interest_paid=0),
            parts[2],
        ], revision=3)
        with self.assertRaisesRegex(DailyLoadError, "overpaid"):
            load_loan_payment_allocations(self.conn, payments, excess)
        self.assertEqual(load_loan_payment_allocations(self.conn, payments, allocations)["inserted"], 3)
        query = """
            SELECT payment_id,allocation_seq,total_allocation_original,total_allocation_try,
                   fx_rate_date_key,source_transaction_id,account_key IS NOT NULL,
                   installment_snapshot_id::text,ctid::text
            FROM dw.fact_loan_payment_allocation WHERE source_system=%s ORDER BY payment_id,allocation_seq
        """
        stored = self.conn.execute(query, (self.source,)).fetchall()
        self.assertEqual([row[:-1] for row in stored], [
            ("SYN-P1", 1, 13, 26, 20250530, "SYN-T", True, str(schedule_id)),
            ("SYN-P1", 2, 12, 24, 20250530, "SYN-T", True, str(schedule_id)),
            ("SYN-P2", 1, 5, 10, 20250530, None, False, str(schedule_id)),
        ])
        self.rate(MONTH_END, 3)
        self.stage(FRIDAY, "loan_installment", [dict(schedule[0], due_date="2025-06-30"), schedule[1]], revision=2)
        replay = load_loan_payment_allocations(self.conn, payments, allocations)
        self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(self.conn.execute(query, (self.source,)).fetchall(), stored)
        discrepancies = """
            SELECT payment_id, expected_parts, actual_parts, payment_total, actual_total
            FROM audit.payment_allocation_discrepancy WHERE allocation_snapshot_id=%s
            ORDER BY payment_id
        """
        self.assertEqual(self.conn.execute(discrepancies, (allocations,)).fetchall(), [])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_loan_payment_allocation SET fee_paid_original=0.99
                WHERE load_batch_id=%s AND payment_id='SYN-P1' AND allocation_seq=1
            """, (allocations,))
            self.conn.execute("""
                DELETE FROM dw.fact_loan_payment_allocation
                WHERE load_batch_id=%s AND payment_id='SYN-P2'
            """, (allocations,))
            self.assertEqual(self.conn.execute(discrepancies, (allocations,)).fetchall(), [
                ("SYN-P1", 2, 2, Decimal("25.01"), Decimal("24.99")),
                ("SYN-P2", 1, None, Decimal("5"), None),
            ])
        with self.assertRaisesRegex(DailyLoadError, "already published"):
            load_loan_payment_allocations(self.conn, payments, invalid)

    def test_golden_kpi_002_synthetic_month_end_gross_loan_balance(self):
        ensure_dbt_built()
        monthly_view = """
            SELECT month_end, eligible_loan_count, gross_loan_balance_try, is_synthetic
            FROM analytics_test.kpi_002_monthly_gross_loan_balance
            WHERE source_system=%s
        """
        self.assertEqual(self.conn.execute(monthly_view, (self.source,)).fetchall(), [])
        loans = [
            dict(loan_id=key, customer_id="SYN-C", product_code="SYN-PERSONAL", branch_code="SYN-B01",
                 currency_code=code, disbursement_date=str(FRIDAY), disbursed_principal=principal,
                 maturity_date=str(MONTH_END), loan_status="ACTIVE")
            for key, code, principal in (
                ("SYN-A", "USD", 100), ("SYN-B", "TRY", 100), ("SYN-CLOSED", "TRY", 50), ("SYN-D", "TRY", 150),
            )
        ]
        initial = self.stage(FRIDAY, "loan", loans)
        origination = self.stage(FRIDAY, "loan_status_event", [
            dict(loan_id=row["loan_id"], event_timestamp=f"{FRIDAY}T10:00:00+03:00",
                 event_type="DISBURSED", principal_writeoff=0)
            for row in loans
        ])
        load_loan(self.conn, initial, origination)
        with self.assertRaisesRegex(DailyLoadError, "month-end"):
            load_loan_monthly(self.conn, initial)
        initial_schedule = self.stage(FRIDAY, "loan_installment", [
            dict(loan_id=row["loan_id"], installment_no=1, due_date=str(MONTH_END),
                 scheduled_principal=row["disbursed_principal"], scheduled_interest=5)
            for row in loans
        ])
        initial_payments = self.stage(FRIDAY, "loan_payment", [])
        initial_allocations = self.stage(FRIDAY, "loan_payment_allocation", [])
        closing_loans = [loans[0], dict(loans[1], loan_status="WRITTEN_OFF"),
                         dict(loans[2], loan_status="CLOSED"), loans[3]]
        end = self.stage(MONTH_END, "loan", closing_loans)
        terminal = self.stage(MONTH_END, "loan_status_event", [
            dict(loan_id="SYN-B", event_timestamp=f"{MONTH_END}T23:30:00+03:00",
                 event_type="WRITE_OFF", principal_writeoff=90),
            dict(loan_id="SYN-CLOSED", event_timestamp=f"{MONTH_END}T16:00:00+03:00",
                 event_type="CLOSED", principal_writeoff=0),
        ])
        load_loan(self.conn, end, terminal)
        with self.assertRaisesRegex(DailyLoadError, "Missing or unreconciled"):
            load_loan_monthly(self.conn, end)
        month_schedule = self.stage(MONTH_END, "loan_installment", [])
        payments = [
            dict(payment_id=payment, loan_id=loan, payment_date=str(MONTH_END), payment_total=total,
                 currency_code=currency, channel_code="MOBILE", source_transaction_id=None)
            for payment, loan, total, currency in (
                ("SYN-P", "SYN-A", 26, "USD"), ("SYN-PW", "SYN-B", 12, "TRY"),
                ("SYN-PC", "SYN-CLOSED", 55, "TRY"), ("SYN-PT", "SYN-D", 35, "TRY"),
            )
        ]
        month_payments = self.stage(MONTH_END, "loan_payment", payments)
        parts = [
            dict(payment_id=payment, allocation_seq=1, installment_no=1,
                 principal_paid=principal, interest_paid=interest, fee_paid=fee)
            for payment, principal, interest, fee in (
                ("SYN-P", 20, 5, 1), ("SYN-PW", 10, 2, 0), ("SYN-PC", 50, 5, 0), ("SYN-PT", 30, 3, 2),
            )
        ]
        self.stage(MONTH_END, "loan_payment_allocation", [dict(parts[0], principal_paid=19), *parts[1:]])
        with self.assertRaisesRegex(DailyLoadError, "REC-005"):
            load_loan_monthly(self.conn, end)
        # Payment still reconciles to 12 TRY, but the write-off leaves 1 TRY outstanding.
        residual = [parts[0], dict(parts[1], principal_paid=9, fee_paid=1), *parts[2:]]
        self.stage(MONTH_END, "loan_payment_allocation", residual, revision=2)
        with self.assertRaisesRegex(DailyLoadError, "REC-004: Principal, write-off and status do not reconcile"):
            load_loan_monthly(self.conn, end)
        self.assertIsNone(self.conn.execute(
            "SELECT 1 FROM audit.loan_monthly_fact_load WHERE snapshot_id=%s", (end,)
        ).fetchone())
        allocations = self.stage(MONTH_END, "loan_payment_allocation", parts, revision=3)
        with self.assertRaisesRegex(DailyLoadError, "REF-008"):
            load_loan_monthly(self.conn, end)
        first_fx = self.rate(FRIDAY, 2)

        # Publish the next day's closure and payment before loading the historical May fact.
        next_day = MONTH_END + timedelta(days=1)
        branches = self.stage(next_day, "branch", [
            dict(branch_code=code, region_code="SYN-R1", valid_from=str(start), valid_to=None)
            for code, start in (("SYN-B01", FRIDAY), ("SYN-B02", next_day))
        ])
        load_catalogue(self.conn, branches, META, "branch")
        next_loans = [dict(loans[0], loan_status="CLOSED", branch_code="SYN-B02"), *closing_loans[1:]]
        next_snapshot = self.stage(next_day, "loan", next_loans)
        next_events = self.stage(next_day, "loan_status_event", [
            dict(loan_id="SYN-A", event_timestamp=f"{next_day}T00:30:00+03:00",
                 event_type="CLOSED", principal_writeoff=0),
        ])
        self.assertEqual(load_loan(self.conn, next_snapshot, next_events)["inserted"], 1)
        self.stage(next_day, "loan_installment", [])
        self.stage(next_day, "loan_payment", [
            dict(payments[0], payment_id="SYN-P-JUNE", payment_date=str(next_day), payment_total=80),
        ])
        self.stage(next_day, "loan_payment_allocation", [
            dict(parts[0], payment_id="SYN-P-JUNE", principal_paid=80, interest_paid=0, fee_paid=0),
        ])
        with self.assertRaisesRegex(DailyLoadError, "month-end"):
            load_loan_monthly(self.conn, next_snapshot)
        self.assertEqual(load_loan_monthly(self.conn, end),
                         dict(snapshot_id=end, status="LOADED", matched=4, inserted=4))
        query = """
            SELECT l.loan_id,f.loan_status,outstanding_principal_original,outstanding_principal_try,
                   past_due_principal_original,days_past_due,is_written_off,f.fx_rate_date_key,
                   accrued_interest_original,l.is_current,f.loan_key,f.load_batch_id,f.source_record_no,
                   f.loaded_at,f.ctid::text,b.branch_code,x.load_batch_id::text
            FROM dw.fact_loan_snapshot_monthly f JOIN dw.dim_loan l USING (loan_key)
            JOIN dw.dim_branch b USING (branch_key)
            LEFT JOIN dw.fact_fx_rate_daily x ON (x.rate_date_key,x.currency_key,x.rate_type_code)
                                             = (f.fx_rate_date_key,f.currency_key,f.fx_rate_type_code)
            WHERE f.load_batch_id=%s ORDER BY f.source_record_no
        """
        published = self.conn.execute(query, (end,)).fetchall()
        self.assertEqual([row[:10] for row in published], [
            ("SYN-A", "ACTIVE", 80, 160, 0, 0, False, 20250530, None, False),
            ("SYN-B", "WRITTEN_OFF", 0, 0, 0, 0, True, 20250531, None, True),
            ("SYN-CLOSED", "CLOSED", 0, 0, 0, 0, False, 20250531, None, True),
            ("SYN-D", "ACTIVE", 120, 120, 0, 0, False, 20250531, None, True),
        ])
        self.assertEqual([row[-2] for row in published], ["SYN-B01"] * 4)
        self.assertEqual([row[-1] for row in published], [first_fx, None, None, None])
        aggregate = """
            SELECT array_agg(l.loan_id ORDER BY l.loan_id),
                   sum(f.outstanding_principal_original) FILTER (WHERE c.currency_code='USD'),
                   sum(f.outstanding_principal_original) FILTER (WHERE c.currency_code='TRY'),
                   sum(f.outstanding_principal_try)
            FROM dw.fact_loan_snapshot_monthly f
            JOIN dw.dim_loan l USING (loan_key)
            JOIN dw.dim_date d ON d.date_key=f.snapshot_date_key
            JOIN dw.dim_currency c USING (currency_key)
            WHERE l.source_system=%s AND d.full_date=%s AND d.is_month_end
              AND f.loan_status='ACTIVE' AND NOT f.is_written_off
        """
        # (USD 100 - 20) × 2 + (TRY 150 - 30) = TRY 280.00.
        expected = (["SYN-A", "SYN-D"], Decimal("80.00"), Decimal("120.00"), Decimal("280.00"))
        self.assertEqual(self.conn.execute(aggregate, (self.source, MONTH_END)).fetchone(), expected)
        expected_months = [(MONTH_END, 2, Decimal("280.00"), True)]
        self.assertEqual(self.conn.execute(monthly_view, (self.source,)).fetchall(), expected_months)
        inputs = """
            SELECT input_snapshot_id::text FROM audit.loan_monthly_fact_input
            WHERE load_batch_id=%s ORDER BY input_snapshot_id
        """
        pinned = self.conn.execute(inputs, (end,)).fetchall()
        expected_inputs = (origination, initial_schedule, initial_payments, initial_allocations,
                           end, terminal, month_schedule, month_payments, allocations)
        self.assertCountEqual(pinned, [(key,) for key in expected_inputs])
        self.rate(MONTH_END, 3)
        self.stage(MONTH_END, "loan_payment_allocation", [dict(parts[0], principal_paid=18), *parts[1:]], revision=4)
        replay = load_loan_monthly(self.conn, end)
        self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(self.conn.execute(query, (end,)).fetchall(), published)
        self.assertEqual(self.conn.execute(inputs, (end,)).fetchall(), pinned)
        self.assertEqual(self.conn.execute(aggregate, (self.source, MONTH_END)).fetchone(), expected)
        self.assertEqual(self.conn.execute(monthly_view, (self.source,)).fetchall(), expected_months)
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_002_gross_loan_balance_reconciliation.sql"
        ).read_text(encoding="utf-8")
        mart_discrepancies = f"""
            SELECT month_end, expected_loan_count, mart_loan_count,
                   expected_principal_try, mart_principal_try, mart_row_count
            FROM ({compiled_test}) AS rec WHERE source_system=%s ORDER BY month_end
        """
        self.assertEqual(self.conn.execute(mart_discrepancies, (self.source,)).fetchall(), [])
        june_end = date(2025, 6, 30)
        with self.conn.transaction(force_rollback=True), psycopg.ClientCursor(self.conn) as cursor:
            for scenario, day, count, amount, copies, differences in (
                ("tolerance boundary", MONTH_END, 2, Decimal("280.01"), 1, []),
                ("amount mismatch", MONTH_END, 2, Decimal("280.02"), 1,
                 [(MONTH_END, 2, 2, 280, Decimal("280.02"), 1)]),
                ("count mismatch", MONTH_END, 1, Decimal("280.00"), 1,
                 [(MONTH_END, 2, 1, 280, 280, 1)]),
                ("null principal", MONTH_END, 2, None, 1,
                 [(MONTH_END, 2, 2, 280, None, 1)]),
                ("missing and unexpected months", june_end, 2, Decimal("280.00"), 1,
                 [(MONTH_END, 2, None, 280, None, None), (june_end, None, 2, None, 280, 1)]),
                ("duplicate month", MONTH_END, 2, Decimal("280.00"), 2,
                 [(MONTH_END, 2, 2, 280, 280, 2)] * 2),
            ):
                with self.subTest(scenario=scenario):
                    cursor.execute("""
                        CREATE OR REPLACE VIEW analytics_test.kpi_002_monthly_gross_loan_balance AS
                        SELECT true AS is_synthetic, %s::text AS source_system, %s::date AS month_end,
                               %s::bigint AS eligible_loan_count, %s::numeric AS gross_loan_balance_try
                        FROM generate_series(1, %s)
                    """, (self.source, day, count, amount, copies))
                    self.assertEqual(self.conn.execute(mart_discrepancies, (self.source,)).fetchall(), differences)
        self.assertEqual(self.conn.execute(monthly_view, (self.source,)).fetchall(), expected_months)
        discrepancies = """
            SELECT currency_code, expected_count, actual_count, expected_original, actual_original,
                   expected_try, actual_try
            FROM audit.loan_principal_discrepancy WHERE snapshot_id=%s ORDER BY currency_code
        """
        self.assertEqual(self.conn.execute(discrepancies, (end,)).fetchall(), [])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly SET outstanding_principal_original=120.01
                WHERE load_batch_id=%s AND source_record_no=4
            """, (end,))
            self.assertEqual(self.conn.execute(discrepancies, (end,)).fetchall(), [])
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly SET outstanding_principal_original=120.02
                WHERE load_batch_id=%s AND source_record_no=4
            """, (end,))
            self.assertEqual(self.conn.execute(discrepancies, (end,)).fetchall(), [
                ("TRY", 3, 3, 120, Decimal("120.02"), 120, Decimal("120.02")),
            ])
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly SET fx_rate_to_try=3
                WHERE load_batch_id=%s AND source_record_no=1
            """, (end,))
            self.conn.execute("""
                DELETE FROM dw.fact_loan_snapshot_monthly
                WHERE load_batch_id=%s AND source_record_no=3
            """, (end,))
            self.assertEqual(self.conn.execute(discrepancies, (end,)).fetchall(), [
                ("TRY", 3, 2, 120, Decimal("120.02"), 120, Decimal("120.02")),
                ("USD", 1, 1, 80, 80, 160, 240),
            ])

    def test_golden_kpi_003_synthetic_month_end_loan_to_deposit_ratio(self):
        # Build the views before inserting fixtures that remain in the rollback-only transaction.
        ensure_dbt_built()
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_003_loan_to_deposit_reconciliation.sql"
        ).read_text(encoding="utf-8")

        def differences():
            return self.conn.execute(f"""
                SELECT month_end, expected_principal_try, mart_principal_try,
                       expected_deposits_try, mart_deposits_try, expected_ratio, mart_ratio, mart_row_count
                FROM ({compiled_test}) AS rec WHERE source_system=%s ORDER BY month_end
            """, (self.source,)).fetchall()

        accounts = [
            dict(account_id=key, customer_id="SYN-C", currency_code=code, product_code=product_code,
                 opened_at=str(FRIDAY), closed_at=None, account_status="ACTIVE", is_technical=technical)
            for key, code, product_code, technical in (
                ("SYN-D-USD", "USD", "SYN-DEMAND", False), ("SYN-D-TRY", "TRY", "SYN-DEMAND", False),
                ("SYN-TECH", "TRY", "SYN-DEMAND", True), ("SYN-LOAN-ACCOUNT", "TRY", "SYN-PERSONAL", False),
            )
        ]
        history = [
            dict(account_id=row["account_id"], branch_code="SYN-B01", valid_from=str(FRIDAY), valid_to=None)
            for row in accounts
        ]
        for day in (FRIDAY, MONTH_END):
            load_account(self.conn, self.stage(day, "account", accounts),
                         self.stage(day, "account_branch_history", history))
        # Publish a later USD account closure before loading its historical balance.
        closure = date(2025, 6, 1)
        closed_accounts = [dict(accounts[0], account_status="CLOSED", closed_at=str(closure)), *accounts[1:]]
        closed_history = [dict(history[0], valid_to=str(closure)), *history[1:]]
        self.assertEqual(load_account(self.conn, self.stage(closure, "account", closed_accounts),
                                      self.stage(closure, "account_branch_history", closed_history))["closed"], 1)
        self.rate(FRIDAY - timedelta(days=1), 1.5)
        self.rate(FRIDAY, 2)
        self.rate(closure + timedelta(days=1), 4)
        loans = [
            dict(loan_id=f"SYN-L-{code}", customer_id="SYN-C", product_code="SYN-PERSONAL",
                 branch_code="SYN-B01", currency_code=code, disbursement_date=str(MONTH_END),
                 disbursed_principal=100, maturity_date="2025-06-30", loan_status="ACTIVE")
            for code in ("USD", "TRY")
        ]
        loan_snapshot = self.stage(MONTH_END, "loan", loans)
        load_loan(self.conn, loan_snapshot, self.stage(MONTH_END, "loan_status_event", [
            dict(loan_id=row["loan_id"], event_timestamp=f"{MONTH_END}T10:00:00+03:00",
                 event_type="DISBURSED", principal_writeoff=0)
            for row in loans
        ]))
        self.stage(MONTH_END, "loan_installment", [
            dict(loan_id=row["loan_id"], installment_no=1, due_date=row["maturity_date"],
                 scheduled_principal=100, scheduled_interest=5)
            for row in loans
        ])
        self.stage(MONTH_END, "loan_payment", [])
        self.stage(MONTH_END, "loan_payment_allocation", [])
        self.assertEqual(load_loan_monthly(self.conn, loan_snapshot)["inserted"], 2)

        query = """
            WITH report AS (
                SELECT date_key, full_date, %s::text AS source_system FROM dw.dim_date
                WHERE full_date=%s AND is_month_end
            ), loans AS (
                SELECT sum(f.outstanding_principal_try) AS principal
                FROM dw.fact_loan_snapshot_monthly f JOIN dw.dim_loan l USING (loan_key)
                JOIN report r ON (r.date_key,r.source_system)=(f.snapshot_date_key,l.source_system)
                WHERE f.loan_status='ACTIVE' AND NOT f.is_written_off
            ), deposits AS (
                SELECT sum(f.ledger_balance_try) AS balance
                FROM dw.fact_account_balance_daily f JOIN dw.dim_account a USING (account_key)
                JOIN dw.dim_product p USING (product_key)
                JOIN report r ON (r.date_key,r.source_system)=(f.balance_date_key,a.source_system)
                WHERE a.account_status='ACTIVE' AND NOT a.is_technical_account
                  AND a.open_date <= r.full_date AND (a.close_date IS NULL OR r.full_date < a.close_date)
                  AND p.product_domain='DEPOSIT'
            )
            SELECT principal, balance, principal / NULLIF(balance, 0) FROM loans CROSS JOIN deposits
        """

        def result(day=MONTH_END, source=None):
            return self.conn.execute(query, (source or self.source, day)).fetchone()

        def report(day=MONTH_END, source=None):
            return self.conn.execute("""
                SELECT gross_loan_balance_try, total_deposits_try, loan_to_deposit_ratio, is_synthetic
                FROM analytics_test.kpi_003_monthly_loan_to_deposit_ratio
                WHERE source_system=%s AND month_end=%s
            """, (source or self.source, day)).fetchall()

        def balance(day, account, amount, currency="TRY"):
            return dict(account_id=account, balance_date=str(day), currency_code=currency,
                        ledger_balance=amount, available_balance=amount)

        june_end = date(2025, 6, 30)
        other_dates = [
            balance(FRIDAY, "SYN-D-TRY", 700),
            balance(june_end, "SYN-D-TRY", 900),
        ]
        excluded = [balance(MONTH_END, "SYN-TECH", 1000), balance(MONTH_END, "SYN-LOAN-ACCOUNT", 2000)]
        # Isolate denominator cases while keeping the same published May loan population.
        with self.conn.transaction(force_rollback=True):
            snapshot = self.stage(june_end, "daily_account_balance", other_dates + excluded)
            self.assertEqual(load_account_balances(self.conn, snapshot)["inserted"], 4)
            self.assertEqual(result(), (Decimal("300.00"), None, None))
            self.assertEqual(report(), [(Decimal("300.00"), None, None, True)])
            self.assertEqual(differences(), [])
        with self.conn.transaction(force_rollback=True):
            snapshot = self.stage(MONTH_END, "daily_account_balance", [balance(MONTH_END, "SYN-D-TRY", 0)])
            self.assertEqual(load_account_balances(self.conn, snapshot)["inserted"], 1)
            self.assertEqual(result(), (Decimal("300.00"), Decimal("0.00"), None))
            self.assertEqual(report(), [(Decimal("300.00"), Decimal("0.00"), None, True)])
            self.assertEqual(differences(), [])

        balance_snapshot = self.stage(june_end, "daily_account_balance", other_dates + excluded + [
            balance(MONTH_END, "SYN-D-USD", 50, "USD"), balance(MONTH_END, "SYN-D-TRY", 100),
        ])
        self.assertEqual(load_account_balances(self.conn, balance_snapshot)["inserted"], 6)
        # (USD 100 × 2 + TRY 100) / (USD 50 × 2 + TRY 100) = 1.50.
        expected = (Decimal("300.00"), Decimal("200.00"), Decimal("1.50"))
        self.assertEqual(result(), expected)
        self.assertEqual(result(FRIDAY), (None, None, None))
        self.assertEqual(result(june_end), (None, Decimal("900.00"), None))
        self.assertEqual(result(source=self.source + "-OTHER"), (None, None, None))
        self.assertEqual(report(), [(*expected, True)])
        self.assertEqual(report(FRIDAY), [])
        self.assertEqual(report(june_end), [(None, Decimal("900.00"), None, True)])
        self.assertEqual(report(source=self.source + "-OTHER"), [])
        for loader, snapshot in ((load_loan_monthly, loan_snapshot), (load_account_balances, balance_snapshot)):
            replay = loader(self.conn, snapshot)
            self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(result(), expected)
        self.assertEqual(report(), [(*expected, True)])
        self.assertEqual(differences(), [])

        ratio = Decimal("1.50")
        with self.conn.transaction(force_rollback=True), psycopg.ClientCursor(self.conn) as cursor:
            for scenario, day, principal, deposits, reported_ratio, copies, expected_differences in (
                ("tolerance boundaries", MONTH_END, Decimal("300.01"), Decimal("200.01"),
                 Decimal("1.50000001"), 1, []),
                ("principal mismatch", MONTH_END, Decimal("300.02"), 200, ratio, 1,
                 [(MONTH_END, 300, Decimal("300.02"), 200, 200, ratio, ratio, 1)]),
                ("deposit mismatch", MONTH_END, 300, Decimal("199.98"), ratio, 1,
                 [(MONTH_END, 300, 300, 200, Decimal("199.98"), ratio, ratio, 1)]),
                ("ratio mismatch", MONTH_END, 300, 200, Decimal("1.49999998"), 1,
                 [(MONTH_END, 300, 300, 200, 200, ratio, Decimal("1.49999998"), 1)]),
                ("missing ratio", MONTH_END, 300, 200, None, 1,
                 [(MONTH_END, 300, 300, 200, 200, ratio, None, 1)]),
                ("missing deposit", MONTH_END, 300, None, ratio, 1,
                 [(MONTH_END, 300, 300, 200, None, ratio, ratio, 1)]),
                ("missing principal", MONTH_END, None, 200, ratio, 1,
                 [(MONTH_END, 300, None, 200, 200, ratio, ratio, 1)]),
                ("missing and unexpected months", FRIDAY, 300, 200, ratio, 1,
                 [(FRIDAY, None, 300, None, 200, None, ratio, 1),
                  (MONTH_END, 300, None, 200, None, ratio, None, None)]),
                ("duplicate month", MONTH_END, 300, 200, ratio, 2,
                 [(MONTH_END, 300, 300, 200, 200, ratio, ratio, 2)] * 2),
            ):
                with self.subTest(scenario=scenario):
                    cursor.execute("""
                        CREATE OR REPLACE VIEW analytics_test.kpi_003_monthly_loan_to_deposit_ratio AS
                        SELECT true AS is_synthetic, %s::text AS source_system, %s::date AS month_end,
                               %s::numeric AS gross_loan_balance_try, %s::numeric AS total_deposits_try,
                               %s::numeric AS loan_to_deposit_ratio
                        FROM generate_series(1, %s)
                        UNION ALL
                        SELECT true, %s::text, %s::date, null::numeric, 900::numeric, null::numeric
                    """, (self.source, day, principal, deposits, reported_ratio, copies, self.source, june_end))
                    self.assertEqual(differences(), expected_differences)
        self.assertEqual(report(), [(*expected, True)])
        self.assertEqual(differences(), [])

    def test_golden_kpi_004_synthetic_month_end_par30(self):
        ensure_dbt_built()
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_004_par30_reconciliation.sql"
        ).read_text(encoding="utf-8")
        june_end = date(2025, 6, 30)
        future_due = date(2025, 7, 30)
        contracts = (
            ("SYN-29", "TRY", 150, date(2025, 6, 1)),
            ("SYN-30", "USD", 100, MONTH_END),
            ("SYN-CURRENT", "TRY", 30, future_due),
            ("SYN-WRITE-OFF", "TRY", 40, MONTH_END),
        )
        loans = [
            dict(loan_id=key, customer_id="SYN-C", product_code="SYN-PERSONAL", branch_code="SYN-B01",
                 currency_code=currency, disbursement_date=str(FRIDAY), disbursed_principal=principal,
                 maturity_date=str(future_due if key == "SYN-30" else due), loan_status="ACTIVE")
            for key, currency, principal, due in contracts
        ]
        schedule = [
            dict(loan_id=key, installment_no=1, due_date=str(due),
                 scheduled_principal=30 if key == "SYN-30" else principal, scheduled_interest=0)
            for key, _, principal, due in contracts
        ]
        schedule.append(dict(loan_id="SYN-30", installment_no=2, due_date=str(future_due),
                             scheduled_principal=70, scheduled_interest=0))
        initial_events = [
            dict(loan_id=row["loan_id"], event_timestamp=f"{FRIDAY}T10:00:00+03:00",
                 event_type="DISBURSED", principal_writeoff=0)
            for row in loans
        ]
        final_loans = [*loans[:3], dict(loans[3], loan_status="WRITTEN_OFF")]
        final_events = [dict(loan_id="SYN-WRITE-OFF", event_timestamp=f"{june_end}T16:00:00+03:00",
                             event_type="WRITE_OFF", principal_writeoff=40)]
        payments = [dict(payment_id="SYN-PARTIAL", loan_id="SYN-30", payment_date=str(june_end),
                         payment_total=10, currency_code="USD", channel_code="MOBILE", source_transaction_id=None)]
        allocations = [dict(payment_id="SYN-PARTIAL", allocation_seq=1, installment_no=1,
                            principal_paid=10, interest_paid=0, fee_paid=0)]
        # May 31 uses the preceding business-day MID rate, which differs from June's rate.
        self.rate(FRIDAY, 1.5)
        self.rate(june_end, 2)
        published = {}
        # Each day has an extract set. Only new schedules, payments and allocations have rows.
        for offset in range((june_end - FRIDAY).days + 1):
            day = FRIDAY + timedelta(days=offset)
            first, last = day == FRIDAY, day == june_end
            snapshot = self.stage(day, "loan", final_loans if last else loans)
            events = initial_events if first else final_events if last else []
            load_loan(self.conn, snapshot, self.stage(day, "loan_status_event", events))
            self.stage(day, "loan_installment", schedule if first else [])
            self.stage(day, "loan_payment", payments if last else [])
            self.stage(day, "loan_payment_allocation", allocations if last else [])
            if day in (MONTH_END, june_end):
                self.assertEqual(load_loan_monthly(self.conn, snapshot)["inserted"], 4)
                published[day] = snapshot

        rows_sql = """
            SELECT l.loan_id, f.loan_status, f.days_past_due, f.delinquency_bucket_code, f.is_par30,
                   f.past_due_principal_original, f.outstanding_principal_original, f.outstanding_principal_try
            FROM dw.fact_loan_snapshot_monthly f JOIN dw.dim_loan l USING (loan_key)
            WHERE f.load_batch_id=%s ORDER BY l.loan_id
        """
        rows = self.conn.execute(rows_sql, (published[june_end],)).fetchall()
        self.assertEqual(rows, [
            ("SYN-29", "ACTIVE", 29, "1-29", False, 150, 150, 150),
            ("SYN-30", "ACTIVE", 30, "30-59", True, 20, 90, 180),
            ("SYN-CURRENT", "ACTIVE", 0, "0", False, 0, 30, 30),
            # The monthly fact retains terminal rows with zero balance and DPD.
            ("SYN-WRITE-OFF", "WRITTEN_OFF", 0, "0", False, 0, 0, 0),
        ])
        aggregate = """
            WITH totals AS (
                SELECT count(*) AS active_loans, sum(f.outstanding_principal_try) AS portfolio,
                       coalesce(sum(f.outstanding_principal_try) FILTER (WHERE f.days_past_due >= 30), 0) AS risk
                FROM dw.fact_loan_snapshot_monthly f JOIN dw.dim_loan l USING (loan_key)
                JOIN dw.dim_date d ON d.date_key=f.snapshot_date_key
                WHERE l.source_system=%s AND d.full_date=%s AND d.is_month_end
                  AND f.loan_status='ACTIVE' AND NOT f.is_written_off
            )
            SELECT active_loans, risk, portfolio, risk / nullif(portfolio, 0) FROM totals
        """
        expected = (3, Decimal("180.00"), Decimal("360.00"), Decimal("0.50"))
        self.assertEqual(self.conn.execute(aggregate, (self.source, june_end)).fetchone(), expected)
        self.assertEqual(self.conn.execute(aggregate, (self.source, MONTH_END)).fetchone(), (4, 0, 370, 0))
        self.assertEqual(self.conn.execute(aggregate, (self.source + "-OTHER", june_end)).fetchone(),
                         (0, 0, None, None))

        report_sql = """
            SELECT month_end, par30_balance_try, gross_loan_balance_try, par30_ratio, is_synthetic
            FROM analytics_test.kpi_004_monthly_par30
            WHERE source_system=%s ORDER BY month_end
        """
        report = [
            (MONTH_END, 0, 370, 0, True),
            (june_end, *expected[1:], True),
        ]

        def differences():
            return self.conn.execute(f"""
                SELECT month_end, expected_par30_try, mart_par30_try, expected_portfolio_try, mart_portfolio_try,
                       expected_ratio, mart_ratio, mart_row_count
                FROM ({compiled_test}) AS rec WHERE source_system=%s ORDER BY month_end
            """, (self.source,)).fetchall()

        def replace_mart(day, risk, portfolio, ratio, copies):
            with psycopg.ClientCursor(self.conn) as cursor:
                cursor.execute("""
                    CREATE OR REPLACE VIEW analytics_test.kpi_004_monthly_par30 AS
                    SELECT true AS is_synthetic, %s::text AS source_system, %s::date AS month_end,
                           %s::numeric AS gross_loan_balance_try, %s::numeric AS par30_balance_try,
                           %s::numeric AS par30_ratio
                    FROM generate_series(1, %s)
                    UNION ALL
                    SELECT true, %s::text, %s::date, 370::numeric, 0::numeric, 0::numeric
                """, (self.source, day, portfolio, risk, ratio, copies, self.source, MONTH_END))

        self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), report)
        self.assertEqual(self.conn.execute(report_sql, (self.source + "-OTHER",)).fetchall(), [])

        replay = load_loan_monthly(self.conn, published[june_end])
        self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(self.conn.execute(rows_sql, (published[june_end],)).fetchall(), rows)
        self.assertEqual(self.conn.execute(aggregate, (self.source, june_end)).fetchone(), expected)
        self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), report)
        self.assertEqual(differences(), [])

        # Exercise view-only edge cases in a savepoint after verifying the published facts and replay.
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly
                SET outstanding_principal_original=0, past_due_principal_original=0, days_past_due=0
                WHERE load_batch_id=%s AND loan_status='ACTIVE'
            """, (published[june_end],))
            self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(),
                             [report[0], (june_end, 0, 0, None, True)])
            self.assertEqual(differences(), [])
            with self.conn.transaction(force_rollback=True):
                replace_mart(june_end, 0, 0, 0, 1)
                self.assertEqual(differences(), [(june_end, 0, 0, 0, 0, None, 0, 1)])
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly SET loan_status='CLOSED'
                WHERE load_batch_id=%s AND loan_status='ACTIVE'
            """, (published[june_end],))
            self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), [report[0]])
            self.assertEqual(differences(), [])

        ratio = Decimal("0.50")
        unexpected_day = june_end + timedelta(days=1)
        with self.conn.transaction(force_rollback=True):
            for scenario, day, risk, portfolio, mart_ratio, copies, expected_differences in (
                ("tolerance boundaries", june_end, Decimal("180.01"), Decimal("359.99"),
                 Decimal("0.50000001"), 1, []),
                ("wrong risk with internally consistent ratio", june_end, 90, 360, Decimal("0.25"), 1,
                 [(june_end, 180, 90, 360, 360, ratio, Decimal("0.25"), 1)]),
                ("portfolio mismatch", june_end, 180, Decimal("360.02"), ratio, 1,
                 [(june_end, 180, 180, 360, Decimal("360.02"), ratio, ratio, 1)]),
                ("ratio mismatch", june_end, 180, 360, Decimal("0.50000002"), 1,
                 [(june_end, 180, 180, 360, 360, ratio, Decimal("0.50000002"), 1)]),
                ("null risk", june_end, None, 360, ratio, 1,
                 [(june_end, 180, None, 360, 360, ratio, ratio, 1)]),
                ("null portfolio", june_end, 180, None, ratio, 1,
                 [(june_end, 180, 180, 360, None, ratio, ratio, 1)]),
                ("null ratio", june_end, 180, 360, None, 1,
                 [(june_end, 180, 180, 360, 360, ratio, None, 1)]),
                ("missing and unexpected months", unexpected_day, 180, 360, ratio, 1,
                 [(june_end, 180, None, 360, None, ratio, None, None),
                  (unexpected_day, None, 180, None, 360, None, ratio, 1)]),
                ("duplicate month", june_end, 180, 360, ratio, 2,
                 [(june_end, 180, 180, 360, 360, ratio, ratio, 2)] * 2),
            ):
                with self.subTest(scenario=scenario):
                    replace_mart(day, risk, portfolio, mart_ratio, copies)
                    self.assertEqual(differences(), expected_differences)
        self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), report)
        self.assertEqual(differences(), [])

    def test_golden_kpi_005_synthetic_month_end_npl(self):
        ensure_dbt_built()
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_005_npl_reconciliation.sql"
        ).read_text(encoding="utf-8")
        issued = MONTH_END
        payment_day = date(2025, 6, 30)
        july_end = date(2025, 7, 31)
        august_end = date(2025, 8, 31)
        future_due = date(2025, 9, 30)
        contracts = (
            ("SYN-89", "TRY", 150, date(2025, 6, 3)),
            ("SYN-90", "USD", 100, date(2025, 6, 2)),
            ("SYN-91", "TRY", 60, date(2025, 6, 1)),
            ("SYN-CURRENT", "TRY", 10, future_due),
            ("SYN-WRITE-OFF", "TRY", 50, date(2025, 6, 1)),
        )
        loans = [
            dict(loan_id=key, customer_id="SYN-C", product_code="SYN-PERSONAL", branch_code="SYN-B01",
                 currency_code=currency, disbursement_date=str(issued), disbursed_principal=principal,
                 maturity_date=str(future_due if key == "SYN-90" else due), loan_status="ACTIVE")
            for key, currency, principal, due in contracts
        ]
        schedule = [
            dict(loan_id=key, installment_no=1, due_date=str(due),
                 scheduled_principal=40 if key == "SYN-90" else principal, scheduled_interest=0)
            for key, _, principal, due in contracts
        ]
        schedule.append(dict(loan_id="SYN-90", installment_no=2, due_date=str(future_due),
                             scheduled_principal=60, scheduled_interest=0))
        events_by_day = {
            issued: [dict(loan_id=row["loan_id"], event_timestamp=f"{issued}T10:00:00+03:00",
                          event_type="DISBURSED", principal_writeoff=0) for row in loans],
            august_end: [dict(loan_id="SYN-WRITE-OFF", event_timestamp=f"{august_end}T16:00:00+03:00",
                              event_type="WRITE_OFF", principal_writeoff=50)],
        }
        final_loans = [*loans[:-1], dict(loans[-1], loan_status="WRITTEN_OFF")]
        payments = [dict(payment_id="SYN-NPL-PARTIAL", loan_id="SYN-90", payment_date=str(payment_day),
                         payment_total=10, currency_code="USD", channel_code="MOBILE", source_transaction_id=None)]
        allocations = [dict(payment_id="SYN-NPL-PARTIAL", allocation_seq=1, installment_no=1,
                            principal_paid=10, interest_paid=0, fee_paid=0)]
        self.rate(payment_day, 1.25)
        self.rate(july_end, 1.5)
        self.rate(date(2025, 8, 29), 2)  # August 31 uses the preceding business-day MID rate.
        published = {}
        # Keep daily source coverage from origination. Activity extracts are empty on days without events.
        for offset in range((august_end - issued).days + 1):
            day = issued + timedelta(days=offset)
            snapshot = self.stage(day, "loan", final_loans if day == august_end else loans)
            load_loan(self.conn, snapshot, self.stage(day, "loan_status_event", events_by_day.get(day, [])))
            self.stage(day, "loan_installment", schedule if day == issued else [])
            self.stage(day, "loan_payment", payments if day == payment_day else [])
            self.stage(day, "loan_payment_allocation", allocations if day == payment_day else [])
            if day in (payment_day, july_end, august_end):
                self.assertEqual(load_loan_monthly(self.conn, snapshot)["inserted"], 5)
                published[day] = snapshot

        rows_sql = """
            SELECT l.loan_id, f.loan_status, f.days_past_due, f.delinquency_bucket_code,
                   f.is_par30, f.is_npl, f.is_written_off, f.past_due_principal_original,
                   f.outstanding_principal_original, f.outstanding_principal_try, f.fx_rate_date_key,
                   f.source_record_no, f.loaded_at
            FROM dw.fact_loan_snapshot_monthly f JOIN dw.dim_loan l USING (loan_key)
            WHERE f.load_batch_id=%s ORDER BY l.loan_id
        """
        rows = self.conn.execute(rows_sql, (published[august_end],)).fetchall()
        self.assertEqual([row[:11] for row in rows], [
            ("SYN-89", "ACTIVE", 89, "60-89", True, False, False, 150, 150, 150, 20250831),
            ("SYN-90", "ACTIVE", 90, "90+", True, True, False, 30, 90, 180, 20250829),
            ("SYN-91", "ACTIVE", 91, "90+", True, True, False, 60, 60, 60, 20250831),
            ("SYN-CURRENT", "ACTIVE", 0, "0", False, False, False, 0, 10, 10, 20250831),
            ("SYN-WRITE-OFF", "WRITTEN_OFF", 0, "0", False, False, True, 0, 0, 0, 20250831),
        ])
        aggregate = """
            WITH totals AS (
                SELECT count(*) AS active_loans, sum(f.outstanding_principal_try) AS portfolio,
                       coalesce(sum(f.outstanding_principal_try) FILTER (WHERE f.is_par30), 0) AS par30,
                       coalesce(sum(f.outstanding_principal_try) FILTER (WHERE f.is_npl), 0) AS npl
                FROM dw.fact_loan_snapshot_monthly f JOIN dw.dim_loan l USING (loan_key)
                JOIN dw.dim_date d ON d.date_key=f.snapshot_date_key
                WHERE l.source_system=%s AND d.full_date=%s AND d.is_month_end
                  AND f.loan_status='ACTIVE' AND NOT f.is_written_off
            )
            SELECT active_loans, portfolio, par30, npl, npl / nullif(portfolio, 0) FROM totals
        """
        august_expected = (4, Decimal("400.00"), Decimal("390.00"), Decimal("240.00"), Decimal("0.60"))
        for day, expected in (
            (payment_day, (5, Decimal("382.50"), 0, 0, 0)),
            (july_end, (5, 405, 395, 0, 0)),
            (august_end, august_expected),
        ):
            with self.subTest(day=day):
                active_loans, portfolio, par30, npl, ratio = self.conn.execute(
                    aggregate, (self.source, day)
                ).fetchone()
                self.assertEqual((active_loans, portfolio, par30, npl, ratio), expected)
                self.assertLessEqual(npl, par30)
        self.assertEqual(self.conn.execute(aggregate, (self.source + "-OTHER", august_end)).fetchone(),
                         (0, None, 0, 0, None))

        report_sql = """
            SELECT month_end, npl_balance_try, gross_loan_balance_try, npl_ratio, is_synthetic
            FROM analytics_test.kpi_005_monthly_npl
            WHERE source_system=%s ORDER BY month_end
        """
        report = [
            (payment_day, 0, Decimal("382.50"), 0, True),
            (july_end, 0, 405, 0, True),
            (august_end, 240, 400, Decimal("0.60"), True),
        ]

        def differences():
            return self.conn.execute(f"""
                SELECT month_end, expected_npl_try, mart_npl_try, expected_portfolio_try, mart_portfolio_try,
                       expected_ratio, mart_ratio, mart_row_count
                FROM ({compiled_test}) AS rec WHERE source_system=%s ORDER BY month_end
            """, (self.source,)).fetchall()

        def replace_mart(day, risk, portfolio, ratio, copies):
            with psycopg.ClientCursor(self.conn) as cursor:
                cursor.execute("""
                    CREATE OR REPLACE VIEW analytics_test.kpi_005_monthly_npl AS
                    SELECT true AS is_synthetic, %s::text AS source_system, %s::date AS month_end,
                           %s::numeric AS gross_loan_balance_try, %s::numeric AS npl_balance_try,
                           %s::numeric AS npl_ratio
                    FROM generate_series(1, %s)
                    UNION ALL
                    SELECT true, %s::text, history.month_end, history.portfolio_try, 0::numeric, 0::numeric
                    FROM (VALUES (%s::date, 382.50::numeric), (%s::date, 405::numeric))
                         AS history(month_end, portfolio_try)
                """, (self.source, day, portfolio, risk, ratio, copies, self.source, payment_day, july_end))

        self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), report)
        self.assertEqual(self.conn.execute(report_sql, (self.source + "-OTHER",)).fetchall(), [])

        replay = load_loan_monthly(self.conn, published[august_end])
        self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(self.conn.execute(rows_sql, (published[august_end],)).fetchall(), rows)
        self.assertEqual(self.conn.execute(aggregate, (self.source, august_end)).fetchone(), august_expected)
        self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), report)
        self.assertEqual(differences(), [])

        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly
                SET outstanding_principal_original=0, past_due_principal_original=0, days_past_due=0
                WHERE load_batch_id=%s AND loan_status='ACTIVE'
            """, (published[august_end],))
            self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(),
                             [*report[:2], (august_end, 0, 0, None, True)])
            self.assertEqual(differences(), [])
            with self.conn.transaction(force_rollback=True):
                replace_mart(august_end, 0, 0, 0, 1)
                self.assertEqual(differences(), [(august_end, 0, 0, 0, 0, None, 0, 1)])
            self.conn.execute("""
                UPDATE dw.fact_loan_snapshot_monthly SET loan_status='CLOSED'
                WHERE load_batch_id=%s AND loan_status='ACTIVE'
            """, (published[august_end],))
            self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), report[:2])
            self.assertEqual(differences(), [])

        ratio = Decimal("0.60")
        unexpected_day = august_end + timedelta(days=1)
        with self.conn.transaction(force_rollback=True):
            for scenario, day, risk, portfolio, mart_ratio, copies, expected_differences in (
                ("tolerance boundaries", august_end, Decimal("240.01"), Decimal("399.99"),
                 Decimal("0.60000001"), 1, []),
                ("wrong NPL with internally consistent ratio", august_end, 180, 400, Decimal("0.45"), 1,
                 [(august_end, 240, 180, 400, 400, ratio, Decimal("0.45"), 1)]),
                ("portfolio mismatch", august_end, 240, Decimal("400.02"), ratio, 1,
                 [(august_end, 240, 240, 400, Decimal("400.02"), ratio, ratio, 1)]),
                ("ratio mismatch", august_end, 240, 400, Decimal("0.60000002"), 1,
                 [(august_end, 240, 240, 400, 400, ratio, Decimal("0.60000002"), 1)]),
                ("null NPL", august_end, None, 400, ratio, 1,
                 [(august_end, 240, None, 400, 400, ratio, ratio, 1)]),
                ("null portfolio", august_end, 240, None, ratio, 1,
                 [(august_end, 240, 240, 400, None, ratio, ratio, 1)]),
                ("null ratio", august_end, 240, 400, None, 1,
                 [(august_end, 240, 240, 400, 400, ratio, None, 1)]),
                ("missing and unexpected months", unexpected_day, 240, 400, ratio, 1,
                 [(august_end, 240, None, 400, None, ratio, None, None),
                  (unexpected_day, None, 240, None, 400, None, ratio, 1)]),
                ("duplicate month", august_end, 240, 400, ratio, 2,
                 [(august_end, 240, 240, 400, 400, ratio, ratio, 2)] * 2),
            ):
                with self.subTest(scenario=scenario):
                    replace_mart(day, risk, portfolio, mart_ratio, copies)
                    self.assertEqual(differences(), expected_differences)
        self.assertEqual(self.conn.execute(report_sql, (self.source,)).fetchall(), report)
        self.assertEqual(differences(), [])

    def test_golden_kpi_008_synthetic_month_end_balance_growth(self):
        ensure_dbt_built()
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_008_balance_growth_reconciliation.sql"
        ).read_text(encoding="utf-8")

        def differences():
            return self.conn.execute(f"""
                SELECT month_end, balance_type, mart_row_count FROM ({compiled_test}) AS rec
                WHERE source_system=%s ORDER BY month_end, balance_type
            """, (self.source,)).fetchall()

        june_end = date(2025, 6, 30)
        july_end = date(2025, 7, 31)
        august_end = date(2025, 8, 31)
        accounts = [
            dict(account_id=key, customer_id="SYN-C", currency_code=code, product_code=product,
                 opened_at=str(FRIDAY), closed_at=None, account_status="ACTIVE", is_technical=technical)
            for key, code, product, technical in (
                ("SYN-D-TRY", "TRY", "SYN-DEMAND", False), ("SYN-D-USD", "USD", "SYN-DEMAND", False),
                ("SYN-TECH", "TRY", "SYN-DEMAND", True), ("SYN-OTHER", "TRY", "SYN-PERSONAL", False),
            )
        ]
        account_snapshot = self.stage(FRIDAY, "account", accounts)
        branch_history = self.stage(FRIDAY, "account_branch_history", [
            dict(account_id=row["account_id"], branch_code="SYN-B01", valid_from=str(FRIDAY), valid_to=None)
            for row in accounts
        ])
        load_account(self.conn, account_snapshot, branch_history)
        for day, value in ((FRIDAY, 2), (june_end, 3), (july_end, 5), (date(2025, 8, 29), 4)):
            self.rate(day, value)
        eur_rate_day = date(2025, 8, 28)
        load_currency(self.conn, self.stage(eur_rate_day, "currency", [
            dict(currency_code="EUR", iso_numeric_code="978"),
        ]), META)
        load_fx_rates(self.conn, self.stage(eur_rate_day, "fx_rate", [
            dict(rate_date=str(eur_rate_day), currency_code="EUR", rate_type_code="MID", rate_to_try=2,
                 source_published_at=f"{eur_rate_day}T10:00:00+03:00"),
        ]))

        balance_snapshots = {}
        for day, positions in (
            (MONTH_END, [("SYN-D-TRY", "TRY", 100), ("SYN-D-USD", "USD", 50)]),
            (june_end - timedelta(days=1), [("SYN-D-TRY", "TRY", 1000)]),
            (june_end, [("SYN-D-TRY", "TRY", 130), ("SYN-D-USD", "USD", 40),
                        ("SYN-TECH", "TRY", 700), ("SYN-OTHER", "TRY", 800)]),
            (august_end, [("SYN-D-TRY", "TRY", 100), ("SYN-D-USD", "USD", 25)]),
        ):
            snapshot = self.stage(day, "daily_account_balance", [
                dict(account_id=key, balance_date=str(day), currency_code=code,
                     ledger_balance=amount, available_balance=amount) for key, code, amount in positions
            ])
            self.assertEqual(load_account_balances(self.conn, snapshot)["inserted"], len(positions))
            balance_snapshots[day] = snapshot

        loans = [
            dict(loan_id=f"SYN-L-{code}", customer_id="SYN-C", product_code="SYN-PERSONAL",
                 branch_code="SYN-B01", currency_code=code, disbursement_date=str(MONTH_END),
                 disbursed_principal=100, maturity_date=str(june_end), loan_status="ACTIVE")
            for code in ("TRY", "USD")
        ]
        terminal = [dict(row, loan_status="WRITTEN_OFF") for row in loans]
        new_loan = dict(loans[0], loan_id="SYN-L-NEW", disbursement_date=str(august_end),
                        currency_code="EUR", disbursed_principal=30, maturity_date="2025-09-30")
        repayments = [("TRY", 10), ("USD", 50)]
        loan_snapshots = {}
        for offset in range((august_end - MONTH_END).days + 1):
            day = MONTH_END + timedelta(days=offset)
            issued = loans if day == MONTH_END else [new_loan] if day == august_end else []
            population = loans if day < july_end else terminal + ([new_loan] if day == august_end else [])
            events = [dict(loan_id=row["loan_id"], event_timestamp=f"{day}T10:00:00+03:00",
                           event_type="DISBURSED", principal_writeoff=0) for row in issued]
            if day == july_end:
                events = [dict(loan_id=f"SYN-L-{code}", event_timestamp=f"{day}T10:00:00+03:00",
                               event_type="WRITE_OFF", principal_writeoff=100 - amount) for code, amount in repayments]
            snapshot = self.stage(day, "loan", population)
            load_loan(self.conn, snapshot, self.stage(day, "loan_status_event", events))
            self.stage(day, "loan_installment", [
                dict(loan_id=row["loan_id"], installment_no=1, due_date=row["maturity_date"],
                     scheduled_principal=row["disbursed_principal"], scheduled_interest=0) for row in issued
            ])
            payments = repayments if day == june_end else []
            self.stage(day, "loan_payment", [
                dict(payment_id=f"SYN-P-{code}", loan_id=f"SYN-L-{code}", payment_date=str(day),
                     payment_total=amount, currency_code=code, channel_code="MOBILE", source_transaction_id=None)
                for code, amount in payments
            ])
            self.stage(day, "loan_payment_allocation", [
                dict(payment_id=f"SYN-P-{code}", allocation_seq=1, installment_no=1,
                     principal_paid=amount, interest_paid=0, fee_paid=0) for code, amount in payments
            ])
            if day in (MONTH_END, june_end, july_end, august_end):
                loan_snapshots[day] = snapshot
        for day, count in ((MONTH_END, 2), (june_end, 2), (august_end, 3)):
            self.assertEqual(load_loan_monthly(self.conn, loan_snapshots[day])["inserted"], count)

        stock = """
            WITH report AS (
                SELECT full_date AS current_day, date_trunc('month', full_date)::date - 1 AS previous_day,
                       %s::text AS source_system
                FROM dw.dim_date WHERE full_date=%s AND is_month_end
            ), stock AS (
                SELECT 'DEPOSIT' AS balance_type, d.full_date, f.currency_key, f.ledger_balance_try AS balance
                FROM dw.fact_account_balance_daily f JOIN dw.dim_account a USING (account_key)
                JOIN dw.dim_product p USING (product_key) JOIN dw.dim_date d ON d.date_key=f.balance_date_key
                JOIN report r ON r.source_system=a.source_system AND d.full_date IN (r.current_day,r.previous_day)
                WHERE a.account_status='ACTIVE' AND NOT a.is_technical_account AND p.product_domain='DEPOSIT'
                  AND a.open_date <= d.full_date AND (a.close_date IS NULL OR d.full_date < a.close_date)
                UNION ALL
                SELECT 'LOAN', d.full_date, f.currency_key,
                       CASE WHEN f.loan_status='ACTIVE' AND NOT f.is_written_off
                            THEN f.outstanding_principal_try ELSE 0 END
                FROM dw.fact_loan_snapshot_monthly f JOIN dw.dim_loan l USING (loan_key)
                JOIN dw.dim_date d ON d.date_key=f.snapshot_date_key
                JOIN report r ON r.source_system=l.source_system AND d.full_date IN (r.current_day,r.previous_day)
            )
        """
        totals = stock + """
            , totals AS (
                SELECT b.balance_type,
                       sum(s.balance) FILTER (WHERE s.full_date=r.previous_day) AS previous_balance,
                       sum(s.balance) FILTER (WHERE s.full_date=r.current_day) AS current_balance
                FROM (VALUES ('DEPOSIT'), ('LOAN')) AS b(balance_type) CROSS JOIN report r
                LEFT JOIN stock s USING (balance_type) GROUP BY b.balance_type
            )
        """
        growth_query = totals + """
            SELECT balance_type, previous_balance, current_balance, current_balance - previous_balance,
                   (current_balance - previous_balance) / nullif(previous_balance, 0)
            FROM totals ORDER BY balance_type
        """
        # A missing currency contributes zero only when both balances for its series are available.
        contribution_query = totals + """
            SELECT s.balance_type, c.currency_code,
                   coalesce(sum(s.balance) FILTER (WHERE s.full_date=r.current_day), 0)
                   - coalesce(sum(s.balance) FILTER (WHERE s.full_date=r.previous_day), 0)
            FROM stock s JOIN dw.dim_currency c USING (currency_key) JOIN totals t USING (balance_type)
            CROSS JOIN report r
            WHERE t.current_balance IS NOT NULL AND t.previous_balance IS NOT NULL
            GROUP BY s.balance_type, c.currency_code ORDER BY s.balance_type, c.currency_code
        """

        def growth(day, source=self.source):
            return self.conn.execute(growth_query, (source, day)).fetchall()

        view_sql = """
            SELECT balance_type, previous_balance_try, current_balance_try, balance_change_try, growth_ratio
            FROM analytics_test.kpi_008_monthly_balance_growth
            WHERE source_system=%s AND month_end=%s AND is_synthetic
            ORDER BY balance_type
        """

        def view_growth(day, source=self.source):
            return self.conn.execute(view_sql, (source, day)).fetchall()

        june_expected = [("DEPOSIT", 200, 250, 50, Decimal("0.25")),
                         ("LOAN", 300, 240, -60, Decimal("-0.20"))]
        self.assertEqual(growth(MONTH_END), [("DEPOSIT", None, 200, None, None), ("LOAN", None, 300, None, None)])
        self.assertEqual(growth(june_end), june_expected)
        self.assertEqual(growth(june_end - timedelta(days=1)), [])
        self.assertEqual(growth(july_end), [("DEPOSIT", 250, None, None, None), ("LOAN", 240, None, None, None)])
        self.assertEqual(growth(august_end), [("DEPOSIT", None, 200, None, None), ("LOAN", None, 60, None, None)])
        self.assertEqual(self.conn.execute(contribution_query, (self.source, august_end)).fetchall(), [])
        self.assertEqual(growth(june_end, self.source + "-OTHER"),
                         [("DEPOSIT", None, None, None, None), ("LOAN", None, None, None, None)])

        for day in (MONTH_END, june_end, june_end - timedelta(days=1), july_end, august_end):
            with self.subTest(day=day):
                self.assertEqual(view_growth(day), growth(day))
        self.assertEqual(view_growth(june_end, self.source + "-OTHER"), [])
        self.assertEqual(differences(), [])

        contributions = self.conn.execute(contribution_query, (self.source, june_end)).fetchall()
        self.assertEqual(contributions, [("DEPOSIT", "TRY", 30), ("DEPOSIT", "USD", 20),
                                         ("LOAN", "TRY", -10), ("LOAN", "USD", -50)])
        for balance_type, _, _, change, _ in june_expected:
            self.assertEqual(sum(value for kind, _, value in contributions if kind == balance_type), change)

        balance_snapshots[july_end] = self.stage(july_end, "daily_account_balance", [
            dict(account_id=f"SYN-D-{code}", balance_date=str(july_end), currency_code=code,
                 ledger_balance=0, available_balance=0) for code in ("TRY", "USD")
        ])
        self.assertEqual(load_account_balances(self.conn, balance_snapshots[july_end])["inserted"], 2)
        self.assertEqual(load_loan_monthly(self.conn, loan_snapshots[july_end])["inserted"], 2)
        august_expected = [("DEPOSIT", 0, 200, 200, None), ("LOAN", 0, 60, 60, None)]
        self.assertEqual(growth(july_end), [("DEPOSIT", 250, 0, -250, -1), ("LOAN", 240, 0, -240, -1)])
        self.assertEqual(growth(august_end), august_expected)
        self.assertEqual(view_growth(july_end), growth(july_end))
        self.assertEqual(view_growth(august_end), august_expected)
        self.assertEqual(self.conn.execute(contribution_query, (self.source, august_end)).fetchall(), [
            ("DEPOSIT", "TRY", 100), ("DEPOSIT", "USD", 100), ("LOAN", "EUR", 60),
            ("LOAN", "TRY", 0), ("LOAN", "USD", 0),
        ])

        for loader, snapshots in ((load_loan_monthly, loan_snapshots), (load_account_balances, balance_snapshots)):
            for snapshot in snapshots.values():
                replay = loader(self.conn, snapshot)
                self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(growth(june_end), june_expected)
        self.assertEqual(growth(august_end), august_expected)
        self.assertEqual(view_growth(june_end), june_expected)
        self.assertEqual(view_growth(august_end), august_expected)
        self.assertEqual(differences(), [])

        view = "analytics_test.kpi_008_monthly_balance_growth"
        original = self.conn.execute("SELECT pg_get_viewdef(%s::regclass)", (view,)).fetchone()[0].rstrip(";\n ")
        for scenario, day, previous, current, change, ratio, copies, expected in (
            ("tolerance boundary", june_end, 200.01, 249.99, 50.01, Decimal("0.25000001"), 1, []),
            ("previous balance", june_end, 201, 250, 50, 0.25, 1, [(june_end, "DEPOSIT", 1)]),
            ("current balance", june_end, 200, 251, 50, 0.25, 1, [(june_end, "DEPOSIT", 1)]),
            ("change", june_end, 200, 250, None, 0.25, 1, [(june_end, "DEPOSIT", 1)]),
            ("ratio", june_end, 200, 250, 50, Decimal("0.25000002"), 1, [(june_end, "DEPOSIT", 1)]),
            ("zero denominator", august_end, 0, 200, 200, 0, 1, [(august_end, "DEPOSIT", 1)]),
            ("missing", june_end, 200, 250, 50, 0.25, 0, [(june_end, "DEPOSIT", None)]),
            ("duplicate", june_end, 200, 250, 50, 0.25, 2, [(june_end, "DEPOSIT", 2)] * 2),
        ):
            with self.subTest(scenario=scenario), self.conn.transaction(force_rollback=True):
                with psycopg.ClientCursor(self.conn) as cursor:
                    cursor.execute(f"""
                        CREATE OR REPLACE VIEW {view} AS
                        SELECT * FROM ({original}) AS v
                        WHERE (source_system, month_end, balance_type) <> (%s, %s, 'DEPOSIT')
                        UNION ALL
                        SELECT true, %s, %s::date, 'DEPOSIT', %s::numeric, %s::numeric, %s::numeric, %s::numeric
                        FROM generate_series(1, %s)
                    """, (self.source, day, self.source, day, previous, current, change, ratio, copies))
                self.assertEqual(differences(), expected)
        self.assertEqual(differences(), [])
