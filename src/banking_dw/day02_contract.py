"""Day 2 fixture settings and the subset of source contracts in scope."""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import yaml


DAILY = ("src_customer", "src_customer_segment_history", "src_account", "src_account_branch_history")
REFERENCES = ("src_product", "src_branch", "src_channel", "src_transaction_type", "src_currency")
VERSION = 1
ISO_NUMERIC = {"TRY": "949", "USD": "840", "EUR": "978"}
CHANNEL_CLASS = {"MOBILE": "DIGITAL", "INTERNET": "DIGITAL", "BRANCH": "BRANCH",
                 "ATM": "SELF_SERVICE", "POS": "POS"}
SEGMENTS = ("MASS", "AFFLUENT")
BRANCHES = ("SYN-B01", "SYN-B02", "SYN-B03")
PRODUCTS = ("SYN-DEMAND", "SYN-TERM")


@dataclass(frozen=True)
class Settings:
    seed: int
    start: date
    end: date
    customers: int
    accounts: int
    currencies: tuple
    channels: tuple

    def __post_init__(self):
        if type(self.seed) is not int:
            raise ValueError("Seed must be an integer")
        if any(type(n) is not int or n < 1 for n in (self.customers, self.accounts)):
            raise ValueError("Customer and account counts must be positive integers")
        if type(self.start) is not date or type(self.end) is not date or self.end < self.start:
            raise ValueError("Expected an inclusive range of business dates")
        for codes, known in ((self.currencies, ISO_NUMERIC), (self.channels, CHANNEL_CLASS)):
            if not codes or len(set(codes)) != len(codes) or not set(codes) <= known.keys():
                raise ValueError("Empty, duplicate or unsupported reference codes")

    @classmethod
    def load(cls, path: Path):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        repro, baseline = doc["reproducibility"], doc["baseline"]
        if repro["timezone"] != "Europe/Istanbul" or repro["deterministic_ids"] is not True:
            raise ValueError("Unsupported calendar or identifier policy")
        return cls(repro["random_seed"], repro["business_date_start"], repro["business_date_end"],
                   baseline["customers"], baseline["accounts"], tuple(baseline["currencies"]),
                   tuple(baseline["channels"]))

    def dates(self):
        for offset in range((self.end - self.start).days + 1):
            yield (self.start + timedelta(days=offset)).isoformat()

    def manifest_settings(self):
        return {"seed": self.seed, "start": self.start.isoformat(), "end": self.end.isoformat(),
                "timezone": "Europe/Istanbul", "customers": self.customers, "accounts": self.accounts,
                "currencies": list(self.currencies), "channels": list(self.channels)}
