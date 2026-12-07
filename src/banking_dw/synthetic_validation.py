"""Validate saved extracts against the source contracts, without replaying generation."""

import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import yaml

from .day02_contract import CHANNEL_CLASS, DAILY, ISO_NUMERIC, REFERENCES, SEGMENTS, VERSION, Settings


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON field")
    return result


def check_fields(row, fields, day, enums):
    require(isinstance(row, dict) and row.keys() == fields.keys(), "missing or unexpected field")
    for key, kind in fields.items():
        value = row[key]
        if kind.endswith("_nullable") and value is None:
            continue
        if kind == "boolean":
            require(type(value) is bool, f"expected boolean {key}")
        elif kind in ("string", "string_nullable"):
            require(isinstance(value, str) and value.strip(), f"expected nonempty string {key}")
        elif kind in ("date", "date_nullable"):
            require(isinstance(value, str) and date.fromisoformat(value).isoformat() == value,
                    f"expected ISO date {key}")
            if key not in ("due_date", "maturity_date"):
                require(value <= day, f"future date {key}")
        elif kind == "decimal_18_2":
            require(type(value) in (Decimal, int) and abs(value) < 10**16
                    and Decimal(value).as_tuple().exponent >= -2, f"invalid decimal {key}")
        elif kind == "integer":
            require(type(value) is int, f"expected integer {key}")
        elif kind == "timestamp_tz":
            require(isinstance(value, str), f"expected timestamp {key}")
            instant = datetime.fromisoformat(value)
            require(instant.utcoffset() == timedelta(hours=3)
                    and instant.date().isoformat() == day, f"event outside Istanbul extract date {key}")
        else:
            raise ValueError(f"unsupported contract type {kind}")
    for key, allowed in enums.items():
        require(row[key] in allowed, f"invalid enum {key}")


def read_snapshot(folder, path, entry, schema, enums, day):
    data = (folder / path).read_bytes()
    require(type(entry) is dict and type(entry.get("bytes")) is int
            and entry["bytes"] == len(data), "byte count mismatch")
    require(entry.get("sha256") == hashlib.sha256(data).hexdigest(), "SHA-256 mismatch")
    rows = {}
    for line in data.decode("utf-8").splitlines():
        row = json.loads(line, object_pairs_hook=unique_fields, parse_float=Decimal)
        check_fields(row, schema["fields"], day, enums)
        key = tuple(row[k] for k in schema["grain"])
        require(key not in rows, "duplicate business key")
        rows[key] = row
    require(type(entry.get("rows")) is int and entry["rows"] == len(rows), "row count mismatch")
    return rows


def check_references(refs, settings, day):
    for name in REFERENCES:
        require(refs[name], f"empty reference {name}")
        for row in refs[name].values():
            if "valid_from" in row:
                require(row["valid_from"] == day and row["valid_to"] is None,
                        f"reference validity {name}")
    currencies = {r["currency_code"]: r["iso_numeric_code"] for r in refs["src_currency"].values()}
    require(currencies == {c: ISO_NUMERIC[c] for c in settings.currencies}, "currency catalogue")
    channels = {r["channel_code"]: (r["channel_class"], r["is_digital"])
                for r in refs["src_channel"].values()}
    require(channels == {c: (CHANNEL_CLASS[c], CHANNEL_CLASS[c] == "DIGITAL")
                         for c in settings.channels}, "channel catalogue")


def check_history(entities, periods, owner, first, end=None):
    grouped = defaultdict(list)
    for row in periods.values():
        grouped[(row[owner],)].append(row)
    require(grouped.keys() == entities.keys(), f"missing or orphan history {owner}")
    for key, rows in grouped.items():
        entity = entities[key]
        expected_start = entity[first]
        for row in sorted(rows, key=lambda r: r["valid_from"]):
            start, stop = row["valid_from"], row["valid_to"]
            require(start == expected_start, f"history overlap or gap {owner}")
            require(stop is None or start < stop, f"empty or reversed interval {owner}")
            expected_start = stop
        require(expected_start == (entity[end] if end else None), f"history terminal gap {owner}")


