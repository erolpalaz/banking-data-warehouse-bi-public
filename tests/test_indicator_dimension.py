import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from uuid import uuid4

import psycopg
import yaml

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.external_indicator import ExternalIndicatorLoadError, load_external_indicators
from banking_dw.indicator import IndicatorCatalogueError, indicator_rows, load_indicators
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_snapshot

ROOT = Path(__file__).resolve().parents[1]
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def synthetic_definition(**overrides):
    return {
        "indicator_code": "SYNTHETIC_TEST:RATE",
        "effective_from": "2026-01-01",
        "source_organization": "SYNTHETIC_TEST",
        "source_series_code": "MOCK_RATE",
        "indicator_name_tr": "Sentetik oran",
        "indicator_name_en": "Synthetic rate",
        "frequency_code": "MONTHLY",
        "unit_code": "PERCENT",
        "aggregation_semantics": "AVERAGE",
        **overrides,
    }


class IndicatorCatalogueTest(unittest.TestCase):
    def test_explicit_definition_and_date(self):
        quoted = indicator_rows({"indicators": [synthetic_definition()]})
        unquoted = indicator_rows({"indicators": [synthetic_definition(effective_from=date(2026, 1, 1))]})
        self.assertEqual(quoted[0][:2], ("SYNTHETIC_TEST:RATE", date(2026, 1, 1)))
        self.assertEqual(quoted, unquoted)
        with self.assertRaisesRegex(IndicatorCatalogueError, "YYYY-MM-DD"):
            indicator_rows({"indicators": [synthetic_definition(effective_from="20260101")]})

    def test_missing_invalid_and_duplicate_definitions_are_rejected(self):
        incomplete, valid = synthetic_definition(), synthetic_definition()
        del incomplete["frequency_code"]
        for definitions in ([incomplete], [synthetic_definition(effective_from="9999-12-31")],
                            [synthetic_definition(unit_code=" ")], [synthetic_definition(indicator_code="UNKNOWN")],
                            [synthetic_definition(indicator_code="NOT_APPLICABLE")], [valid, valid], []):
            with self.subTest(definitions=definitions), self.assertRaises(IndicatorCatalogueError):
                indicator_rows({"indicators": definitions})

    def test_repeated_yaml_key_is_rejected_before_opening_a_transaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "indicators.yml"
            path.write_text("indicators: []\nindicators: []\n", encoding="utf-8")
            with self.assertRaises(IndicatorCatalogueError):
                load_indicators(None, path)


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class IndicatorDimensionTest(unittest.TestCase):
    def test_observation_revisions_namespaces_conflicts_and_lineage(self):
        with psycopg.connect(os.environ["BANKING_TEST_DSN"], autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")
            with tempfile.TemporaryDirectory() as tmp, conn.transaction(force_rollback=True):
                source = "SYN-OBS-" + uuid4().hex
                code = source + ":RATE"
                sector_code = source + "/SECTOR:RATE"
                path = Path(tmp) / "indicators.yml"
                for effective, unit in (("2025-01-01", "PERCENT"), ("2025-04-01", "INDEX")):
                    path.write_text(yaml.safe_dump({"indicators": [
                        synthetic_definition(indicator_code=code, effective_from=effective, unit_code=unit),
                        synthetic_definition(indicator_code=sector_code, effective_from=effective, unit_code="INDEX"),
                    ]}), encoding="utf-8")
                    load_indicators(conn, path)
                macro, sector = "src_macro_indicator", "src_sector_benchmark"

                def snapshot(dataset, rows, revision=1, compact=False):
                    separators = (",", ":") if compact else (", ", ": ")
                    content = "".join(json.dumps(row, separators=separators) + "\n" for row in rows).encode()
                    key = ingest_snapshot(conn, source=source, dataset=dataset, extract_date=date(2025, 5, 1),
                                          revision=revision, content=content, allowed_datasets={dataset})["snapshot_id"]
                    stage_snapshot(conn, key, ROOT / "metadata")
                    return key

                original = dict(indicator_code=code, observation_date="2025-03-31", revision_number=1,
                                observation_value=-2.25, unit_code="PERCENT",
                                published_at="2025-04-01T21:30:00Z", source_label="Synthetic provider")
                updated = dict(original, revision_number=2, observation_value=-1.25,
                               published_at="2025-04-20T10:00:00+03:00")
                current = dict(original, observation_date="2025-04-01", unit_code="INDEX", observation_value=103)

                first = snapshot(macro, [updated, current])
                self.assertEqual(load_external_indicators(conn, first)["inserted"], 2)
                older = snapshot(macro, [original], revision=2)
                self.assertEqual(load_external_indicators(conn, older)["inserted"], 1)
                different_dataset = snapshot(sector, [
                    dict(original, observation_value=8),
                    dict(original, indicator_code=sector_code, unit_code="INDEX", observation_value=12),
                ])
                self.assertEqual(load_external_indicators(conn, different_dataset)["inserted"], 2)
                query = """
                    SELECT dataset_code,observation_date_key,revision_number,observation_value,publication_date_key,
                           f.unit_code,i.effective_from,is_latest_revision,source_observation_id,
                           f.loaded_at,f.load_batch_id::text
                    FROM dw.v_external_indicator_observation f JOIN dw.dim_indicator i USING (indicator_key)
                    WHERE f.source_system=%s ORDER BY dataset_code,f.unit_code='INDEX',observation_date_key,revision_number
                """
                published = conn.execute(query, (source,)).fetchall()
                self.assertEqual([row[:8] for row in published], [
                    (macro, 20250331, 1, -2.25, 20250402, "PERCENT", date(2025, 1, 1), False),
                    (macro, 20250331, 2, -1.25, 20250420, "PERCENT", date(2025, 1, 1), True),
                    (macro, 20250401, 1, 103, 20250402, "INDEX", date(2025, 4, 1), True),
                    (sector, 20250331, 1, 8, 20250402, "PERCENT", date(2025, 1, 1), True),
                    (sector, 20250331, 1, 12, 20250402, "INDEX", date(2025, 1, 1), True),
                ])
                self.assertEqual(published[0][8], f"{older}:1")
                equivalent = snapshot(macro, [original], revision=3, compact=True)
                self.assertEqual(load_external_indicators(conn, equivalent)["inserted"], 0)
                conn.execute("SET LOCAL TIME ZONE 'Pacific/Honolulu'")
                for key in (first, older, different_dataset, equivalent):
                    replay = load_external_indicators(conn, key)
                    self.assertEqual((replay["status"], replay["inserted"]), ("REPLAYED", 0))

                fresh = dict(original, revision_number=3)
                invalid = [
                    ([fresh, dict(original, observation_value=500)], "conflicts"),
                    ([fresh, dict(current, unit_code="PERCENT")], "mismatched unit"),
                    ([fresh, dict(current, unit_code="")], "REC-001"),
                    ([fresh, dict(fresh, observation_value=500)], "REC-001"),
                ]
                for revision, (rows, error) in enumerate(invalid, 4):
                    key = snapshot(macro, rows, revision=revision)
                    with self.assertRaisesRegex(ExternalIndicatorLoadError, error):
                        load_external_indicators(conn, key)
                    self.assertIsNone(conn.execute(
                        "SELECT 1 FROM audit.external_indicator_fact_load WHERE snapshot_id=%s", (key,)
                    ).fetchone())
                self.assertEqual(conn.execute("""
                    SELECT count(*) FROM audit.quarantine_record
                    WHERE snapshot_id=%s AND 'REF-009'=ANY(failed_rule_codes)
                """, (key,)).fetchone(), (2,))
                self.assertEqual(conn.execute(query, (source,)).fetchall(), published)

    def test_publish_replay_version_as_of_overlap_and_rollback(self):
        with psycopg.connect(os.environ["BANKING_TEST_DSN"], autocommit=True) as conn:
            verify_test_connection(conn, test_cluster_id(ROOT))
            migrate(conn, ROOT / "sql/migrations")
            with tempfile.TemporaryDirectory() as tmp, conn.transaction(force_rollback=True):
                path = Path(tmp) / "indicators.yml"
                query = "SELECT * FROM dw.dim_indicator ORDER BY indicator_key"
                audit = "SELECT * FROM audit.indicator_dimension_load ORDER BY catalogue_hash"

                def publish(*definitions):
                    path.write_text(yaml.safe_dump({"indicators": list(definitions)}), encoding="utf-8")
                    result = load_indicators(conn, path)
                    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
                    conn.execute("SET CONSTRAINTS ALL DEFERRED")
                    return result

                initial = synthetic_definition()
                first = publish(initial)
                self.assertEqual((first["status"], first["inserted"], first["closed"]), ("LOADED", 1, 0))
                old_key = conn.execute(
                    "SELECT indicator_key FROM dw.dim_indicator WHERE indicator_code=%s",
                    (initial["indicator_code"],),
                ).fetchone()[0]
                revised = synthetic_definition(effective_from="2026-04-01", frequency_code="QUARTERLY")
                second = publish(revised)
                self.assertEqual((second["inserted"], second["closed"]), (1, 1))
                versions = conn.execute("""
                    SELECT indicator_key, effective_from, effective_to, is_current, load_batch_id, last_batch_id
                    FROM dw.dim_indicator WHERE indicator_code=%s ORDER BY effective_from
                """, (initial["indicator_code"],)).fetchall()
                self.assertEqual(versions[0], (old_key, date(2026, 1, 1), date(2026, 4, 1), False,
                                                first["catalogue_hash"], second["catalogue_hash"]))
                self.assertEqual(versions[1][1:], (date(2026, 4, 1), date.max, True,
                                                  second["catalogue_hash"], second["catalogue_hash"]))
                for day, expected in [(date(2026, 3, 31), "MONTHLY"), (date(2026, 4, 1), "QUARTERLY")]:
                    self.assertEqual(conn.execute("""
                        SELECT frequency_code FROM dw.dim_indicator
                        WHERE indicator_code=%s AND effective_from <= %s AND %s < effective_to
                    """, (initial["indicator_code"], day, day)).fetchall(), [(expected,)])
                before = conn.execute(query).fetchall()
                unchanged = publish({**revised, "effective_from": "2026-05-01"})
                self.assertEqual((unchanged["inserted"], unchanged["closed"]), (0, 0))
                self.assertEqual(conn.execute(query).fetchall(), before)
                before, audit_before = conn.execute(query).fetchall(), conn.execute(audit).fetchall()
                for definition in (initial, revised):
                    replay = publish(definition)
                    self.assertEqual((replay["status"], replay["matched"], replay["inserted"], replay["closed"]),
                                     ("REPLAYED", 1, 0, 0))
                with self.assertRaises(IndicatorCatalogueError):
                    publish(synthetic_definition(indicator_code="SYNTHETIC_TEST:OTHER"),
                            synthetic_definition(effective_from="2026-04-01", unit_code="RATIO"))
                self.assertEqual(conn.execute(query).fetchall(), before)
                self.assertEqual(conn.execute(audit).fetchall(), audit_before)
                with self.assertRaises(psycopg.errors.ExclusionViolation), conn.transaction():
                    conn.execute("UPDATE dw.dim_indicator SET effective_to='2026-04-02' WHERE indicator_key=%s",
                                 (old_key,))
