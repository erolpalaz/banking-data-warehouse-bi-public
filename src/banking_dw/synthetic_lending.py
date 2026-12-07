"""Day 3 synthetic loan snapshots, contractual schedules and dated event extracts."""

import calendar
import json
import random
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from .day03_contract import SOURCES
from .synthetic import write_snapshot


def money(cents):
    return Decimal(cents).scaleb(-2)


def encode_record(row):
    # Keep fixed-point amounts as JSON numbers without conversion to binary floats.
    def token(value):
        return format(value, "f") if isinstance(value, Decimal) else json.dumps(value)
    return "{" + ",".join(json.dumps(k) + ":" + token(row[k]) for k in sorted(row)) + "}"


def monthly_due(start, number):
    year, month = divmod(start.year * 12 + start.month - 1 + number, 12)
    month += 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def account_window(row, end):
    start = date.fromisoformat(row["opened_at"])
    last = date.fromisoformat(row["closed_at"]) - timedelta(days=1) if row["closed_at"] else end
    return start, last


def book_loan(i, account, issued, branch, cfg, rng, daily):
    loan_id = f"SYN-L{i + 1:06d}"
    principal = rng.randint(500_000, 10_000_000)
    term = rng.choice((3, 4, 6))
    schedule = []
    for n in range(1, term + 1):
        portion = principal // term + (n <= principal % term)
        due = monthly_due(issued, n)
        interest = max(1, portion // 100)
        schedule.append((due, portion, interest))
        daily[issued]["src_loan_installment"].append(dict(
            loan_id=loan_id, installment_no=n, due_date=due.isoformat(),
            scheduled_principal=money(portion), scheduled_interest=money(interest)))

    loan = dict(loan_id=loan_id, customer_id=account["customer_id"], currency_code=account["currency_code"],
                product_code="SYN-PERSONAL", branch_code=branch, disbursement_date=issued.isoformat(),
                maturity_date=schedule[-1][0].isoformat(), disbursed_principal=money(principal),
                loan_status="ACTIVE")

    def event(day, kind, writeoff=0):
        daily[day]["src_loan_status_event"].append(dict(
            loan_id=loan_id, event_timestamp=f"{day}T18:00:00+03:00", event_type=kind,
            principal_writeoff=money(writeoff)))

    event(issued, "DISBURSED")
    outstanding = principal
    partial = i % 11 == 0
    write_off = i % 17 == 1
    pending = []
    for n, (due, portion, interest) in enumerate(schedule, 1):
        if due > cfg.cohort.end or ((partial or write_off) and n > 1):
            break
        if partial or write_off:
            portion //= 2
        pending.append((n, portion, interest))
        # Some borrowers settle two installments in one payment on the second due date.
        if i % 4 == 2 and not (partial or write_off) and n % 2 and n < term:
            continue
        payment_id = f"SYN-P{i + 1:06d}-{n:02d}"
        total = sum(p + interest_part for _, p, interest_part in pending)
        daily[due]["src_loan_payment"].append(dict(
            payment_id=payment_id, loan_id=loan_id, payment_date=due.isoformat(),
            payment_total=money(total), currency_code=account["currency_code"],
            channel_code=rng.choice(cfg.cohort.channels), source_transaction_id=None))
        for seq, (installment, p, interest_part) in enumerate(pending, 1):
            daily[due]["src_loan_payment_allocation"].append(dict(
                payment_id=payment_id, allocation_seq=seq, installment_no=installment,
                principal_paid=money(p), interest_paid=money(interest_part), fee_paid=money(0)))
            outstanding -= p
        pending.clear()

    terminal = None
    if write_off and issued + timedelta(days=45) <= cfg.cohort.end:
        terminal = issued + timedelta(days=45)
        event(terminal, "WRITE_OFF", outstanding)
        status = "WRITTEN_OFF"
    elif outstanding == 0:
        terminal = schedule[-1][0]
        event(terminal, "CLOSED")
        status = "CLOSED"
    else:
        status = "ACTIVE"
    return loan, terminal, status


def transaction_events(cfg, rng, accounts, daily):
    i = 0
    while i < cfg.transactions:
        account = accounts[0] if i == 0 else rng.choice(accounts)
        start, last = account_window(account, cfg.cohort.end)
        day = start if i == 0 else start + timedelta(days=rng.randint(0, (last - start).days))
        fee = i % 13 == 3
        status = "FAILED" if i % 13 == 2 else "SUCCESS"
        tx = dict(transaction_id=f"SYN-T{i + 1:08d}", account_id=account["account_id"],
                  customer_id=None if fee else account["customer_id"], transaction_timestamp=f"{day}T10:00:00+03:00",
                  transaction_type_code="SYN-FEE" if fee else "SYN-TRANSFER",
                  channel_code=rng.choice(cfg.cohort.channels), transaction_status=status,
                  currency_code=account["currency_code"], amount=money(rng.randint(1, 100_000)),
                  direction="DEBIT" if fee else rng.choice(("DEBIT", "CREDIT")),
                  is_customer_initiated=not fee, original_transaction_id=None)
        daily[day]["src_transaction"].append(tx)
        i += 1
        if (i - 1) % 19 == 0 and i < cfg.transactions and not fee and status == "SUCCESS":
            reversal_day = min(last, day + timedelta(days=1))
            reversal = dict(tx, transaction_id=f"SYN-T{i + 1:08d}", original_transaction_id=tx["transaction_id"],
                            transaction_status="REVERSAL", transaction_timestamp=f"{reversal_day}T11:00:00+03:00",
                            direction="CREDIT" if tx["direction"] == "DEBIT" else "DEBIT")
            daily[reversal_day]["src_transaction"].append(reversal)
            i += 1


def generate_day03(output, cfg, parent):
    output.mkdir(parents=True, exist_ok=False)
    rng = random.Random(cfg.cohort.seed)
    daily = defaultdict(lambda: defaultdict(list))
    accounts = sorted(parent.accounts.values(), key=lambda r: (r["opened_at"], r["account_id"]))
    loans = []
    for i in range(cfg.loans):
        account = accounts[0] if i < 2 else rng.choice(accounts)
        first, last = account_window(account, cfg.cohort.end)
        issued = first if i < 2 else first + timedelta(days=rng.randint(0, (last - first).days))
        branch = next(r["branch_code"] for r in parent.branches[account["account_id"]]
                      if r["valid_from"] <= issued.isoformat() and
                      (r["valid_to"] is None or issued.isoformat() < r["valid_to"]))
        loans.append(book_loan(i, account, issued, branch, cfg, rng, daily))
    transaction_events(cfg, rng, accounts, daily)
    start = cfg.cohort.start
    validity = dict(valid_from=start.isoformat(), valid_to=None)
    daily[start]["src_product"] = [*parent.references["src_product"],
                                   dict(validity, product_code="SYN-PERSONAL", product_family="LOAN")]
    daily[start]["src_transaction_type"] = [*parent.references["src_transaction_type"],
                                            dict(validity, transaction_type_code="SYN-FEE",
                                                 is_financial=True, is_kpi_eligible=False)]
    files = {}
    for day in cfg.cohort.dates():
        as_of = date.fromisoformat(day)
        tables = {name: daily[as_of][name] for name in SOURCES}
        tables["src_loan"] = [dict(loan, loan_status=status) if terminal and terminal <= as_of else loan
                              for loan, terminal, status in loans if loan["disbursement_date"] <= day]
        if as_of == start:
            tables.update({name: daily[start][name] for name in ("src_product", "src_transaction_type")})
        folder = output / day
        folder.mkdir()
        for name, rows in tables.items():
            files[f"{day}/{name}.jsonl"] = write_snapshot(folder, name, rows, encode=encode_record)
    manifest = dict(synthetic=True, generator_version="day03-v1", day02_manifest_sha256=parent.digest,
                    settings=cfg.manifest_settings(), files=files)
    pending = output / "manifest.pending"
    pending.write_bytes((json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode())
    pending.rename(output / "manifest.json")
    return {"files": len(files), "rows": sum(e["rows"] for e in files.values())}
