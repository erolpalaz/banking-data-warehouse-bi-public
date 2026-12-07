"""Classify source rows before PostgreSQL can coerce, round or discard them."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


DUPLICATES = {
    "src_customer": "CUS-002", "src_account": "ACC-008", "src_daily_account_balance": "ACC-004",
    "src_loan": "LOA-002", "src_loan_installment": "LOA-005", "src_loan_payment_allocation": "LOA-007",
    "src_transaction": "TRX-002", "src_fx_rate": "REF-005",
    "src_macro_indicator": "REF-009", "src_sector_benchmark": "REF-009",
}
INTERVALS = {
    "src_customer_segment_history": "CUS-005", "src_account_branch_history": "ACC-007",
    "src_product": "REF-001", "src_branch": "REF-002", "src_channel": "REF-003",
    "src_transaction_type": "REF-004",
}
REQUIRED_IDS = {
    "src_customer": ("customer_id", "CUS-001"), "src_account": ("account_id", "ACC-001"),
    "src_loan": ("loan_id", "LOA-001"), "src_transaction": ("transaction_id", "TRX-001"),
}
SCALES = {"decimal_18_2": (18, 2), "decimal_20_10": (20, 10)}
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}"
                       r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})")


@dataclass
class StagingRow:
    number: int
    values: dict
    errors: set[str] = field(default_factory=set)


def typed_value(value, kind):
    if kind in SCALES:
        precision, scale = SCALES[kind]
        if type(value) in (int, Decimal):
            number = Decimal(value)
            if (number.is_finite() and number.copy_abs() < 10 ** (precision - scale)
                    and number.as_tuple().exponent >= -scale):
                return number
    elif kind == "string" and isinstance(value, str) and value.strip():
        return value
    elif kind == "boolean" and type(value) is bool:
        return value
    elif kind == "integer" and type(value) is int and -(2**31) <= value < 2**31:
        return value
    elif kind == "date" and isinstance(value, str):
        day = date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    elif kind == "timestamp_tz" and isinstance(value, str) and TIMESTAMP.fullmatch(value):
        instant = datetime.fromisoformat(value)
        if instant.utcoffset() is not None:
            return instant
    raise ValueError("Value does not match source type")


def business_errors(dataset, values, day, cutoff):
    if dataset == "src_customer":
        if values.get("customer_status") not in (None, "ACTIVE", "INACTIVE", "CLOSED"):
            yield "CUS-003"
        if values.get("acquisition_date", day) > day:
            yield "CUS-004"
    elif dataset == "src_account":
        opened, closed = values.get("opened_at"), values.get("closed_at")
        if opened and (opened > day or (closed and not opened <= closed <= day)):
            yield "ACC-003"
        if "closed_at" in values and (values.get("account_status") == "CLOSED") != (closed is not None):
            yield "ACC-003"
    elif dataset == "src_loan":
        issued, maturity = values.get("disbursement_date"), values.get("maturity_date")
        if issued and maturity and (issued > day or issued > maturity):
            yield "LOA-004"
    elif dataset == "src_loan_installment":
        if any(values.get(k, 0) < 0 for k in ("scheduled_principal", "scheduled_interest")):
            yield "LOA-006"
    elif dataset == "src_transaction":
        if values.get("amount", 0) < 0:
            yield "TRX-005"
        if values.get("is_customer_initiated") and not values.get("customer_id"):
            yield "TRX-007"
        if values.get("transaction_timestamp") and values["transaction_timestamp"] >= cutoff:
            yield "TRX-003"
    elif dataset == "src_fx_rate":
        if values.get("rate_to_try", 1) <= 0:
            yield "REF-006"
        if values.get("currency_code") == "TRY" and values.get("rate_to_try", 1) != 1:
            yield "REF-007"
    elif dataset in ("src_macro_indicator", "src_sector_benchmark") and not values.get("unit_code"):
        yield "REF-009"


def classify(dataset, schema, records, day, cutoff):
    """Retain all members of an ambiguous grain or overlapping interval in quarantine."""
    result, keys, periods = [], {}, defaultdict(list)
    fields = schema["fields"]
    enums = {k.removeprefix("allowed_"): v for k, v in schema.items() if k.startswith("allowed_")}
    for number, payload in records:
        row = StagingRow(number, {})
        result.append(row)
        if payload.keys() - fields.keys():
            row.errors.add("CON-002")
        for name, kind in fields.items():
            value = payload.get(name)
            if name not in payload:
                row.errors.add("CON-001")
            elif value is None and kind.endswith("_nullable"):
                row.values[name] = None
            elif value is None or (isinstance(value, str) and not value.strip()):
                row.errors.add("CON-001")
            else:
                try:
                    row.values[name] = typed_value(value, kind.removesuffix("_nullable"))
                except (ValueError, OverflowError):
                    row.errors.add("CON-002")
        if dataset in REQUIRED_IDS:
            name, rule = REQUIRED_IDS[dataset]
            if name not in row.values:
                row.errors.add(rule)
        for name, allowed in enums.items():
            if name in row.values and row.values[name] not in allowed:
                row.errors.add("TRX-004" if name == "transaction_status" else "STG-ENUM")
        row.errors.update(business_errors(dataset, row.values, day, cutoff))
        grain = tuple(row.values.get(k) for k in schema["grain"])
        if None in grain:
            continue
        if grain in keys:
            code = DUPLICATES.get(dataset, "STG-GRAIN")
            keys[grain].errors.add(code)
            row.errors.add(code)
        else:
            keys[grain] = row
        if dataset in INTERVALS and "valid_to" in row.values:
            start, end = row.values["valid_from"], row.values["valid_to"]
            if end is not None and end <= start:
                row.errors.add(INTERVALS[dataset])
            else:
                periods[grain[:-1]].append(row)

    for rows in periods.values():
        longest = None
        for row in sorted(rows, key=lambda r: r.values["valid_from"]):
            end = row.values["valid_to"]
            if longest is not None:
                previous_end = longest.values["valid_to"]
                if previous_end is None or row.values["valid_from"] < previous_end:
                    longest.errors.add(INTERVALS[dataset])
                    row.errors.add(INTERVALS[dataset])
                if previous_end is None or (end is not None and end <= previous_end):
                    continue
            longest = row
    return result
