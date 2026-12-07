"""CLI deliberately emits only status/counts, not connection details or row data."""

import argparse
import json
import sys
from subprocess import SubprocessError
from datetime import date
from pathlib import Path
from uuid import UUID

import psycopg
import yaml

from .config import connection_info, test_cluster_id, test_connection_info, verify_test_connection
from .currency import CurrencyLoadError, load_currency
from .account import load_account
from .account_balance import AccountBalanceLoadError, load_account_balances
from .loan import load_loan
from .loan_monthly import load_loan_monthly
from .loan_payment_allocation import load_loan_payment_allocations
from .customer import load_customer
from .daily import DailyLoadError
from .dq_rule import RuleCatalogueError, load_dq_rules
from .dq_result import QualityResultError, load_dq_results
from .publication import (
    BRANCH_FEEDS, CHANNEL_FEEDS, CUSTOMER_ACTIVITY_FEEDS, EXECUTIVE_FEEDS, PORTFOLIO_FEEDS,
    decide_branch, decide_channel, decide_customer_activity, decide_executive, decide_portfolio, decide_sector,
)
from .indicator import IndicatorCatalogueError, load_indicators
from .external_indicator import ExternalIndicatorLoadError, load_external_indicators
from .fx_rate import FxRateLoadError, load_fx_rates
from .catalogue import CatalogueLoadError, load_catalogue
from .day02_contract import Settings
from .day03_contract import LendingSettings, ParentFixture
from .lending_validation import validate_day03
from .ingestion import ingest_snapshot
from .migrations import migrate
from .rehearsal import rehearse
from .staging import ReconciliationError, stage_snapshot
from .synthetic import generate_day02
from .synthetic_lending import generate_day03
from .synthetic_validation import validate_day02
from .transaction import TransactionLoadError, load_transactions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate")
    sub.add_parser("check-db")
    gate = sub.add_parser("decide-sector-publication", help="Record a synthetic sector publication decision")
    gate.add_argument("--decision-id", type=UUID, required=True)
    gate.add_argument("--as-of", type=date.fromisoformat, required=True)
    for feed in ("macro", "sector"):
        gate.add_argument(f"--{feed}-source", required=True)
        gate.add_argument(f"--{feed}-date", type=date.fromisoformat, required=True)
    gate.add_argument("--test-db", action="store_true")
    channel_gate = sub.add_parser("decide-channel-publication", help="Record a synthetic channel publication decision")
    channel_gate.add_argument("--decision-id", type=UUID, required=True)
    channel_gate.add_argument("--as-of", type=date.fromisoformat, required=True)
    for feed in CHANNEL_FEEDS:
        flag = feed.replace("_", "-")
        channel_gate.add_argument(f"--{flag}-source", required=True)
        channel_gate.add_argument(f"--{flag}-date", type=date.fromisoformat, required=True)
    channel_gate.add_argument("--test-db", action="store_true")
    activity_gate = sub.add_parser("decide-customer-activity-publication",
                                   help="Record a synthetic customer activity publication decision")
    activity_gate.add_argument("--decision-id", type=UUID, required=True)
    activity_gate.add_argument("--as-of", type=date.fromisoformat, required=True)
    activity_gate.add_argument("--source", required=True)
    for feed in CUSTOMER_ACTIVITY_FEEDS:
        activity_gate.add_argument(f"--{feed.replace('_', '-')}-date", type=date.fromisoformat, required=True)
    activity_gate.add_argument("--test-db", action="store_true")
    portfolio_gate = sub.add_parser("decide-portfolio-publication",
                                    help="Record a synthetic loan portfolio quality publication decision")
    portfolio_gate.add_argument("--decision-id", type=UUID, required=True)
    portfolio_gate.add_argument("--as-of", type=date.fromisoformat, required=True)
    portfolio_gate.add_argument("--source", required=True)
    portfolio_gate.add_argument("--fx-source", required=True)
    for feed in PORTFOLIO_FEEDS:
        portfolio_gate.add_argument(f"--{feed.replace('_', '-')}-date", type=date.fromisoformat, required=True)
    portfolio_gate.add_argument("--test-db", action="store_true")
    executive_gate = sub.add_parser("decide-executive-publication",
                                    help="Record a synthetic executive KPI publication decision")
    executive_gate.add_argument("--decision-id", type=UUID, required=True)
    executive_gate.add_argument("--as-of", type=date.fromisoformat, required=True)
    executive_gate.add_argument("--source", required=True)
    executive_gate.add_argument("--fx-source", required=True)
    for feed in EXECUTIVE_FEEDS:
        executive_gate.add_argument(f"--{feed.replace('_', '-')}-date", type=date.fromisoformat, required=True)
    executive_gate.add_argument("--test-db", action="store_true")
    branch_gate = sub.add_parser("decide-branch-publication",
                                 help="Record a synthetic branch performance publication decision")
    branch_gate.add_argument("--decision-id", type=UUID, required=True)
    branch_gate.add_argument("--as-of", type=date.fromisoformat, required=True)
    branch_gate.add_argument("--source", required=True)
    branch_gate.add_argument("--fx-source", required=True)
    for feed in BRANCH_FEEDS:
        branch_gate.add_argument(f"--{feed.replace('_', '-')}-date", type=date.fromisoformat, required=True)
    branch_gate.add_argument("--test-db", action="store_true")
    rules = sub.add_parser("load-dq-rules", help="Load versioned rules from the quality catalogue")
    rules.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    quality = sub.add_parser("load-data-quality-results", help="Publish evaluated counts for one pipeline run")
    quality.add_argument("--pipeline-run-id", required=True, type=UUID)
    quality.add_argument("--run-date", required=True, type=date.fromisoformat, help="Logical quality run date")
    quality.add_argument("--results", required=True, type=Path, help="JSON array of evaluated rule results")
    quality.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    indicators = sub.add_parser("load-indicator", help="Publish dated definitions into dw.dim_indicator")
    indicators.add_argument("--catalogue", type=Path, required=True, help="Indicator catalogue YAML")
    indicators.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    observations = sub.add_parser("load-external-indicators", help="Load staged external indicator observations")
    observations.add_argument("--snapshot-id", required=True, type=UUID)
    observations.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    currency = sub.add_parser("load-currency", help="Load a staged ISO catalogue into dw.dim_currency")
    currency.add_argument("--snapshot-id", required=True, type=UUID)
    currency.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    fx_rates = sub.add_parser("load-fx-rates", help="Load staged daily FX rates into dw.fact_fx_rate_daily")
    fx_rates.add_argument("--snapshot-id", required=True, type=UUID)
    fx_rates.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    balances = sub.add_parser("load-account-balances", help="Load staged daily account balances with as-of FX")
    balances.add_argument("--snapshot-id", required=True, type=UUID)
    balances.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    transactions = sub.add_parser("load-transactions", help="Load staged transaction events with as-of FX")
    transactions.add_argument("--snapshot-id", required=True, type=UUID)
    transactions.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    customer = sub.add_parser("load-customer", help="Load a daily customer extract with its segment history")
    customer.add_argument("--snapshot-id", required=True, type=UUID)
    customer.add_argument("--segment-snapshot-id", required=True, type=UUID)
    customer.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    account = sub.add_parser("load-account", help="Load daily accounts and their servicing-branch history")
    account.add_argument("--snapshot-id", required=True, type=UUID)
    account.add_argument("--branch-snapshot-id", required=True, type=UUID)
    account.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    loan = sub.add_parser("load-loan", help="Load a daily loan snapshot with its status events")
    loan.add_argument("--snapshot-id", required=True, type=UUID)
    loan.add_argument("--event-snapshot-id", required=True, type=UUID)
    loan.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    monthly_loans = sub.add_parser("load-loan-monthly", help="Load the reconciled month-end loan fact")
    monthly_loans.add_argument("--snapshot-id", required=True, type=UUID)
    monthly_loans.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    allocations = sub.add_parser("load-loan-payment-allocations", help="Load reconciled loan payment allocations")
    allocations.add_argument("--payment-snapshot-id", required=True, type=UUID)
    allocations.add_argument("--allocation-snapshot-id", required=True, type=UUID)
    allocations.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    catalogues = {"load-channel": "channel", "load-transaction-type": "transaction_type",
                  "load-product": "product", "load-branch": "branch"}
    for command, kind in catalogues.items():
        catalogue = sub.add_parser(command, help=f"Load staged history into dw.dim_{kind}")
        catalogue.add_argument("--snapshot-id", required=True, type=UUID)
        catalogue.add_argument("--test-db", action="store_true", help="Use the verified Compose test database")
    rehearsal = sub.add_parser("rehearse-week02", help="Generate, load and audit the synthetic test fixture")
    rehearsal.add_argument("--output", required=True, type=Path)
    rehearsal.add_argument("--config", type=Path, help="Alternate synthetic scenario YAML")
    stage = sub.add_parser("stage", help="Classify one completed raw snapshot and verify row conservation")
    stage.add_argument("--snapshot-id", type=UUID, required=True)
    generate = sub.add_parser("generate-day02")
    generate.add_argument("--output", type=Path, required=True)
    validate = sub.add_parser("validate-day02")
    validate.add_argument("--input", type=Path, required=True)
    lending = sub.add_parser("generate-day03")
    lending.add_argument("--output", type=Path, required=True)
    reconcile = sub.add_parser("validate-day03")
    reconcile.add_argument("--input", type=Path, required=True)
    for command in (lending, reconcile):
        command.add_argument("--day02", type=Path, required=True, help="Completed Day 2 fixture")
    for command in (generate, validate, lending, reconcile):
        command.add_argument("--config", type=Path, help="Alternate synthetic scenario YAML")
    load = sub.add_parser("ingest")
    load.add_argument("--source", required=True)
    load.add_argument("--dataset", required=True)
    load.add_argument("--extract-date", type=date.fromisoformat, required=True)
    load.add_argument("--revision", type=int, default=1)
    load.add_argument("--file", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "rehearse-week02":
        try:
            report = rehearse(args.root, args.output, args.config or args.root / "metadata/synthetic_scenarios.yml")
            print(json.dumps(report))
            return 0
        except (OSError, SubprocessError, psycopg.Error) as exc:
            print(f"Rehearsal failed ({type(exc).__name__}); check the test service and output path.", file=sys.stderr)
        except (ValueError, RuntimeError, KeyError, TypeError, yaml.YAMLError) as exc:
            print(f"Rehearsal failed ({type(exc).__name__}); check fixture validation and the load audit.",
                  file=sys.stderr)
        return 1
    if args.command in ("generate-day02", "validate-day02", "generate-day03", "validate-day03"):
        try:
            metadata = args.root / "metadata"
            config = args.config or metadata / "synthetic_scenarios.yml"
            contracts = metadata / "source_contracts.yml"
            if args.command.startswith("generate-"):
                output = args.output.resolve()
                if (args.root / "data/generated").resolve() not in output.parents:
                    raise ValueError("Choose a new directory under data/generated/")
                if any((p / "manifest.json").is_file() for p in output.parents):
                    raise ValueError("Choose an output outside existing fixtures")
            if args.command.endswith("day03"):
                settings = LendingSettings.load(config)
                parent = ParentFixture.load(args.day02, settings, contracts)
                if args.command == "generate-day03":
                    result = generate_day03(output, settings, parent)
                else:
                    result = validate_day03(args.input, settings, parent, contracts)
            elif args.command == "generate-day02":
                result = generate_day02(output, Settings.load(config))
            else:
                result = validate_day02(args.input, Settings.load(config), contracts)
            print(json.dumps(result))
            return 0
        except (ValueError, OSError, TypeError, KeyError, yaml.YAMLError) as exc:
            print(f"{args.command} failed: {exc}", file=sys.stderr)
            return 1
    try:
        use_test = getattr(args, "test_db", False)
        cluster = test_cluster_id(args.root) if use_test else None
        dsn = test_connection_info(args.root) if use_test else connection_info(args.root)
        with psycopg.connect(dsn, autocommit=True) as conn:
            if use_test:
                verify_test_connection(conn, cluster)
            if args.command in catalogues:
                result = load_catalogue(conn, args.snapshot_id, args.root / "metadata", catalogues[args.command])
            elif args.command == "load-currency":
                result = load_currency(conn, args.snapshot_id, args.root / "metadata")
            elif args.command == "load-fx-rates":
                result = load_fx_rates(conn, args.snapshot_id)
            elif args.command == "load-account-balances":
                result = load_account_balances(conn, args.snapshot_id)
            elif args.command == "load-transactions":
                result = load_transactions(conn, args.snapshot_id)
            elif args.command == "load-dq-rules":
                result = load_dq_rules(conn, args.root / "metadata/data_quality_rules.yml")
            elif args.command == "load-data-quality-results":
                result = load_dq_results(conn, args.pipeline_run_id, args.run_date,
                                         json.loads(args.results.read_text(encoding="utf-8")))
            elif args.command == "decide-sector-publication":
                result = decide_sector(conn, args.decision_id, args.as_of, args.macro_source, args.macro_date,
                                       args.sector_source, args.sector_date)
            elif args.command == "decide-channel-publication":
                feeds = {name: (getattr(args, f"{name}_source"), getattr(args, f"{name}_date"))
                         for name in CHANNEL_FEEDS}
                result = decide_channel(conn, args.decision_id, args.as_of, feeds)
            elif args.command == "decide-customer-activity-publication":
                dates = {feed: getattr(args, f"{feed}_date") for feed in CUSTOMER_ACTIVITY_FEEDS}
                result = decide_customer_activity(conn, args.decision_id, args.as_of, args.source, dates)
            elif args.command == "decide-portfolio-publication":
                dates = {feed: getattr(args, f"{feed}_date") for feed in PORTFOLIO_FEEDS}
                result = decide_portfolio(conn, args.decision_id, args.as_of, args.source, args.fx_source, dates)
            elif args.command == "decide-executive-publication":
                dates = {feed: getattr(args, f"{feed}_date") for feed in EXECUTIVE_FEEDS}
                result = decide_executive(conn, args.decision_id, args.as_of, args.source, args.fx_source, dates)
            elif args.command == "decide-branch-publication":
                dates = {feed: getattr(args, f"{feed}_date") for feed in BRANCH_FEEDS}
                result = decide_branch(conn, args.decision_id, args.as_of, args.source, args.fx_source, dates)
            elif args.command == "load-indicator":
                result = load_indicators(conn, args.catalogue)
            elif args.command == "load-external-indicators":
                result = load_external_indicators(conn, args.snapshot_id)
            elif args.command == "load-customer":
                result = load_customer(conn, args.snapshot_id, args.segment_snapshot_id)
            elif args.command == "load-account":
                result = load_account(conn, args.snapshot_id, args.branch_snapshot_id)
            elif args.command == "load-loan":
                result = load_loan(conn, args.snapshot_id, args.event_snapshot_id)
            elif args.command == "load-loan-monthly":
                result = load_loan_monthly(conn, args.snapshot_id)
            elif args.command == "load-loan-payment-allocations":
                result = load_loan_payment_allocations(conn, args.payment_snapshot_id, args.allocation_snapshot_id)
            elif args.command == "migrate":
                result = {"applied": migrate(conn, args.root / "sql/migrations")}
            elif args.command == "check-db":
                result = {"postgres_version": conn.execute("SHOW server_version").fetchone()[0]}
            elif args.command == "stage":
                result = stage_snapshot(conn, args.snapshot_id, args.root / "metadata")
            else:
                contract = yaml.safe_load(
                    (args.root / "metadata/source_contracts.yml").read_text(encoding="utf-8")
                )
                result = ingest_snapshot(
                    conn, source=args.source, dataset=args.dataset,
                    extract_date=args.extract_date, revision=args.revision,
                    content=args.file.read_bytes(), allowed_datasets=set(contract["datasets"]),
                )
        print(json.dumps(result))
        if args.command in ("decide-sector-publication", "decide-channel-publication",
                            "decide-customer-activity-publication", "decide-portfolio-publication",
                            "decide-executive-publication", "decide-branch-publication"
                            ) and result["decision"] == "BLOCKED":
            return 2
        return 0
    except (ReconciliationError, CurrencyLoadError, CatalogueLoadError, DailyLoadError,
            RuleCatalogueError, QualityResultError, IndicatorCatalogueError, ExternalIndicatorLoadError,
            FxRateLoadError, AccountBalanceLoadError,
            TransactionLoadError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Operation failed ({type(exc).__name__}); check local setup and audit status.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