def check_business(snapshots, refs):
    customers, segments, accounts, branches = (snapshots[name] for name in DAILY)
    products = {key[0] for key in refs["src_product"]}
    offices = {key[0] for key in refs["src_branch"]}
    for row in accounts.values():
        owner = customers.get((row["customer_id"],))
        require(owner is not None, "unknown customer reference")
        require(owner["acquisition_date"] <= row["opened_at"], "opening before acquisition")
        require(row["product_code"] in products, "unknown product reference")
        require((row["currency_code"],) in refs["src_currency"], "unknown currency reference")
        close = row["closed_at"]
        require((close is None) == (row["account_status"] == "ACTIVE"), "inconsistent account status")
        require(close is None or close > row["opened_at"], "invalid closing date")
    require(all(r["branch_code"] in offices for r in branches.values()), "unknown branch reference")
    check_history(customers, segments, "customer_id", "acquisition_date")
    check_history(accounts, branches, "account_id", "opened_at", "closed_at")


def check_progression(previous, current, day):
    """Project today's observable changes back by one day and compare both images."""
    first_fields = ("acquisition_date", "valid_from", "opened_at", "valid_from")
    for name, first in zip(DAILY, first_fields, strict=True):
        old, new = previous.get(name, {}), current[name]
        require(old.keys() <= new.keys(), f"disappearing record {name}")
        for key, row in new.items():
            if key not in old:
                require(row[first] == day, f"backdated first appearance {name}")
                continue
            prior = old[key]
            if row == prior:
                continue
            projected = row.copy()
            if row.get("valid_to") == day:
                projected["valid_to"] = None
            if name == "src_account" and row["closed_at"] == day:
                projected.update(closed_at=None, account_status="ACTIVE")
            require(projected == prior, f"rewritten history {name}")


def validate_day02(folder: Path, settings: Settings, contracts_path: Path):
    contracts = yaml.safe_load(contracts_path.read_text(encoding="utf-8"))["datasets"]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"),
                          object_pairs_hook=unique_fields)
    require(isinstance(manifest, dict), "expected a manifest object")
    require(manifest.get("synthetic") is True and type(manifest.get("generator_version")) is int
            and manifest["generator_version"] == VERSION, "unknown or unlabelled fixture")
    require(json.dumps(manifest.get("settings"), sort_keys=True) ==
            json.dumps(settings.manifest_settings(), sort_keys=True), "manifest settings mismatch")
    entries = manifest["files"]
    days = list(settings.dates())
    expected = {f"{day}/{name}.jsonl" for day in days for name in DAILY}
    expected.update(f"{days[0]}/{name}.jsonl" for name in REFERENCES)
    require(isinstance(entries, dict) and entries.keys() == expected, "incomplete manifest inventory")
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    require(actual == expected | {"manifest.json"}, "missing or unexpected file")
    enums = {
        "src_customer": {"customer_type": ("INDIVIDUAL",), "customer_status": ("ACTIVE", "INACTIVE", "CLOSED")},
        "src_customer_segment_history": {"segment_code": SEGMENTS},
        "src_account": {"account_status": contracts["src_account"]["allowed_account_status"]},
        "src_product": {"product_family": ("DEPOSIT",)},
    }
    previous, refs = {}, {}
    totals = defaultdict(int)
    for day in days:
        snapshots = {}
        for name in (REFERENCES if day == days[0] else ()) + DAILY:
            path = f"{day}/{name}.jsonl"
            try:
                rows = read_snapshot(folder, path, entries[path], contracts[name], enums.get(name, {}), day)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from exc
            totals[name] += len(rows)
            if name in REFERENCES:
                refs[name] = rows
            else:
                snapshots[name] = rows
        if day == days[0]:
            check_references(refs, settings, day)
        try:
            check_business(snapshots, refs)
            check_progression(previous, snapshots, day)
        except ValueError as exc:
            raise ValueError(f"{day}: {exc}") from exc
        previous = snapshots
    require(len(previous["src_customer"]) == settings.customers, "final customer count")
    require(len(previous["src_account"]) == settings.accounts, "final account count")
    return {"files": len(entries), "rows": sum(totals.values()), "rows_by_source": dict(totals)}
