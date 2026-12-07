"""Load full, ordered Type 2 reference catalogues, preserving published keys."""

import hashlib
import json
from datetime import date

import yaml


class CatalogueLoadError(ValueError):
    """The staged catalogue cannot be reconciled with warehouse history."""


def channel_attributes(labels, group, digital):
    name, facing = labels.get("channel_name"), labels.get("is_customer_facing")
    if not isinstance(name, str) or not name.strip() or type(facing) is not bool:
        raise CatalogueLoadError("Missing channel reference attributes")
    return name, group, digital, facing


def branch_attributes(labels, region):
    name = labels.get("branch_name")
    if not all(isinstance(value, str) and value.strip() for value in (name, region)):
        raise CatalogueLoadError("Missing branch name or region")
    return name, region


def transaction_type_attributes(labels, financial, eligible):
    name, group = labels.get("transaction_type_name"), labels.get("transaction_group")
    if not all(isinstance(value, str) and value.strip() for value in (name, group)):
        raise CatalogueLoadError("Missing transaction type reference attributes")
    return name, group, financial, eligible


# Only these application-defined identifiers are interpolated into SQL.
_LAYOUTS = {
    "branch": ("c.region_code", "branch_name,region_code", branch_attributes, 610306),
    "product": ("c.product_family", "product_name,product_domain,product_group,product_category",
                None, 610305),
    "channel": ("c.channel_class, c.is_digital", "channel_name,channel_group,is_digital,is_customer_facing",
                channel_attributes, 610303),
    "transaction_type": ("c.is_financial, c.is_kpi_eligible",
                         "transaction_type_name,transaction_group,is_financial,is_active_customer_eligible",
                         transaction_type_attributes, 610304),
}


def product_periods(labels, family, start, end, day):
    """Intersect a source period with hierarchy changes known by the extract date."""
    name = labels.get("product_name")
    history = labels.get("hierarchy")
    if not isinstance(name, str) or not name.strip() or family not in ("DEPOSIT", "LOAN"):
        raise CatalogueLoadError("Missing product name or unsupported product family")
    if not isinstance(history, dict) or not history or not all(type(d) is date for d in history):
        raise CatalogueLoadError("Expected dated product hierarchy metadata")
    known = sorted(d for d in history if d <= day and d < end)
    if not known or known[0] > start:
        raise CatalogueLoadError("No product hierarchy covers the start of the source period")
    initial = max(d for d in known if d <= start)
    segments = []
    for effective in (initial, *(d for d in known if d > start)):
        row = history[effective]
        if not isinstance(row, dict):
            raise CatalogueLoadError("Invalid product hierarchy")
        group, category = row.get("group"), row.get("category")
        if not all(isinstance(value, str) and value.strip() for value in (group, category)):
            raise CatalogueLoadError("Missing product group or category")
        attributes = (name, family, group, category)
        if not segments or segments[-1][1] != attributes:
            segments.append((max(start, effective), attributes))
    for i, (begin, attributes) in enumerate(segments):
        stop = segments[i + 1][0] if i + 1 < len(segments) else end
        yield begin, stop, attributes


