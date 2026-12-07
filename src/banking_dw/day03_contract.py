"""Configuration and dependency on a validated Day 2 source fixture."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from .day02_contract import Settings
from .synthetic_validation import validate_day02

SOURCES = ("src_loan", "src_loan_installment", "src_loan_payment",
           "src_loan_payment_allocation", "src_loan_status_event", "src_transaction")
CATALOGS = ("src_product", "src_transaction_type")


@dataclass(frozen=True)
class LendingSettings:
    cohort: Settings
    loans: int
    transactions: int

    def __post_init__(self):
        for count in (self.loans, self.transactions):
            if type(count) is not int or count <= 0:
                raise ValueError("Loan and transaction counts must be positive integers")

    @classmethod
    def load(cls, path):
        baseline = yaml.safe_load(path.read_text(encoding="utf-8"))["baseline"]
        return cls(Settings.load(path), baseline["loans"], baseline["transactions"])

    def manifest_settings(self):
        return dict(self.cohort.manifest_settings(), loans=self.loans, transactions=self.transactions)


@dataclass
class ParentFixture:
    digest: str
    customers: dict
    accounts: dict
    branches: dict
    references: dict

    @classmethod
    def load(cls, folder: Path, cfg, contracts):
        validate_day02(folder, cfg.cohort, contracts)
        def rows(day, source):
            file = folder / day.isoformat() / (source + ".jsonl")
            return [json.loads(line) for line in file.read_bytes().splitlines()]

        start, end = cfg.cohort.start, cfg.cohort.end
        customers = {r["customer_id"]: r for r in rows(end, "src_customer")}
        accounts = {r["account_id"]: r for r in rows(end, "src_account")}
        branches = {}
        for row in rows(end, "src_account_branch_history"):
            branches.setdefault(row["account_id"], []).append(row)
        refs = {name: rows(start, name) for name in (*CATALOGS, "src_branch")}
        digest = hashlib.sha256((folder / "manifest.json").read_bytes()).hexdigest()
        return cls(digest, customers, accounts, branches, refs)
