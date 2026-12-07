"""Publish explicitly dated indicator definitions from a governed YAML catalogue."""

import hashlib
import json
from datetime import date
from pathlib import Path

import yaml


class IndicatorCatalogueError(ValueError):
    """The submitted catalogue cannot be published."""


_ATTRIBUTES = (
    "source_organization", "source_series_code", "indicator_name_tr", "indicator_name_en",
    "frequency_code", "unit_code", "aggregation_semantics",
)
_FIELDS = {"indicator_code", "effective_from", *_ATTRIBUTES}


class _CatalogueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        keys = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in keys:
                raise IndicatorCatalogueError("Expected unique text keys in indicator catalogue YAML")
            keys.add(key)
        return super().construct_mapping(node, deep=deep)


def indicator_rows(catalogue):
    definitions = catalogue["indicators"] if isinstance(catalogue, dict) and catalogue.keys() == {"indicators"} else None
    if not isinstance(definitions, list) or not definitions:
        raise IndicatorCatalogueError("Expected a nonempty indicators list")
    rows = []
    codes = set()
    for definition in definitions:
        if not isinstance(definition, dict) or definition.keys() != _FIELDS:
            raise IndicatorCatalogueError("An indicator definition must supply all declared fields")
        code = definition["indicator_code"]
        start = definition["effective_from"]
        attributes = tuple(definition[field] for field in _ATTRIBUTES)
        if not all(isinstance(value, str) and value.strip() and value == value.strip()
                   for value in (code, *attributes)):
            raise IndicatorCatalogueError("Expected nonempty text without surrounding whitespace")
        if code in codes or code in {"UNKNOWN", "NOT_APPLICABLE"}:
            raise IndicatorCatalogueError("Duplicate or reserved indicator code")
        if isinstance(start, str):
            try:
                parsed = date.fromisoformat(start)
            except ValueError:
                raise IndicatorCatalogueError("Expected an effective date in YYYY-MM-DD format") from None
            if parsed.isoformat() != start:
                raise IndicatorCatalogueError("Expected an effective date in YYYY-MM-DD format")
            start = parsed
        if type(start) is not date:
            raise IndicatorCatalogueError("Expected an effective date in YYYY-MM-DD format")
        if start == date.max:
            raise IndicatorCatalogueError("Expected an effective date before 9999-12-31")
        codes.add(code)
        rows.append((code, start, attributes))
    return sorted(rows)


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode("utf-8")).hexdigest()


def load_indicators(conn, catalogue_path: Path):
    try:
        catalogue = yaml.load(catalogue_path.read_text(encoding="utf-8"), Loader=_CatalogueLoader)
    except (OSError, UnicodeError, yaml.YAMLError):
        raise IndicatorCatalogueError("Unable to read indicator catalogue YAML") from None
    rows = indicator_rows(catalogue)
    catalogue_hash = _digest([(code, start.isoformat(), attributes) for code, start, attributes in rows])
    inserted = closed = 0
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(610315)")
        previous = conn.execute("""
            SELECT matched_count FROM audit.indicator_dimension_load WHERE catalogue_hash=%s
        """, (catalogue_hash,)).fetchone()
        if previous is not None:
            return dict(status="REPLAYED", catalogue_hash=catalogue_hash, matched=previous[0], inserted=0, closed=0)
        for code, start, attributes in rows:
            digest = _digest(attributes)
            current = conn.execute("""
                SELECT indicator_key, effective_from, record_hash, is_current
                FROM dw.dim_indicator WHERE indicator_code=%s AND indicator_key > 0
                ORDER BY effective_from DESC LIMIT 1 FOR UPDATE
            """, (code,)).fetchone()
            if current is not None:
                key, current_start, current_hash, is_current = current
                if not is_current or start < current_start or (start == current_start and digest != current_hash):
                    raise IndicatorCatalogueError("Cannot restate a published indicator period")
                if digest == current_hash:
                    continue
                conn.execute("""
                    UPDATE dw.dim_indicator SET effective_to=%s, last_batch_id=%s WHERE indicator_key=%s
                """, (start, catalogue_hash, key))
                closed += 1
            conn.execute("""
                INSERT INTO dw.dim_indicator
                    (indicator_code, effective_from, effective_to, source_organization, source_series_code,
                     indicator_name_tr, indicator_name_en, frequency_code, unit_code, aggregation_semantics,
                     record_hash, load_batch_id, last_batch_id)
                VALUES (%s,%s,date '9999-12-31',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (code, start, *attributes, digest, catalogue_hash, catalogue_hash))
            inserted += 1
        conn.execute("""
            INSERT INTO audit.indicator_dimension_load (catalogue_hash, matched_count, inserted_count, closed_count)
            VALUES (%s,%s,%s,%s)
        """, (catalogue_hash, len(rows), inserted, closed))
    return dict(status="LOADED", catalogue_hash=catalogue_hash, matched=len(rows), inserted=inserted, closed=closed)
