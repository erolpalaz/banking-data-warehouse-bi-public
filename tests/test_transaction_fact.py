import io
import json
import os
import unittest
from contextlib import nullcontext, redirect_stdout
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import psycopg

from dbt_test_support import ensure_dbt_built

from banking_dw.account import load_account
from banking_dw.catalogue import load_catalogue
from banking_dw.cli import main
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.dq_result import load_dq_results
from banking_dw.dq_rule import load_dq_rules
from banking_dw.customer import load_customer
from banking_dw.fx_rate import load_fx_rates
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.publication import CHANNEL_FEEDS, CUSTOMER_ACTIVITY_FEEDS, decide_channel, decide_customer_activity
from banking_dw.staging import stage_snapshot
from banking_dw.transaction import TransactionLoadError, load_transactions


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
FRIDAY = "2025-09-05"
SATURDAY = "2025-09-06"
TRANSACTIONS = "src_transaction"
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def event(key, **changes):
    row = dict(transaction_id=key, account_id="SYN-A", customer_id="SYN-C",
               transaction_timestamp="2025-09-05T21:30:00Z", transaction_type_code="SYN-TRANSFER",
               channel_code="MOBILE", transaction_status="SUCCESS", currency_code="USD",
               amount=1.01, direction="DEBIT", is_customer_initiated=True, original_transaction_id=None)
    return row | changes


