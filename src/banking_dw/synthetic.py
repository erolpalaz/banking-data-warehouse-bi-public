"""Deterministic, explicitly synthetic operational source extracts."""

import hashlib
import json
import random
from datetime import timedelta
from pathlib import Path

from .day02_contract import BRANCHES, CHANNEL_CLASS, DAILY, ISO_NUMERIC, PRODUCTS, SEGMENTS, VERSION, Settings


def reference_rows(settings):
    start = settings.start.isoformat()

    def dated(rows):
        return [dict(row, valid_from=start, valid_to=None) for row in rows]

    return {
        "src_product": dated({"product_code": p, "product_family": "DEPOSIT"} for p in PRODUCTS),
        "src_branch": dated({"branch_code": b, "region_code": f"SYN-R{i % 2 + 1}"}
                            for i, b in enumerate(BRANCHES)),
        "src_channel": dated({"channel_code": c, "channel_class": CHANNEL_CLASS[c],
                              "is_digital": CHANNEL_CLASS[c] == "DIGITAL"} for c in settings.channels),
        "src_transaction_type": dated([
            {"transaction_type_code": "SYN-TRANSFER", "is_financial": True, "is_kpi_eligible": True},
            {"transaction_type_code": "SYN-INQUIRY", "is_financial": False, "is_kpi_eligible": False},
        ]),
        "src_currency": [{"currency_code": c, "iso_numeric_code": ISO_NUMERIC[c]}
                         for c in settings.currencies],
    }


def intervals(owner, field, values, start, change, end, rng):
    first = rng.choice(values)
    rows = [dict(owner, **{field: first}, valid_from=start, valid_to=change or end)]
    if change:
        second = rng.choice([value for value in values if value != first])
        rows.append(dict(owner, **{field: second}, valid_from=change, valid_to=end))
    return rows


def plan_cohort(settings):
    rng = random.Random(settings.seed)
    days = (settings.end - settings.start).days

    def iso(offset):
        return (settings.start + timedelta(days=offset)).isoformat()

    customers, segments, accounts, branches = [], [], [], []
    acquired = []
    for i in range(settings.customers):
        offset = 0 if i == 0 else rng.randint(0, days)
        acquired.append(offset)
        owner = {"customer_id": f"SYN-C{i + 1:06d}"}
        customers.append(dict(owner, customer_type="INDIVIDUAL", acquisition_date=iso(offset),
                              customer_status="ACTIVE", city_code=f"{rng.randint(1, 81):02d}"))
        change = None
        if i % 5 == 0 and offset < days:
            change = iso(offset + max(1, (days - offset) // 2))
        segments.extend(intervals(owner, "segment_code", SEGMENTS, iso(offset), change, None, rng))

    for i in range(settings.accounts):
        customer = i % settings.customers
        opened = 0 if i == 0 else rng.randint(acquired[customer], days)
        owner = {"account_id": f"SYN-A{i + 1:06d}"}
        close = None
        if i % 7 == 0 and days > opened:
            close = days if i == 0 else rng.randint(opened + 1, days)
        last_service = days if close is None else close - 1
        change = None
        if i % 4 == 0 and opened < last_service:
            change = iso(opened + max(1, (last_service - opened) // 2))
        end = iso(close) if close is not None else None
        accounts.append(dict(owner, customer_id=customers[customer]["customer_id"],
                             product_code=rng.choice(PRODUCTS), currency_code=rng.choice(settings.currencies),
                             opened_at=iso(opened), closed_at=end, account_status="ACTIVE",
                             is_technical=(i % 31 == 30)))
        branches.extend(intervals(owner, "branch_code", BRANCHES, iso(opened), change, end, rng))
    return customers, segments, accounts, branches


def history_as_of(rows, day):
    for row in rows:
        if row["valid_from"] <= day:
            end = row["valid_to"]
            yield dict(row, valid_to=end if end and end <= day else None)


def accounts_as_of(rows, day):
    for row in rows:
        if row["opened_at"] <= day:
            end = row["closed_at"]
            if end and end <= day:
                yield dict(row, account_status="CLOSED")
            else:
                yield dict(row, closed_at=None)


def write_snapshot(folder, dataset, rows, *, encode=None):
    digest = hashlib.sha256()
    row_count = byte_count = 0
    path = folder / (dataset + ".jsonl")
    with path.open("xb") as stream:
        for row in rows:
            record = encode(row) if encode else json.dumps(row, separators=(",", ":"), sort_keys=True)
            line = (record + "\n").encode("utf-8")
            stream.write(line)
            digest.update(line)
            byte_count += len(line)
            row_count += 1
    return {"rows": row_count, "bytes": byte_count, "sha256": digest.hexdigest()}


def generate_day02(output: Path, settings: Settings):
    output.mkdir(parents=True, exist_ok=False)
    customers, segments, accounts, branches = plan_cohort(settings)
    files = {}
    for day in settings.dates():
        folder = output / day
        folder.mkdir()
        snapshots = dict(zip(DAILY, (
            (row for row in customers if row["acquisition_date"] <= day),
            history_as_of(segments, day), accounts_as_of(accounts, day), history_as_of(branches, day),
        ), strict=True))
        if day == settings.start.isoformat():
            snapshots.update(reference_rows(settings))
        for dataset, rows in snapshots.items():
            files[f"{day}/{dataset}.jsonl"] = write_snapshot(folder, dataset, rows)

    manifest = {"generator_version": VERSION, "synthetic": True, "settings": settings.manifest_settings(),
                "files": files}
    pending = output / "manifest.pending"
    pending.write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    pending.rename(output / "manifest.json")
    return {"files": len(files), "rows": sum(entry["rows"] for entry in files.values())}
