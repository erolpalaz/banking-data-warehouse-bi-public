"""Reconcile Day 3 extracts in business-date order using the recorded source events."""

import calendar
import json
from collections import Counter, defaultdict
from datetime import date, datetime

import yaml

from .day03_contract import CATALOGS, SOURCES
from .synthetic_validation import read_snapshot, require, unique_fields


def check_catalogs(tables, parent, first):
    for name, code in (("src_product", "product_code"), ("src_transaction_type", "transaction_type_code")):
        catalog = tables[name]
        for row in parent.references[name]:
            require(catalog.get((row[code], first)) == row, f"changed Day 2 reference {name}")
        for row in catalog.values():
            require(row["valid_from"] == first and row["valid_to"] is None, "catalog validity")
    fee = tables["src_transaction_type"].get(("SYN-FEE", first), {})
    require(fee.get("is_financial") is True and fee.get("is_kpi_eligible") is False,
            "invalid system fee classification")
    product = tables["src_product"].get(("SYN-PERSONAL", first), {})
    require(product.get("product_family") == "LOAN", "missing loan product")


def check_transactions(rows, seen, reversed_ids, day, parent, cfg, types):
    for key in rows:
        require(key not in seen, "duplicate transaction across dates")
    seen.update(rows)
    for tx in rows.values():
        account = parent.accounts.get(tx["account_id"])
        require(account and account["opened_at"] <= day and
                (account["closed_at"] is None or day < account["closed_at"]), "inactive transaction account")
        require(tx["customer_id"] == account["customer_id"] or
                (tx["customer_id"] is None and not tx["is_customer_initiated"]), "transaction owner")
        require(tx["currency_code"] == account["currency_code"] and tx["amount"] > 0, "transaction money")
        require(tx["channel_code"] in cfg.cohort.channels and tx["transaction_type_code"] in types,
                "transaction reference")
        if tx["transaction_type_code"] == "SYN-FEE":
            require(not tx["is_customer_initiated"] and tx["direction"] == "DEBIT", "system fee semantics")
        original_id = tx["original_transaction_id"]
        if tx["transaction_status"] != "REVERSAL":
            require(original_id is None, "unexpected original transaction")
            continue
        original = seen.get((original_id,))
        require(original and original_id not in reversed_ids and original["transaction_status"] == "SUCCESS",
                "invalid or repeated reversal")
        for field in ("account_id", "customer_id", "currency_code", "amount", "transaction_type_code"):
            require(original[field] == tx[field], f"reversal mismatch {field}")
        require(tx["direction"] != original["direction"] and
                datetime.fromisoformat(tx["transaction_timestamp"]) >
                datetime.fromisoformat(original["transaction_timestamp"]), "reversal chronology or direction")
        reversed_ids.add(original_id)


def check_plan(loan, schedule):
    issued = date.fromisoformat(loan["disbursement_date"])
    require(schedule and sum(row["scheduled_principal"] for row in schedule) == loan["disbursed_principal"],
            "scheduled principal reconciliation")
    for n, row in enumerate(sorted(schedule, key=lambda r: r["installment_no"]), 1):
        due = date.fromisoformat(row["due_date"])
        offset = (due.year - issued.year) * 12 + due.month - issued.month
        require(row["installment_no"] == n and offset == n and
                due.day == min(issued.day, calendar.monthrange(due.year, due.month)[1]), "installment calendar")
        require(row["scheduled_principal"] > 0 and row["scheduled_interest"] >= 0, "installment amount")
    require(max(r["due_date"] for r in schedule) == loan["maturity_date"], "maturity mismatch")