def reversal(key, original, **changes):
    return event(key, transaction_status="REVERSAL", original_transaction_id=original,
                 direction="CREDIT", transaction_timestamp="2025-09-06T10:00:00+03:00") | changes


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class TransactionFactIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.source = "SYN-TRANSACTION-" + uuid4().hex
        load_currency(self.conn, self.snapshot("src_currency", [
            dict(currency_code="USD", iso_numeric_code="840"),
            dict(currency_code="TRY", iso_numeric_code="949"),
        ]), META)
        for kind, rows in {
            "product": [dict(product_code="SYN-DEMAND", product_family="DEPOSIT", valid_from=FRIDAY, valid_to=None)],
            "branch": [dict(branch_code="SYN-B01", region_code="SYN-R1", valid_from=FRIDAY, valid_to=None)],
            "channel": [
                dict(channel_code="MOBILE", channel_class="ASSISTED", is_digital=False,
                     valid_from=FRIDAY, valid_to=SATURDAY),
                dict(channel_code="MOBILE", channel_class="DIGITAL", is_digital=True,
                     valid_from=SATURDAY, valid_to=None),
                dict(channel_code="INTERNET", channel_class="DIGITAL", is_digital=True,
                     valid_from=FRIDAY, valid_to=None),
                dict(channel_code="BRANCH", channel_class="BRANCH", is_digital=False,
                     valid_from=FRIDAY, valid_to=None),
                dict(channel_code="ATM", channel_class="SELF_SERVICE", is_digital=False,
                     valid_from=FRIDAY, valid_to=None),
            ],
            "transaction_type": [
                dict(transaction_type_code=code, is_financial=financial, is_kpi_eligible=eligible,
                     valid_from=FRIDAY, valid_to=None)
                for code, financial, eligible in (
                    ("SYN-TRANSFER", True, True), ("SYN-FEE", True, False), ("SYN-INQUIRY", False, False),
                )
            ],
        }.items():
            load_catalogue(self.conn, self.snapshot("src_" + kind, rows, SATURDAY), META, kind)
        self.rate(FRIDAY, 1.5)

    def seed_parties(self, accounts, *, day=FRIDAY):
        customer_ids = sorted({customer for customer, _ in accounts.values()})
        customers = [dict(customer_id=key, acquisition_date=day, customer_type="INDIVIDUAL",
                          city_code="34", customer_status="ACTIVE") for key in customer_ids]
        segments = [dict(customer_id=key, valid_from=day, valid_to=None, segment_code="MASS")
                    for key in customer_ids]
        load_customer(self.conn, self.snapshot("src_customer", customers, day),
                      self.snapshot("src_customer_segment_history", segments, day))
        load_account(self.conn, self.snapshot("src_account", [
            dict(account_id=key, customer_id=customer, currency_code=currency, product_code="SYN-DEMAND",
                 opened_at=day, closed_at=None, account_status="ACTIVE", is_technical=False)
            for key, (customer, currency) in accounts.items()
        ], day), self.snapshot("src_account_branch_history", [
            dict(account_id=key, branch_code="SYN-B01", valid_from=day, valid_to=None) for key in accounts
        ], day))
        return customers, segments

    def snapshot(self, dataset, rows, day=FRIDAY, revision=1):
        content = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        snapshot = ingest_snapshot(self.conn, source=self.source, dataset=dataset, extract_date=date.fromisoformat(day),
                                   revision=revision, content=content, allowed_datasets={dataset})["snapshot_id"]
        stage_snapshot(self.conn, snapshot, META)
        return snapshot

    def rate(self, day, amount):
        load_fx_rates(self.conn, self.snapshot("src_fx_rate", [
            dict(rate_date=day, currency_code="USD", rate_type_code="MID", rate_to_try=amount,
                 source_published_at=f"{day}T10:00:00+03:00"),
        ], day))

    def facts(self):
        return self.conn.execute("""
            SELECT transaction_id, transaction_date_key, is_digital, customer_key=0,
                   fx_rate_date_key, amount_try, signed_amount_try, eligible_transaction_count,
                   original_transaction_id, f.load_batch_id::text, source_record_no, f.loaded_at
            FROM dw.fact_transaction f JOIN dw.dim_channel USING (channel_key)
            WHERE f.source_system=%s ORDER BY transaction_id
        """, (self.source,)).fetchall()

    def test_customer_activity_publication_requires_completed_dependencies_and_rule_evidence(self):
        self.seed_parties({"SYN-A": ("SYN-C", "USD")})
        day, previous = map(date.fromisoformat, (SATURDAY, FRIDAY))
        dates = dict(transaction=day, customer=previous, customer_segment_history=previous,
                     account=previous, transaction_type=day)
        first = uuid4()

        def decide(identity, extracts=dates):
            return decide_customer_activity(self.conn, identity, day, self.source, extracts)

        def pointer():
            return self.conn.execute("""
                SELECT latest_decision_id, latest_decision, freshness_warning, trusted_decision_id,
                       transaction_snapshot_id, customer_snapshot_id, customer_segment_history_snapshot_id,
                       account_snapshot_id, transaction_type_snapshot_id
                FROM audit.customer_activity_publication_pointer WHERE bank_source=%s
            """, (self.source,)).fetchall()

        def active_customers():
            return self.conn.execute("""
                SELECT trusted_as_of_date, active_customer_count
                FROM audit.customer_activity_trusted_kpi WHERE bank_source=%s
            """, (self.source,)).fetchall()

        self.assertEqual(pointer(), [])
        self.assertIn("SOURCE_LOAD", decide(first)["blocking_rule_codes"])
        self.assertEqual(pointer(), [(first, "BLOCKED", True, None, *[None] * 5)])
        self.assertEqual(active_customers(), [(None, None)])
        snapshot = self.snapshot(TRANSACTIONS, [event("SYN-CUSTOMER-ACTIVITY")], SATURDAY)
        load_transactions(self.conn, snapshot)
        load_dq_rules(self.conn, META / "data_quality_rules.yml")
        runs, snapshots = {}, {}
        for feed, codes in CUSTOMER_ACTIVITY_FEEDS.items():
            run, snapshots[feed] = self.conn.execute("""
                SELECT pipeline_run_id, snapshot_id FROM raw.snapshot
                WHERE dataset_code=%s AND source_system=%s AND source_extract_date=%s
            """, (f"src_{feed}", self.source, dates[feed])).fetchone()
            runs[feed] = run
            load_dq_results(self.conn, run, dates[feed], [
                dict(rule_code=code, rule_version=1, records_evaluated=1, records_failed=0)
                for code in codes if code != "TRX-007"
            ])
        self.assertEqual(decide(uuid4())["blocking_rule_codes"], ["TRX-007"])
        load_dq_results(self.conn, runs["transaction"], day, [
            dict(rule_code="TRX-007", rule_version=1, records_evaluated=1, records_failed=0)
        ])
        trusted = uuid4()
        self.assertEqual(decide(trusted)["decision"], "PASS")
        trusted_snapshots = tuple(snapshots[feed] for feed in dates)
        self.assertEqual(pointer(), [(trusted, "PASS", False, trusted, *trusted_snapshots)])
        self.assertEqual(active_customers(), [(day, 1)])
        decide_customer_activity(self.conn, uuid4(), day, self.source + "-other", dates)
        decide_customer_activity(self.conn, uuid4(), previous, self.source, dict.fromkeys(dates, previous))
        self.assertEqual(pointer(), [(trusted, "PASS", False, trusted, *trusted_snapshots)])
        wrong_segment = decide(uuid4(), dates | {"customer_segment_history": day})
        self.assertIn("SOURCE_LOAD", wrong_segment["blocking_rule_codes"])
        self.assertIn("CUS-005", wrong_segment["blocking_rule_codes"])
        self.conn.execute("UPDATE stg.transaction SET amount=amount+1 WHERE snapshot_id=%s", (snapshot,))
        failed = uuid4()
        self.assertEqual(decide(failed)["blocking_rule_codes"], ["REC-003"])
        replay = decide(first)
        self.assertEqual((replay["decision"], replay["status"], replay["inserted"]), ("BLOCKED", "REPLAYED", 0))
        self.assertEqual(pointer(), [(failed, "BLOCKED", True, trusted, *trusted_snapshots)])
        self.assertEqual(active_customers(), [(day, 1)])
        self.snapshot("src_customer_segment_history", [
            dict(customer_id="SYN-C", valid_from=FRIDAY, valid_to=None, segment_code="MASS")
        ], FRIDAY, revision=2)
        revised = decide(uuid4())
        evidence, = self.conn.execute(
            "SELECT evidence FROM audit.publish_decision WHERE decision_id=%s", (revised["decision_id"],)
        ).fetchone()
        self.assertIn("SOURCE_LOAD", revised["blocking_rule_codes"])
        self.assertEqual(evidence["src_customer_segment_history"]["revision"], 2)
        self.assertFalse(evidence["src_customer"]["loaded"])
        self.assertEqual(pointer(), [(UUID(revised["decision_id"]), "BLOCKED", True, trusted, *trusted_snapshots)])

    def test_channel_publication_requires_each_feed_and_live_reconciliation(self):
        self.seed_parties({"SYN-A": ("SYN-C", "USD")})
        day = date.fromisoformat(SATURDAY)
        feeds = {name: (self.source, date.fromisoformat(extract_day)) for name, extract_day in {
            "transaction": SATURDAY, "channel": SATURDAY, "transaction_type": SATURDAY,
            "fx_rate": FRIDAY, "customer_segment_history": FRIDAY,
        }.items()}

        def pointer():
            return self.conn.execute("""
                SELECT latest_decision_id, latest_decision, freshness_warning, trusted_decision_id,
                       transaction_snapshot_id, channel_snapshot_id, transaction_type_snapshot_id,
                       fx_rate_snapshot_id, customer_segment_history_snapshot_id
                FROM audit.channel_publication_pointer WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        def trusted_activity():
            return self.conn.execute("""
                SELECT trusted_as_of_date, digital_transaction_count, eligible_transaction_count,
                       eligible_transaction_amount_try
                FROM audit.channel_trusted_kpi WHERE bank_source=%s AND fx_source=%s
            """, (self.source, self.source)).fetchall()

        self.assertEqual(pointer(), [])
        first = uuid4()
        missing = decide_channel(self.conn, first, day, feeds)
        self.assertIn("SOURCE_LOAD", missing["blocking_rule_codes"])
        self.assertEqual(pointer(), [(first, "BLOCKED", True, None, *[None] * 5)])
        self.assertEqual(trusted_activity(), [(None, None, None, None)])
        snapshot = self.snapshot(TRANSACTIONS, [
            event("SYN-PUBLICATION-DEBIT"),
            event("SYN-PUBLICATION-CREDIT", amount=1.03, direction="CREDIT"),
        ], SATURDAY)
        load_transactions(self.conn, snapshot)
        load_dq_rules(self.conn, META / "data_quality_rules.yml")
        snapshots = {}
        for name, codes in CHANNEL_FEEDS.items():
            source, extract_day = feeds[name]
            run, snapshots[name] = self.conn.execute("""
                SELECT pipeline_run_id, snapshot_id FROM raw.snapshot
                WHERE dataset_code=%s AND source_system=%s AND source_extract_date=%s
            """, (f"src_{name}", source, extract_day)).fetchone()
            load_dq_results(self.conn, run, extract_day, [
                dict(rule_code=code, rule_version=1, records_evaluated=1000,
                     records_failed=int(code == "TRX-004"))
                for code in codes if code != "REC-006"
            ])
            if name == "transaction":
                transaction_run = run
        gap = decide_channel(self.conn, uuid4(), day, feeds)
        self.assertEqual(gap["blocking_rule_codes"], ["REC-006"])
        load_dq_results(self.conn, transaction_run, day, [
            dict(rule_code="REC-006", rule_version=1, records_evaluated=2, records_failed=0)
        ])
        trusted = uuid4()
        self.assertEqual(decide_channel(self.conn, trusted, day, feeds)["decision"], "WARN")
        trusted_snapshots = tuple(snapshots.values())
        self.assertEqual(pointer(), [(trusted, "WARN", False, trusted, *trusted_snapshots)])
        self.assertEqual(trusted_activity(), [(day, 2, 2, Decimal("3.07"))])
        decide_channel(self.conn, uuid4(), day, feeds | {"fx_rate": ("SYN-OTHER-FX", day)})
        backfill = {name: (source, min(extract_day, date.fromisoformat(FRIDAY)))
                    for name, (source, extract_day) in feeds.items()}
        decide_channel(self.conn, uuid4(), date.fromisoformat(FRIDAY), backfill)
        self.assertEqual(pointer(), [(trusted, "WARN", False, trusted, *trusted_snapshots)])
        missing_channel = feeds | {"channel": (self.source, date.fromisoformat(FRIDAY))}
        self.assertIn("REF-003", decide_channel(self.conn, uuid4(), day, missing_channel)["blocking_rule_codes"])
        with self.assertRaisesRegex(ValueError, "must share a bank source"):
            decide_channel(self.conn, uuid4(), day, feeds | {"channel": ("SYN-OTHER", day)})
        self.conn.execute("""
            UPDATE stg.transaction SET amount=amount+1
            WHERE snapshot_id=%s AND transaction_id='SYN-PUBLICATION-DEBIT'
        """, (snapshot,))
        failure = decide_channel(self.conn, uuid4(), day, feeds)
        self.assertEqual((failure["decision"], failure["blocking_rule_codes"]), ("BLOCKED", ["REC-003"]))
        evidence, = self.conn.execute(
            "SELECT evidence FROM audit.publish_decision WHERE decision_id=%s", (failure["decision_id"],)
        ).fetchone()
        self.assertTrue(evidence[TRANSACTIONS]["rec_003_discrepancy"])
        self.assertEqual(evidence[TRANSACTIONS]["rules"]["REC-003"][1], "PASS")
        replay = decide_channel(self.conn, first, day, feeds)
        self.assertEqual((replay["decision"], replay["status"], replay["inserted"]), ("BLOCKED", "REPLAYED", 0))
        self.assertEqual(pointer(), [(UUID(failure["decision_id"]), "BLOCKED", True, trusted, *trusted_snapshots)])
        self.assertEqual(trusted_activity(), [(day, 2, 2, Decimal("3.07"))])

    def test_all_events_historical_channel_fx_reconciliation_and_cli_replay(self):
        self.seed_parties({"SYN-A": ("SYN-C", "USD")})
        rows = [
            reversal("reversal", "success"),
            event("success"),
            event("failed", transaction_status="FAILED", transaction_timestamp="2025-09-05T20:59:00Z"),
            event("cancelled", transaction_status="CANCELLED"),
            event("fee", customer_id=None, is_customer_initiated=False, transaction_type_code="SYN-FEE"),
            event("ineligible-type", transaction_type_code="SYN-FEE"),
            event("zero", amount=0, transaction_status="FAILED"),
        ]
        snapshot = self.snapshot(TRANSACTIONS, rows, SATURDAY)
        self.assertEqual(load_transactions(self.conn, snapshot)["inserted"], len(rows))
        facts = self.facts()
        self.assertEqual([row[:9] for row in facts], [
            ("cancelled", 20250906, True, False, 20250905, Decimal("1.52"), Decimal("-1.52"), 0, None),
            ("failed", 20250905, False, False, 20250905, Decimal("1.52"), Decimal("-1.52"), 0, None),
            ("fee", 20250906, True, True, 20250905, Decimal("1.52"), Decimal("-1.52"), 0, None),
            ("ineligible-type", 20250906, True, False, 20250905, Decimal("1.52"), Decimal("-1.52"), 0, None),
            ("reversal", 20250906, True, False, 20250905, Decimal("1.52"), Decimal("1.52"), 0, "success"),
            ("success", 20250906, True, False, 20250905, Decimal("1.52"), Decimal("-1.52"), 1, None),
            ("zero", 20250906, True, False, 20250905, Decimal("0"), Decimal("0"), 0, None),
        ])
        source = self.conn.execute("""
            SELECT count(*), sum(CASE WHEN direction='DEBIT' THEN -amount ELSE amount END)
            FROM stg.transaction WHERE snapshot_id=%s
        """, (snapshot,)).fetchone()
        published = self.conn.execute("""
            SELECT count(*), sum(signed_amount_original) FROM dw.fact_transaction WHERE load_batch_id=%s
        """, (snapshot,)).fetchone()
        self.assertEqual(source, published)
        self.rate(SATURDAY, 2)
        stdout = io.StringIO()
        args = ["banking_dw", "--root", str(ROOT), "load-transactions", "--test-db", "--snapshot-id", snapshot]
        with (patch("sys.argv", args), patch("banking_dw.cli.psycopg.connect", return_value=nullcontext(self.conn)),
              redirect_stdout(stdout)):
            self.assertEqual(main(), 0)
        result = json.loads(stdout.getvalue())
        self.assertEqual((result["status"], result["inserted"]), ("REPLAYED", 0))
        revised = self.snapshot(TRANSACTIONS, list(reversed(rows)), SATURDAY, revision=2)
        self.assertEqual(load_transactions(self.conn, revised)["inserted"], 0)
        self.assertEqual(self.facts(), facts)
        discrepancies = """
            SELECT snapshot_id::text, event_date::text, status_code, currency_code,
                   expected_count, actual_count, expected_amount, actual_amount
            FROM audit.transaction_discrepancy WHERE snapshot_id IN (%s,%s)
        """
        self.assertEqual(self.conn.execute(discrepancies, (snapshot, revised)).fetchall(), [])
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("""
                UPDATE dw.fact_transaction SET amount_original=amount_original+0.01
                WHERE source_system=%s AND transaction_id='failed'
            """, (self.source,))
            self.assertEqual(self.conn.execute(discrepancies, (snapshot, revised)).fetchall(), [])
            self.conn.execute("""
                UPDATE dw.fact_transaction SET amount_original=amount_original+0.01
                WHERE source_system=%s AND transaction_id='failed'
            """, (self.source,))
            self.conn.execute("""
                DELETE FROM dw.fact_transaction WHERE source_system=%s AND transaction_id='zero'
            """, (self.source,))
            self.conn.execute("""
                UPDATE dw.fact_transaction SET transaction_date_key=20250905
                WHERE source_system=%s AND transaction_id='cancelled'
            """, (self.source,))
            self.assertCountEqual(self.conn.execute(discrepancies, (snapshot, revised)).fetchall(), [
                (key, *row)
                for key in (snapshot, revised)
                for row in (
                    (FRIDAY, "FAILED", "USD", 1, 1, Decimal("-1.01"), Decimal("-1.03")),
                    (SATURDAY, "FAILED", "USD", 1, None, Decimal("0"), None),
                    (SATURDAY, "CANCELLED", "USD", 1, None, Decimal("-1.01"), None),
                    (FRIDAY, "CANCELLED", "USD", None, 1, None, Decimal("-1.01")),
                )
            ])

    def test_invalid_batches_rollback_and_cross_batch_reversal(self):
        self.seed_parties({"SYN-A": ("SYN-C", "USD")})
        original = self.snapshot(TRANSACTIONS, [
            event("original", transaction_timestamp="2025-09-05T20:59:00Z"),
        ])
        load_transactions(self.conn, original)
        for index, (row, error) in enumerate([
            (reversal("bad", "missing"), "TRX-009"),
            (reversal("bad", "original", amount=2), "TRX-009"),
            (event("original", amount=2), "REC-003"),
            (event("bad", account_id="SYN-MISSING"), "DWH-004"),
            (event("bad", transaction_status="UNRECOGNIZED"), "REC-003"),
            (event("bad", transaction_timestamp="2025-09-14T10:00:00+03:00"), "REF-008"),
        ], start=1):
            snapshot = self.snapshot(TRANSACTIONS, [event("new"), row], "2025-09-14", revision=index)
            with self.assertRaisesRegex(TransactionLoadError, error):
                load_transactions(self.conn, snapshot)
            self.assertEqual([row[0] for row in self.facts()], ["original"])
            self.assertIsNone(self.conn.execute(
                "SELECT 1 FROM audit.transaction_fact_load WHERE snapshot_id=%s", (snapshot,)
            ).fetchone())
        later = self.snapshot(TRANSACTIONS, [reversal("reversal", "original")], SATURDAY)
        self.assertEqual(load_transactions(self.conn, later)["inserted"], 1)
        repeated = self.snapshot(TRANSACTIONS, [reversal("repeat", "original")], SATURDAY, revision=2)
        with self.assertRaisesRegex(TransactionLoadError, "TRX-009"):
            load_transactions(self.conn, repeated)
        self.assertEqual([row[0] for row in self.facts()], ["original", "reversal"])

    def test_golden_kpi_006_synthetic_rolling_30_day_active_customers(self):
        ensure_dbt_built()
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_006_active_customer_reconciliation.sql"
        ).read_text(encoding="utf-8")

        def differences():
            return self.conn.execute(f"""
                SELECT report_date, expected_customer_count, mart_customer_count, mart_row_count
                FROM ({compiled_test}) AS rec WHERE source_system=%s ORDER BY report_date
            """, (self.source,)).fetchall()

        report_day, next_day = "2025-10-31", "2025-11-01"
        customers, segments = self.seed_parties({
            f"A-SYN-{suffix}": (f"SYN-{suffix}", "TRY")
            for suffix in ("C", "START", "END", "OLD", "FUTURE", "REVERSED", "LATE", "FAILED",
                           "CANCELLED", "SYSTEM", "FEE", "INQUIRY")
        } | {"A-SYN-C-SECOND": ("SYN-C", "TRY")}, day="2025-10-01")
        # Two eligible transactions for the same customer use different accounts and customer versions.
        for day in ("2025-10-02", "2025-10-03"):
            if day == "2025-10-03":
                customers = [dict(row, city_code="06") if row["customer_id"] == "SYN-C" else row
                             for row in customers]
            loaded = load_customer(self.conn, self.snapshot("src_customer", customers, day),
                                   self.snapshot("src_customer_segment_history", segments, day))
            self.assertEqual(loaded["inserted"], int(day == "2025-10-03"))

        def transaction(key, suffix, timestamp, **changes):
            fields = dict(customer_id=f"SYN-{suffix}", account_id=f"A-SYN-{suffix}",
                          transaction_timestamp=timestamp, currency_code="TRY")
            return event(key, **(fields | changes))

        def active_customers(day, source=self.source):
            return self.conn.execute("""
                SELECT is_synthetic, active_customer_count
                FROM analytics_test.kpi_006_daily_active_customers
                WHERE source_system=%s AND report_date=%s
            """, (source, day)).fetchall()

        start = "2025-10-01T21:00:00Z"  # October 2, 00:00 in Istanbul.
        end = "2025-10-31T20:59:59Z"     # October 31, 23:59:59 in Istanbul.
        after = "2025-10-31T21:00:00Z"
        rows = [
            transaction("outside-lower", "OLD", "2025-10-01T20:59:59Z"),
            transaction("inside-lower", "START", start),
            transaction("inside-upper", "END", end),
            transaction("duplicate-a", "C", start),
            transaction("duplicate-b", "C", "2025-10-03T10:00:00+03:00", account_id="A-SYN-C-SECOND"),
            transaction("original-mixed", "C", "2025-10-03T11:00:00+03:00"),
            transaction("original-reversed", "REVERSED", start),
            transaction("original-late", "LATE", "2025-10-04T10:00:00+03:00"),
            transaction("failed", "FAILED", end, transaction_status="FAILED"),
            transaction("cancelled", "CANCELLED", end, transaction_status="CANCELLED"),
            transaction("system", "SYSTEM", end, is_customer_initiated=False),
            transaction("fee", "FEE", end, transaction_type_code="SYN-FEE"),
            transaction("inquiry", "INQUIRY", end, transaction_type_code="SYN-INQUIRY"),
        ]
        originals = self.snapshot(TRANSACTIONS, rows, report_day)
        self.assertEqual(load_transactions(self.conn, originals)["inserted"], len(rows))

        aggregate = """
            WITH report AS (SELECT %s::date AS cutoff, %s::text AS source_system)
            SELECT count(DISTINCT c.customer_id), array_agg(DISTINCT c.customer_id ORDER BY c.customer_id)
            FROM dw.fact_transaction f JOIN dw.dim_customer c USING (customer_key)
            JOIN dw.dim_date d ON d.date_key=f.transaction_date_key
            JOIN report r ON r.source_system=f.source_system
            WHERE d.full_date BETWEEN r.cutoff - 29 AND r.cutoff AND f.eligible_transaction_count=1
              AND NOT EXISTS (
                  SELECT 1 FROM dw.fact_transaction rev
                  JOIN dw.dim_date rd ON rd.date_key=rev.transaction_date_key
                  WHERE rev.source_system=f.source_system AND rev.original_transaction_id=f.transaction_id
                    AND rev.transaction_status_code='REVERSAL' AND rd.full_date <= r.cutoff
              )
        """
        self.assertEqual(self.conn.execute(aggregate, (report_day, self.source)).fetchone(),
                         (5, ["SYN-C", "SYN-END", "SYN-LATE", "SYN-REVERSED", "SYN-START"]))
        self.assertEqual(active_customers(report_day), [(True, 5)])
        self.assertEqual(differences(), [])
        reversal_at_cutoff = self.snapshot(TRANSACTIONS, [*rows,
            transaction("reverse-at-cutoff", "REVERSED", end, transaction_status="REVERSAL", direction="CREDIT",
                        original_transaction_id="original-reversed"),
            transaction("reverse-mixed", "C", end, transaction_status="REVERSAL", direction="CREDIT",
                        original_transaction_id="original-mixed"),
        ], report_day, revision=2)
        self.assertEqual(load_transactions(self.conn, reversal_at_cutoff)["inserted"], 2)
        expected = (4, ["SYN-C", "SYN-END", "SYN-LATE", "SYN-START"])
        self.assertEqual(self.conn.execute(aggregate, (report_day, self.source)).fetchone(), expected)
        self.assertEqual(active_customers(report_day), [(True, expected[0])])
        self.assertEqual(differences(), [])
        later = self.snapshot(TRANSACTIONS, [
            transaction("reverse-after-cutoff", "LATE", after, transaction_status="REVERSAL", direction="CREDIT",
                        original_transaction_id="original-late"),
            transaction("outside-upper", "FUTURE", after),
        ], next_day)
        self.assertEqual(load_transactions(self.conn, later)["inserted"], 2)
        last_day = "2025-12-01"
        last = self.snapshot(TRANSACTIONS, [
            transaction("failed-last-day", "FAILED", f"{last_day}T10:00:00+03:00", transaction_status="FAILED"),
        ], last_day)
        self.assertEqual(load_transactions(self.conn, last)["inserted"], 1)

        eligible = self.conn.execute("""
            SELECT transaction_id FROM dw.fact_transaction
            WHERE source_system=%s AND eligible_transaction_count=1 ORDER BY transaction_id
        """, (self.source,)).fetchall()
        self.assertEqual([key for (key,) in eligible], [
            "duplicate-a", "duplicate-b", "inside-lower", "inside-upper", "original-late", "original-mixed",
            "original-reversed", "outside-lower", "outside-upper",
        ])
        self.assertEqual(self.conn.execute("""
            SELECT count(DISTINCT customer_key), count(DISTINCT account_key) FROM dw.fact_transaction
            WHERE source_system=%s AND transaction_id IN ('duplicate-a','duplicate-b')
        """, (self.source,)).fetchone(), (2, 2))
        self.assertEqual(self.conn.execute(aggregate, (report_day, self.source)).fetchone(), expected)
        self.assertEqual(self.conn.execute(aggregate, (next_day, self.source)).fetchone(),
                         (3, ["SYN-C", "SYN-END", "SYN-FUTURE"]))
        self.assertEqual(self.conn.execute(aggregate, (report_day, self.source + "-OTHER")).fetchone(), (0, None))
        self.assertEqual(active_customers(report_day), [(True, expected[0])])
        self.assertEqual(active_customers(next_day), [(True, 3)])
        self.assertEqual(active_customers("2025-11-02"), [(True, 2)])
        self.assertEqual(active_customers("2025-11-30"), [(True, 1)])
        self.assertEqual(active_customers(last_day), [(True, 0)])
        self.assertEqual(active_customers("2025-12-02"), [])
        self.assertEqual(active_customers(report_day, self.source + "-OTHER"), [])

        facts = self.facts()
        for snapshot in (originals, reversal_at_cutoff, later, last):
            replay = load_transactions(self.conn, snapshot)
            self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(self.facts(), facts)
        self.assertEqual(self.conn.execute(aggregate, (report_day, self.source)).fetchone(), expected)
        self.assertEqual(active_customers(report_day), [(True, expected[0])])
        self.assertEqual(active_customers(next_day), [(True, 3)])
        self.assertEqual(differences(), [])

        original_view = self.conn.execute("""
            SELECT pg_get_viewdef('analytics_test.kpi_006_daily_active_customers'::regclass)
        """).fetchone()[0].strip().removesuffix(";")
        report_date = date.fromisoformat(report_day)
        zero_date = date.fromisoformat(last_day)
        outside_date = date(2025, 12, 2)
        with self.conn.transaction(force_rollback=True), psycopg.ClientCursor(self.conn) as cursor:
            for scenario, replaced_date, mart_date, count, copies, expected_differences in (
                ("off by one", report_date, report_date, 5, 1, [(report_date, 4, 5, 1)]),
                ("null count", report_date, report_date, None, 1, [(report_date, 4, None, 1)]),
                ("duplicate date", report_date, report_date, 4, 2, [(report_date, 4, 4, 2)] * 2),
                ("missing zero day", zero_date, zero_date, 0, 0, [(zero_date, 0, None, None)]),
                ("missing and unexpected dates", report_date, outside_date, 4, 1,
                 [(report_date, 4, None, None), (outside_date, None, 4, 1)]),
            ):
                with self.subTest(scenario=scenario):
                    cursor.execute(f"""
                        CREATE OR REPLACE VIEW analytics_test.kpi_006_daily_active_customers AS
                        SELECT is_synthetic, source_system, report_date, active_customer_count
                        FROM ({original_view}) AS baseline
                        WHERE (source_system, report_date) <> (%s::text, %s::date)
                        UNION ALL
                        SELECT true, %s::text, %s::date, %s::bigint
                        FROM generate_series(1, %s)
                    """, (self.source, replaced_date, self.source, mart_date, count, copies))
                    self.assertEqual(differences(), expected_differences)
        self.assertEqual(active_customers(report_day), [(True, expected[0])])
        self.assertEqual(differences(), [])

    def test_golden_kpi_007_synthetic_digital_transaction_share(self):
        ensure_dbt_built()
        compiled_test = (
            ROOT / "dbt/target/compiled/banking_dw/tests/rec_006_kpi_007_digital_transaction_reconciliation.sql"
        ).read_text(encoding="utf-8")

        def differences():
            return self.conn.execute(f"""
                SELECT transaction_date::text, reversal_date::text, expected_digital_count, mart_digital_count,
                       expected_non_digital_count, mart_non_digital_count,
                       expected_eligible_count, mart_eligible_count, mart_row_count
                FROM ({compiled_test}) AS rec WHERE source_system=%s
                ORDER BY transaction_date, reversal_date
            """, (self.source,)).fetchall()

        self.seed_parties({"SYN-A": ("SYN-C", "USD")})
        sunday, monday = "2025-09-07", "2025-09-08"
        friday_end = "2025-09-05T20:59:59Z"
        saturday_start = "2025-09-05T21:00:00Z"
        saturday_end = "2025-09-06T20:59:59Z"
        sunday_start = "2025-09-06T21:00:00Z"
        initial = [
            event("mobile-assisted", transaction_timestamp=friday_end, amount=99),
            event("branch-late-reversal", transaction_timestamp=friday_end, channel_code="BRANCH", amount=45),
            event("mobile-digital", transaction_timestamp=saturday_start),
            event("internet", channel_code="INTERNET", amount=2),
            event("atm", channel_code="ATM", amount=500),
            event("mobile-reversed"),
            reversal("reversed-at-cutoff", "mobile-reversed", transaction_timestamp=saturday_end),
            event("failed-digital", transaction_status="FAILED"),
            event("cancelled-branch", channel_code="BRANCH", transaction_status="CANCELLED"),
            event("system-fee", channel_code="INTERNET", transaction_type_code="SYN-FEE",
                  is_customer_initiated=False),
        ]
        first = self.snapshot(TRANSACTIONS, initial, SATURDAY)
        self.assertEqual(load_transactions(self.conn, first)["inserted"], len(initial))

        # Use the channel version attached to each event and the last date as the reversal cutoff.
        aggregate = """
            WITH report AS (SELECT %s::date AS start_day, %s::date AS cutoff, %s::text AS source_system),
            counts AS (
                SELECT count(*) FILTER (WHERE ch.is_digital) AS digital,
                       count(*) FILTER (WHERE NOT ch.is_digital) AS non_digital,
                       count(*) AS total
                FROM dw.fact_transaction f JOIN dw.dim_channel ch USING (channel_key)
                JOIN dw.dim_date d ON d.date_key=f.transaction_date_key
                JOIN report r ON r.source_system=f.source_system
                WHERE d.full_date BETWEEN r.start_day AND r.cutoff AND f.eligible_transaction_count=1
                  AND NOT EXISTS (
                      SELECT 1 FROM dw.fact_transaction rev
                      JOIN dw.dim_date rd ON rd.date_key=rev.transaction_date_key
                      WHERE rev.source_system=f.source_system AND rev.original_transaction_id=f.transaction_id
                        AND rev.transaction_status_code='REVERSAL' AND rd.full_date <= r.cutoff
                  )
            )
            SELECT digital, non_digital, total, digital::numeric / nullif(total, 0) FROM counts
        """
        expected = (2, 3, 5, Decimal("0.40"))

        def dbt_share(start_day, cutoff, source):
            return self.conn.execute("""
                SELECT coalesce(sum(digital_transaction_count), 0),
                       coalesce(sum(non_digital_transaction_count), 0),
                       coalesce(sum(eligible_transaction_count), 0),
                       sum(digital_transaction_count) / nullif(sum(eligible_transaction_count), 0)
                FROM analytics_test.kpi_007_digital_transaction_counts
                WHERE source_system=%s AND transaction_date BETWEEN %s AND %s
                  AND (reversal_date IS NULL OR reversal_date > %s)
            """, (source, start_day, cutoff, cutoff)).fetchone()

        self.assertEqual(self.conn.execute(aggregate, (FRIDAY, SATURDAY, self.source)).fetchone(), expected)
        self.assertEqual(dbt_share(FRIDAY, SATURDAY, self.source), expected)
        self.assertEqual(differences(), [])

        later = self.snapshot(TRANSACTIONS, [
            reversal("reversed-after-cutoff", "branch-late-reversal", transaction_timestamp=sunday_start,
                     channel_code="BRANCH", amount=45),
            event("internet-after-cutoff", transaction_timestamp=sunday_start, channel_code="INTERNET"),
            event("only-failed", transaction_timestamp=f"{monday}T10:00:00+03:00", transaction_status="FAILED"),
        ], monday)
        self.assertEqual(load_transactions(self.conn, later)["inserted"], 3)

        self.assertEqual(self.conn.execute("""
            SELECT f.transaction_id, d.full_date::text, ch.channel_code, ch.is_current, ch.is_digital
            FROM dw.fact_transaction f JOIN dw.dim_channel ch USING (channel_key)
            JOIN dw.dim_date d ON d.date_key=f.transaction_date_key
            WHERE f.source_system=%s AND f.transaction_id IN ('mobile-assisted','mobile-digital')
            ORDER BY f.transaction_id
        """, (self.source,)).fetchall(), [
            ("mobile-assisted", FRIDAY, "MOBILE", False, False),
            ("mobile-digital", SATURDAY, "MOBILE", True, True),
        ])
        for start_day, cutoff, golden in (
            (FRIDAY, FRIDAY, (0, 2, 2, 0)),
            (FRIDAY, SATURDAY, expected),
            (FRIDAY, sunday, (3, 2, 5, Decimal("0.60"))),
            (SATURDAY, sunday, (3, 1, 4, Decimal("0.75"))),
            (monday, monday, (0, 0, 0, None)),
        ):
            with self.subTest(start_day=start_day, cutoff=cutoff):
                digital, non_digital, total, share = self.conn.execute(
                    aggregate, (start_day, cutoff, self.source)
                ).fetchone()
                self.assertEqual((digital, non_digital, total, share), golden)
                self.assertEqual(digital + non_digital, total)
                self.assertEqual(dbt_share(start_day, cutoff, self.source), golden)
        self.assertEqual(self.conn.execute(aggregate, (FRIDAY, SATURDAY, self.source + "-OTHER")).fetchone(),
                         (0, 0, 0, None))
        self.assertEqual(dbt_share(FRIDAY, SATURDAY, self.source + "-OTHER"), (0, 0, 0, None))

        buckets_sql = """
            SELECT is_synthetic, transaction_date::text, reversal_date::text,
                   digital_transaction_count, non_digital_transaction_count, eligible_transaction_count
            FROM analytics_test.kpi_007_digital_transaction_counts
            WHERE source_system=%s ORDER BY transaction_date, reversal_date
        """
        buckets = self.conn.execute(buckets_sql, (self.source,)).fetchall()
        self.assertEqual(buckets, [
            (True, FRIDAY, sunday, 0, 1, 1),
            (True, FRIDAY, None, 0, 1, 1),
            (True, SATURDAY, SATURDAY, 1, 0, 1),
            (True, SATURDAY, None, 2, 1, 3),
            (True, sunday, None, 1, 0, 1),
        ])

        facts = self.facts()
        for snapshot in (first, later):
            replay = load_transactions(self.conn, snapshot)
            self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(self.facts(), facts)
        self.assertEqual(self.conn.execute(aggregate, (FRIDAY, SATURDAY, self.source)).fetchone(), expected)
        self.assertEqual(self.conn.execute(buckets_sql, (self.source,)).fetchall(), buckets)
        self.assertEqual(dbt_share(FRIDAY, SATURDAY, self.source), expected)
        self.assertEqual(differences(), [])

        original_view = self.conn.execute("""
            SELECT pg_get_viewdef('analytics_test.kpi_007_digital_transaction_counts'::regclass)
        """).fetchone()[0].strip().removesuffix(";")
        with self.conn.transaction(force_rollback=True), psycopg.ClientCursor(self.conn) as cursor:
            for scenario, reversal_day, digital, non_digital, total, copies, expected_differences in (
                ("balanced but wrong channel split", None, 1, 2, 3, 1, [(SATURDAY, None, 2, 1, 1, 2, 3, 3, 1)]),
                ("wrong total", None, 2, 1, 4, 1, [(SATURDAY, None, 2, 2, 1, 1, 3, 4, 1)]),
                ("null channel count", None, 2, None, 3, 1, [(SATURDAY, None, 2, 2, 1, None, 3, 3, 1)]),
                ("duplicate unreversed bucket", None, 2, 1, 3, 2, [(SATURDAY, None, 2, 2, 1, 1, 3, 3, 2)]),
                ("missing unreversed bucket", None, 2, 1, 3, 0, [(SATURDAY, None, 2, None, 1, None, 3, None, 0)]),
                ("wrong reversal day", sunday, 2, 1, 3, 1,
                 [(SATURDAY, sunday, None, 2, None, 1, None, 3, 1),
                  (SATURDAY, None, 2, None, 1, None, 3, None, 0)]),
            ):
                with self.subTest(scenario=scenario):
                    cursor.execute(f"""
                        CREATE OR REPLACE VIEW analytics_test.kpi_007_digital_transaction_counts AS
                        SELECT is_synthetic, source_system, transaction_date, reversal_date,
                               digital_transaction_count, non_digital_transaction_count, eligible_transaction_count
                        FROM ({original_view}) AS baseline
                        WHERE source_system <> %s OR transaction_date <> %s::date OR reversal_date IS NOT NULL
                        UNION ALL
                        SELECT true, %s::text, %s::date, %s::date, %s::bigint, %s::bigint, %s::bigint
                        FROM generate_series(1, %s)
                    """, (self.source, SATURDAY, self.source, SATURDAY, reversal_day, digital,
                          non_digital, total, copies))
                    self.assertEqual(differences(), expected_differences)
        self.assertEqual(self.conn.execute(buckets_sql, (self.source,)).fetchall(), buckets)
        self.assertEqual(differences(), [])

    def test_golden_kpi_009_synthetic_transaction_count_and_gross_amount(self):
        ensure_dbt_built()
        self.seed_parties({"SYN-A": ("SYN-C", "USD"), "SYN-TRY": ("SYN-C", "TRY")})
        sunday, monday = "2025-09-07", "2025-09-08"
        friday_end = "2025-09-05T20:59:59Z"
        saturday_end = "2025-09-06T20:59:59Z"
        sunday_start = "2025-09-06T21:00:00Z"
        initial = [
            event("try-debit", account_id="SYN-TRY", currency_code="TRY", amount=20,
                  transaction_timestamp=friday_end),
            event("usd-credit", channel_code="INTERNET", direction="CREDIT", amount=1.03),
            event("usd-debit", channel_code="INTERNET", amount=1.99),
            event("branch-original", account_id="SYN-TRY", currency_code="TRY", amount=7.25,
                  channel_code="BRANCH", direction="CREDIT"),
            event("mobile-reversed", amount=10),
            reversal("reverse-at-cutoff", "mobile-reversed", amount=10, transaction_timestamp=saturday_end),
            event("failed", channel_code="INTERNET", amount=90, transaction_status="FAILED"),
            event("cancelled", channel_code="BRANCH", amount=100, transaction_status="CANCELLED"),
            event("fee", transaction_type_code="SYN-FEE", amount=80),
            event("system", is_customer_initiated=False, amount=70),
        ]
        first = self.snapshot(TRANSACTIONS, initial, SATURDAY)
        self.assertEqual(load_transactions(self.conn, first)["inserted"], len(initial))
        later = self.snapshot(TRANSACTIONS, [
            reversal("reverse-after-cutoff", "branch-original", account_id="SYN-TRY", currency_code="TRY",
                     amount=7.25, channel_code="BRANCH", direction="DEBIT", transaction_timestamp=sunday_start),
            event("new-credit", account_id="SYN-TRY", currency_code="TRY", amount=4.75, direction="CREDIT",
                  channel_code="ATM", transaction_timestamp=sunday_start),
            event("only-failed", amount=120, transaction_status="FAILED",
                  transaction_timestamp=f"{monday}T10:00:00+03:00"),
        ], monday)
        self.assertEqual(load_transactions(self.conn, later)["inserted"], 3)

        aggregate = """
            WITH report AS (SELECT %s::date AS start_day, %s::date AS cutoff, %s::text AS source_system),
            events AS (
                SELECT ch.channel_code, f.transaction_status_code, f.amount_try,
                       f.eligible_transaction_count=1 AND NOT EXISTS (
                           SELECT 1 FROM dw.fact_transaction rev
                           JOIN dw.dim_date rd ON rd.date_key=rev.transaction_date_key
                           WHERE rev.source_system=f.source_system AND rev.original_transaction_id=f.transaction_id
                             AND rev.transaction_status_code='REVERSAL' AND rd.full_date <= r.cutoff
                       ) AS eligible
                FROM dw.fact_transaction f JOIN dw.dim_channel ch USING (channel_key)
                JOIN dw.dim_date d ON d.date_key=f.transaction_date_key
                JOIN report r ON r.source_system=f.source_system
                WHERE d.full_date BETWEEN r.start_day AND r.cutoff
            )
            SELECT CASE WHEN grouping(channel_code)=0 THEN 'CHANNEL'
                        WHEN grouping(transaction_status_code)=0 THEN 'STATUS' ELSE 'TOTAL' END,
                   coalesce(channel_code, transaction_status_code), count(*) FILTER (WHERE eligible),
                   coalesce(sum(amount_try) FILTER (WHERE eligible), 0)
            FROM events GROUP BY GROUPING SETS ((), (channel_code), (transaction_status_code))
        """

        def breakdown(start_day, cutoff, source=self.source):
            rows = self.conn.execute(aggregate, (start_day, cutoff, source)).fetchall()
            return {(kind, code): (count, amount) for kind, code, count, amount in rows}

        report_sql = """
            SELECT CASE WHEN grouping(channel_code)=0 THEN 'CHANNEL'
                        WHEN grouping(transaction_status_code)=0 THEN 'STATUS' ELSE 'TOTAL' END,
                   coalesce(channel_code, transaction_status_code),
                   coalesce(sum(eligible_transaction_count) FILTER (WHERE reversal_date IS NULL
                                                                    OR reversal_date > %s::date), 0),
                   coalesce(sum(gross_amount_try) FILTER (WHERE reversal_date IS NULL
                                                          OR reversal_date > %s::date), 0)
            FROM analytics_test.kpi_009_daily_transaction_activity
            WHERE source_system=%s AND transaction_date BETWEEN %s AND %s AND is_synthetic
            GROUP BY GROUPING SETS ((), (channel_code), (transaction_status_code))
        """

        def view_breakdown(start_day, cutoff, source=self.source):
            rows = self.conn.execute(report_sql, (cutoff, cutoff, source, start_day, cutoff)).fetchall()
            return {(kind, code): (count, amount) for kind, code, count, amount in rows}

        def check_breakdown(start_day, cutoff, total, channels):
            result = breakdown(start_day, cutoff)
            self.assertEqual(result[("TOTAL", None)], total)
            self.assertEqual({code: value for (kind, code), value in result.items() if kind == "CHANNEL"}, channels)
            self.assertEqual({code: value for (kind, code), value in result.items() if kind == "STATUS"}, {
                "SUCCESS": total, "FAILED": (0, 0), "CANCELLED": (0, 0), "REVERSAL": (0, 0),
            })
            for dimension in ("CHANNEL", "STATUS"):
                buckets = [value for (kind, _), value in result.items() if kind == dimension]
                self.assertEqual((sum(count for count, _ in buckets), sum(amount for _, amount in buckets)), total)

        expected = (4, Decimal("31.79"))
        check_breakdown(FRIDAY, SATURDAY, expected, {
            "BRANCH": (1, Decimal("7.25")), "INTERNET": (2, Decimal("4.54")), "MOBILE": (1, Decimal("20.00")),
        })
        check_breakdown(FRIDAY, sunday, (4, Decimal("29.29")), {
            "ATM": (1, Decimal("4.75")), "BRANCH": (0, 0), "INTERNET": (2, Decimal("4.54")),
            "MOBILE": (1, Decimal("20.00")),
        })
        self.assertEqual(breakdown(SATURDAY, SATURDAY)[("TOTAL", None)], (3, Decimal("11.79")))
        self.assertEqual(breakdown(monday, monday)[("TOTAL", None)], (0, 0))
        self.assertEqual(breakdown(FRIDAY, SATURDAY, self.source + "-OTHER"), {("TOTAL", None): (0, 0)})
        for start_day, cutoff, source in (
            (FRIDAY, SATURDAY, self.source), (FRIDAY, sunday, self.source),
            (SATURDAY, SATURDAY, self.source), (monday, monday, self.source),
            (FRIDAY, SATURDAY, self.source + "-OTHER"),
        ):
            with self.subTest(start_day=start_day, cutoff=cutoff, source=source):
                self.assertEqual(view_breakdown(start_day, cutoff, source), breakdown(start_day, cutoff, source))

        usd = self.conn.execute("""
            SELECT transaction_id, amount_try, signed_amount_try, fx_rate_date_key FROM dw.fact_transaction
            WHERE source_system=%s AND transaction_id IN ('usd-credit','usd-debit') ORDER BY transaction_id
        """, (self.source,)).fetchall()
        # PostgreSQL rounds each numeric TRY amount to cents before the period sum.
        self.assertEqual(usd, [
            ("usd-credit", Decimal("1.55"), Decimal("1.55"), 20250905),
            ("usd-debit", Decimal("2.99"), Decimal("-2.99"), 20250905),
        ])
        facts = self.facts()
        self.rate(SATURDAY, 2)
        revised = self.snapshot(TRANSACTIONS, list(reversed(initial)), SATURDAY, revision=2)
        revision_load = load_transactions(self.conn, revised)
        self.assertEqual((revision_load["status"], revision_load["inserted"]), ("LOADED", 0))

        # A new event on the same Istanbul date can use the newly available rate.
        with self.conn.transaction(force_rollback=True):
            probe = self.snapshot(TRANSACTIONS, [*initial, event("new-usd", amount=1.03)], SATURDAY, revision=3)
            self.assertEqual(load_transactions(self.conn, probe)["inserted"], 1)
            self.assertEqual(self.conn.execute("""
                SELECT fx_rate_date_key, amount_try FROM dw.fact_transaction
                WHERE source_system=%s AND transaction_id='new-usd'
            """, (self.source,)).fetchone(), (20250906, Decimal("2.06")))
        for snapshot in (first, later, revised):
            replay = load_transactions(self.conn, snapshot)
            self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))
        self.assertEqual(self.facts(), facts)
        self.assertEqual(breakdown(FRIDAY, SATURDAY)[("TOTAL", None)], expected)
        self.assertEqual(view_breakdown(FRIDAY, SATURDAY), breakdown(FRIDAY, SATURDAY))

        compiled = (ROOT / "dbt/target/compiled/banking_dw/tests"
                    / "rec_006_kpi_009_transaction_activity_reconciliation.sql").read_text(encoding="utf-8")

        def differences():
            return self.conn.execute(f"""
                SELECT reversal_date, mart_rows FROM ({compiled}) AS rec
                WHERE source_system=%s ORDER BY reversal_date NULLS FIRST
            """, (self.source,)).fetchall()

        self.assertEqual(differences(), [])
        view = "analytics_test.kpi_009_daily_transaction_activity"
        original = self.conn.execute("SELECT pg_get_viewdef(%s::regclass)", (view,)).fetchone()[0].rstrip(";\n ")
        # Friday has one successful mobile transaction. Monday has one ineligible mobile event.
        for label, day, status, reversed_on, count, amount, copies, expected_rows in (
            ("cent boundary", FRIDAY, "SUCCESS", None, 1, Decimal("20.01"), 1, []),
            ("gross amount", FRIDAY, "SUCCESS", None, 1, Decimal("20.02"), 1, [(None, 1)]),
            ("eligible count", FRIDAY, "SUCCESS", None, 2, 20, 1, [(None, 1)]),
            ("null amount", FRIDAY, "SUCCESS", None, 1, None, 1, [(None, 1)]),
            ("wrong reversal day", FRIDAY, "SUCCESS", SATURDAY, 1, 20, 1,
             [(None, None), (date.fromisoformat(SATURDAY), 1)]),
            ("missing zero group", monday, "FAILED", None, 0, 0, 0, [(None, None)]),
            ("duplicate zero group", monday, "FAILED", None, 0, 0, 2, [(None, 2)]),
        ):
            with self.subTest(label=label), self.conn.transaction(force_rollback=True):
                with psycopg.ClientCursor(self.conn) as cursor:
                    cursor.execute(f"""
                        CREATE OR REPLACE VIEW {view} AS
                        SELECT * FROM ({original}) AS v
                        WHERE (source_system, transaction_date, channel_code, transaction_status_code)
                              <> (%s, %s::date, 'MOBILE', %s) OR reversal_date IS NOT NULL
                        UNION ALL
                        SELECT true, %s, %s::date, %s::date, 'MOBILE', %s, %s::bigint, %s::numeric
                        FROM generate_series(1, %s)
                    """, (self.source, day, status, self.source, day, reversed_on, status, count, amount, copies))
                self.assertEqual(differences(), expected_rows)
        self.assertEqual(differences(), [])