def load_catalogue(conn, snapshot_id, metadata, kind):
    staging_fields, target_fields, enrich, lock_seed = _LAYOUTS[kind]
    type_one_name = kind in ("branch", "product")
    model = yaml.safe_load((metadata / "dimensional_model.yml").read_text(encoding="utf-8"))
    reference = next(d["attributes_by_code"] for d in model["dimensions"] if d["name"] == f"dim_{kind}")
    with conn.transaction():
        source = conn.execute("""
            SELECT s.source_system, s.source_extract_date, s.revision, s.row_count,
                   g.accepted_count, g.quarantined_count
            FROM audit.snapshot_inventory s JOIN audit.staging_run g USING (snapshot_id)
            WHERE s.snapshot_id=%s AND s.dataset_code=%s AND s.status='SUCCEEDED'
        """, (snapshot_id, f"src_{kind}")).fetchone()
        if source is None:
            raise CatalogueLoadError(f"Expected a completed staging run for src_{kind}")
        system, day, revision, raw, accepted, quarantine = source
        if raw != accepted or quarantine:
            raise CatalogueLoadError("Catalogue has missing or quarantined rows")
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, %s))", (system, lock_seed))
        prior = conn.execute(f"SELECT matched_count FROM audit.{kind}_dimension_load WHERE snapshot_id=%s",
                             (snapshot_id,)).fetchone()
        if prior is not None:
            return dict(snapshot_id=str(snapshot_id), status="REPLAYED", matched=prior[0], inserted=0, closed=0)
        latest = conn.execute(f"""
            SELECT source_extract_date, revision
            FROM audit.{kind}_dimension_load JOIN raw.snapshot USING (snapshot_id)
            WHERE source_system=%s ORDER BY source_extract_date DESC, revision DESC LIMIT 1
        """, (system,)).fetchone()
        if latest and (day, revision) <= latest:
            raise CatalogueLoadError("Unapplied catalogue is older than the active load")
        rows = conn.execute(f"""
            SELECT c.{kind}_code, c.valid_from, c.valid_to, {staging_fields},
                   r.payload = (to_jsonb(c) - 'snapshot_id' - 'record_no') AS matches_raw
            FROM stg.{kind} c JOIN raw.source_record r USING (snapshot_id, record_no)
            WHERE c.snapshot_id=%s ORDER BY c.{kind}_code, c.valid_from
        """, (snapshot_id,)).fetchall()
        if len(rows) != accepted or not all(row[-1] for row in rows):
            raise CatalogueLoadError("Staged catalogue differs from raw")
        existing = {(code, start): (end, digest) for code, start, end, digest in conn.execute(f"""
            SELECT {kind}_code,effective_from,effective_to,record_hash FROM dw.dim_{kind}
            WHERE source_system=%s AND {kind}_key > 0
        """, (system,))}
        versions = []
        for code, start, end, *values, _ in rows:
            if start > day or start >= date.max:
                raise CatalogueLoadError("Invalid effective boundary")
            labels = reference.get(code, {})
            if kind == "product":
                for begin, stop, attributes in product_periods(labels, values[0], start, end or date.max, day):
                    versions.append((code, begin, stop, attributes))
            else:
                versions.append((code, start, end or date.max, enrich(labels, *values)))
        if existing.keys() - {(code, start) for code, start, _, _ in versions}:
            raise CatalogueLoadError("Full catalogue omitted a stored version")
        inserted = closed = 0
        for code, start, end, attributes in versions:
            tracked = attributes[1:] if type_one_name else attributes
            digest = hashlib.sha256(json.dumps(tracked, ensure_ascii=False).encode("utf-8")).hexdigest()
            old = existing.get((code, start))
            if old is None:
                if type_one_name and latest and start <= latest[0]:
                    raise CatalogueLoadError(f"Retroactive {kind} version requires an explicit correction")
                params = (system, code, start, end, *attributes, digest, snapshot_id, snapshot_id)
                placeholders = ", ".join(["%s"] * len(params))
                conn.execute(f"""
                    INSERT INTO dw.dim_{kind}
                        (source_system,{kind}_code,effective_from,effective_to,{target_fields},
                         record_hash,load_batch_id,last_batch_id)
                    VALUES ({placeholders})
                """, params)
                inserted += 1
            elif old != (end, digest):
                if type_one_name:
                    can_close = old[1] == digest and latest[0] < end < old[0]
                else:
                    can_close = old == (date.max, digest)
                if not can_close:
                    raise CatalogueLoadError("Historical restatement requires an explicit correction")
                conn.execute(f"""
                    UPDATE dw.dim_{kind} SET effective_to=%s, last_batch_id=%s, updated_at=clock_timestamp()
                    WHERE source_system=%s AND {kind}_code=%s AND effective_from=%s
                """, (end, snapshot_id, system, code, start))
                closed += 1
            if old is not None and type_one_name:
                conn.execute(f"""
                    UPDATE dw.dim_{kind} SET {kind}_name=%s, last_batch_id=%s, updated_at=clock_timestamp()
                    WHERE source_system=%s AND {kind}_code=%s AND effective_from=%s
                      AND {kind}_name IS DISTINCT FROM %s
                """, (attributes[0], snapshot_id, system, code, start, attributes[0]))
        conn.execute(f"""
            INSERT INTO audit.{kind}_dimension_load (snapshot_id,matched_count,inserted_count,closed_count)
            VALUES (%s,%s,%s,%s)
        """, (snapshot_id, len(versions), inserted, closed))
    return dict(snapshot_id=str(snapshot_id), status="LOADED", matched=len(versions), inserted=inserted, closed=closed)
