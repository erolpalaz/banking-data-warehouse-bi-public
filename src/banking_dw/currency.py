"""Load conformed Type 0 currency members from one completed staging revision."""

import hashlib
import json
from pathlib import Path
from uuid import UUID

import yaml

from .day02_contract import ISO_NUMERIC


class CurrencyLoadError(ValueError):
    """A catalogue, staging or Type 0 invariant failed."""


def currency_attributes(code, numeric, model):
    if code not in ISO_NUMERIC or numeric != ISO_NUMERIC[code]:
        raise CurrencyLoadError("Unrecognised currency or mismatched ISO numeric code")
    try:
        currency = model["attributes_by_code"][code]
        name, minor_unit = currency["currency_name"], currency["minor_unit"]
    except KeyError as exc:
        raise CurrencyLoadError("Currency metadata is incomplete") from exc
    if not isinstance(name, str) or not name.strip() or type(minor_unit) is not int or not 0 <= minor_unit <= 9:
        raise CurrencyLoadError("Currency name or minor unit is invalid")
    reporting = code == model["reporting_currency"]
    attributes = (code, numeric, name, minor_unit, reporting)
    encoded = json.dumps(attributes, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return (*attributes, hashlib.sha256(encoded).hexdigest())


def load_currency(conn, snapshot_id: UUID, metadata: Path):
    model = yaml.safe_load((metadata / "dimensional_model.yml").read_text(encoding="utf-8"))
    dimension = next(d for d in model["dimensions"] if d["name"] == "dim_currency")
    reference = dict(dimension, reporting_currency=model["reporting_currency"])
    if reference["reporting_currency"] not in reference["attributes_by_code"]:
        raise CurrencyLoadError("Reporting currency is missing from the reference catalogue")

    with conn.transaction():
        # Different synthetic runs can introduce the same global ISO member concurrently.
        conn.execute("SELECT pg_advisory_xact_lock(610301)")
        source = conn.execute("""
            SELECT s.source_system, s.row_count, g.accepted_count, g.quarantined_count
            FROM audit.snapshot_inventory s JOIN audit.staging_run g USING (snapshot_id)
            WHERE s.snapshot_id=%s AND s.dataset_code='src_currency' AND s.status='SUCCEEDED'
        """, (snapshot_id,)).fetchone()
        if source is None:
            raise CurrencyLoadError("Expected a completed staging run for src_currency")
        system, raw_count, accepted, quarantined = source
        if quarantined or raw_count != accepted:
            raise CurrencyLoadError("Currency catalogue contains quarantined or missing rows")
        rows = conn.execute("""
            SELECT c.currency_code, c.iso_numeric_code,
                   (c.currency_code = r.payload->>'currency_code'
                    AND c.iso_numeric_code = r.payload->>'iso_numeric_code') AS matches_raw
            FROM stg.currency c JOIN raw.source_record r USING (snapshot_id, record_no)
            WHERE c.snapshot_id=%s ORDER BY c.currency_code
        """, (snapshot_id,)).fetchall()
        if len(rows) != accepted or not all(matches for _, _, matches in rows):
            raise CurrencyLoadError("Staged catalogue differs from its raw input")
        prior = conn.execute("SELECT matched_count FROM audit.currency_dimension_load WHERE snapshot_id=%s",
                             (snapshot_id,)).fetchone()
        inserted = 0
        for code, numeric, _ in rows:
            attributes = currency_attributes(code, numeric, reference)
            existing = conn.execute("""
                SELECT currency_code, iso_numeric_code, currency_name, minor_unit, is_reporting_currency, record_hash
                FROM dw.dim_currency WHERE currency_code=%s
            """, (code,)).fetchone()
            if existing is not None:
                if existing != attributes:
                    raise CurrencyLoadError("Type 0 currency attributes conflict with the stored member")
            elif prior:
                raise CurrencyLoadError("Previously loaded currency member is missing")
            else:
                conn.execute("""
                    INSERT INTO dw.dim_currency
                        (currency_code,iso_numeric_code,currency_name,minor_unit,is_reporting_currency,
                         record_hash,source_system,load_batch_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (*attributes, system, snapshot_id))
                inserted += 1
        if prior is None:
            conn.execute("""
                INSERT INTO audit.currency_dimension_load (snapshot_id, matched_count, inserted_count)
                VALUES (%s,%s,%s)
            """, (snapshot_id, accepted, inserted))
        elif prior[0] != accepted:
            raise CurrencyLoadError("Currency load count differs from prior audit")

    return {"snapshot_id": str(snapshot_id), "status": "REPLAYED" if prior else "LOADED",
            "matched": accepted, "inserted": inserted}