class LoanBook:
    def __init__(self):
        self.previous = {}
        self.remaining = {}
        self.installments = {}
        self.paid_principal = Counter()
        self.paid_interest = Counter()
        self.payments = set()
        self.multi_allocations = 0

    def open_loans(self, day, current, schedules, parent, products, cfg):
        require(self.previous.keys() <= current.keys(), "loan disappeared")
        added = current.keys() - self.previous.keys()
        grouped = defaultdict(list)
        for key, row in schedules.items():
            grouped[(row["loan_id"],)].append(row)
        require(grouped.keys() == added, "missing or late initial schedule")
        for key in added:
            loan = current[key]
            customer = parent.customers.get(loan["customer_id"])
            require(customer and customer["acquisition_date"] <= day, "borrower not acquired")
            require(loan["disbursement_date"] == day and loan["disbursed_principal"] > 0, "invalid origination")
            require(loan["product_code"] in products and loan["currency_code"] in cfg.cohort.currencies
                    and loan["branch_code"] in {r["branch_code"] for r in parent.references["src_branch"]},
                    "loan reference")
            check_plan(loan, grouped[key])
            self.remaining[key] = loan["disbursed_principal"]
        self.installments.update(schedules)
        return added

    def post_payments(self, day, current, payments, allocations, transactions, cfg):
        grouped = defaultdict(list)
        for row in allocations.values():
            grouped[(row["payment_id"],)].append(row)
        require(grouped.keys() == payments.keys(), "payment without allocations or orphan allocation")
        for key, payment in payments.items():
            loan_key = (payment["loan_id"],)
            require(key not in self.payments and loan_key in current, "duplicate payment or unknown loan")
            loan = current[loan_key]
            require(self.previous.get(loan_key, {}).get("loan_status", "ACTIVE") == "ACTIVE",
                    "payment on terminal loan")
            require(payment["payment_date"] == day and payment["currency_code"] == loan["currency_code"]
                    and payment["channel_code"] in cfg.cohort.channels, "payment date or reference")
            if payment["source_transaction_id"] is not None:
                tx = transactions.get((payment["source_transaction_id"],))
                require(tx and tx["transaction_timestamp"][:10] == day and tx["transaction_status"] == "SUCCESS"
                        and tx["customer_id"] == loan["customer_id"] and tx["currency_code"] == payment["currency_code"]
                        and tx["amount"] == payment["payment_total"], "payment transaction lineage")
            total = 0
            for seq, row in enumerate(sorted(grouped[key], key=lambda r: r["allocation_seq"]), 1):
                inst_key = (payment["loan_id"], row["installment_no"])
                inst = self.installments.get(inst_key)
                require(row["allocation_seq"] == seq and inst and inst["due_date"] <= day,
                        "allocation sequence, installment or due date")
                p, interest, fee = (row[k] for k in ("principal_paid", "interest_paid", "fee_paid"))
                require(min(p, interest, fee) >= 0 and p + interest + fee > 0, "invalid allocation amount")
                self.paid_principal[inst_key] += p
                self.paid_interest[inst_key] += interest
                require(self.paid_principal[inst_key] <= inst["scheduled_principal"] and
                        self.paid_interest[inst_key] <= inst["scheduled_interest"], "overpaid installment")
                self.remaining[loan_key] -= p
                total += p + interest + fee
            require(payment["payment_total"] == total, "payment allocation reconciliation")
            self.payments.add(key)
            self.multi_allocations += len(grouped[key]) > 1

    def close_day(self, current, events, added):
        disbursed = set()
        status = {key: self.previous.get(key, {}).get("loan_status", "ACTIVE") for key in current}
        for row in sorted(events.values(), key=lambda r: datetime.fromisoformat(r["event_timestamp"])):
            key = (row["loan_id"],)
            kind = row["event_type"]
            require(key in current and status[key] == "ACTIVE", "event on missing or terminal loan")
            if key in added and kind != "DISBURSED":
                require(key in disbursed, "status event before disbursement")
            loss = row["principal_writeoff"]
            if kind == "WRITE_OFF":
                require(loss == self.remaining[key] and loss > 0, "write-off reconciliation")
                self.remaining[key] -= loss
                status[key] = "WRITTEN_OFF"
            else:
                require(loss == 0, "unexpected write-off amount")
                if kind == "DISBURSED":
                    require(key in added and key not in disbursed, "duplicate or late disbursement")
                    disbursed.add(key)
                elif kind == "CLOSED":
                    require(self.remaining[key] == 0, "closing with principal outstanding")
                    status[key] = "CLOSED"
                else:
                    raise ValueError("unsupported restructuring in fixed-schedule fixture")
        require(disbursed == added, "missing disbursement event")
        for key, row in current.items():
            require(self.remaining[key] >= 0 and row["loan_status"] == status[key], "loan status reconciliation")
            if status[key] == "ACTIVE":
                require(self.remaining[key] > 0, "active loan without principal")
            if key in self.previous:
                require(dict(self.previous[key], loan_status=status[key]) == row, "rewritten loan terms")
        self.previous = current


def validate_day03(folder, cfg, parent, contracts_path):
    doc = json.loads((folder / "manifest.json").read_bytes(), object_pairs_hook=unique_fields)
    require(isinstance(doc, dict) and doc.get("synthetic") is True and doc.get("generator_version") == "day03-v1"
            and doc.get("day02_manifest_sha256") == parent.digest and
            json.dumps(doc.get("settings"), sort_keys=True) == json.dumps(cfg.manifest_settings(), sort_keys=True),
            "fixture settings or parent manifest mismatch")
    days = list(cfg.cohort.dates())
    expected = {f"{day}/{name}.jsonl" for day in days for name in SOURCES}
    expected.update(f"{days[0]}/{name}.jsonl" for name in CATALOGS)
    require(isinstance(doc.get("files"), dict) and doc["files"].keys() == expected, "manifest inventory")
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    require(actual == expected | {"manifest.json"}, "missing or unexpected file")
    schemas = yaml.safe_load(contracts_path.read_text(encoding="utf-8"))["datasets"]
    totals = Counter()
    book = LoanBook()
    transactions, reversals = {}, set()
    for day in days:
        tables = {}
        for name in SOURCES + (CATALOGS if day == days[0] else ()):
            path = f"{day}/{name}.jsonl"
            schema = schemas[name]
            enums = {k.removeprefix("allowed_"): v for k, v in schema.items() if k.startswith("allowed_")}
            try:
                tables[name] = read_snapshot(folder, path, doc["files"][path], schema, enums, day)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from exc
            totals[name] += len(tables[name])
        if day == days[0]:
            check_catalogs(tables, parent, day)
            products = {r["product_code"] for r in tables["src_product"].values() if r["product_family"] == "LOAN"}
            types = {key[0] for key in tables["src_transaction_type"]}
        try:
            check_transactions(tables["src_transaction"], transactions, reversals, day, parent, cfg, types)
            current = tables["src_loan"]
            added = book.open_loans(day, current, tables["src_loan_installment"], parent, products, cfg)
            book.post_payments(day, current, tables["src_loan_payment"], tables["src_loan_payment_allocation"],
                               transactions, cfg)
            book.close_day(current, tables["src_loan_status_event"], added)
        except ValueError as exc:
            raise ValueError(f"{day}: {exc}") from exc
    require(len(book.previous) == cfg.loans and len(transactions) == cfg.transactions, "final cohort size")
    return {"files": len(expected), "rows": sum(totals.values()), "rows_by_source": dict(totals),
            "loans": len(book.previous), "loan_statuses": dict(Counter(r["loan_status"] for r in book.previous.values())),
            "multi_installment_payments": book.multi_allocations, "reversals": len(reversals)}
