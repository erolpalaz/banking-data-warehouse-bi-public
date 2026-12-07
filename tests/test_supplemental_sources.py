import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import yaml
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from banking_dw.account import load_account
from banking_dw.account_balance import AccountBalanceLoadError, load_account_balances
from banking_dw.catalogue import load_catalogue
from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.currency import load_currency
from banking_dw.customer import load_customer
from banking_dw.external_indicator import ExternalIndicatorLoadError, load_external_indicators
from banking_dw.fx_rate import FxRateLoadError, load_fx_rates
from banking_dw.indicator import load_indicators
from banking_dw.ingestion import ingest_snapshot
from banking_dw.migrations import migrate
from banking_dw.staging import stage_with_contracts, staging_contracts
from banking_dw.synthetic import write_snapshot
from banking_dw.synthetic_lending import encode_record


ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata"
FX = "src_fx_rate"
BALANCE = "src_daily_account_balance"
MACRO = "src_macro_indicator"
SECTOR = "src_sector_benchmark"
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


def observations(code, unit, day, published, first, revised):
    row = dict(indicator_code=code, observation_date=day, unit_code=unit,
               published_at=published, source_label="Synthetic fixture")
    return [dict(row, revision_number=number, observation_value=Decimal(value))
            for number, value in enumerate((first, revised), 1)]


def write_fixture(folder, datasets):
    folder.mkdir()
    files = {f"{dataset}.jsonl": write_snapshot(folder, dataset, rows, encode=encode_record)
             for dataset, rows in datasets.items()}
    pending = folder / "manifest.pending"
    pending.write_text(json.dumps(dict(synthetic=True, files=files), sort_keys=True), encoding="utf-8")
    pending.rename(folder / "manifest.json")


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class SupplementalSourceIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ["BANKING_TEST_DSN"]
        if conninfo_to_dict(cls.dsn).get("port") != "55432":
            raise ValueError("Supplemental source tests require postgres-test on port 55432")
        cls.cluster = test_cluster_id(ROOT)
        with psycopg.connect(cls.dsn, autocommit=True) as conn:
            verify_test_connection(conn, cls.cluster)
            migrate(conn, ROOT / "sql/migrations")

    def setUp(self):
        self.conn = self.enterContext(psycopg.connect(self.dsn, autocommit=True))
        verify_test_connection(self.conn, self.cluster)
        self.enterContext(self.conn.transaction(force_rollback=True))
        # FX has a warehouse-wide grain. Keep preexisting test-probe observations intact.
        date_row = self.conn.execute("""
            SELECT full_date, date_key FROM dw.dim_date d
            WHERE is_business_day AND full_date >= DATE '2025-08-15'
              AND NOT EXISTS (SELECT 1 FROM dw.fact_fx_rate_daily f WHERE f.rate_date_key=d.date_key)
            ORDER BY date_key LIMIT 1
        """).fetchone()
        self.assertIsNotNone(date_row, "No unused synthetic business date for the FX fixture")
        self.day, self.date_key = date_row
        self.day_text = self.day.isoformat()
        self.published = f"{self.day}T10:00:00+03:00"
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = "SYN-SUPPLEMENTAL-" + uuid4().hex
        self.schemas, self.severity = staging_contracts(META)

    def ingest(self, dataset, content, revision):
        return ingest_snapshot(self.conn, source=self.source, dataset=dataset, extract_date=self.day,
                               revision=revision, content=content, allowed_datasets=set(self.schemas))

    def stage(self, snapshot):
        return stage_with_contracts(self.conn, snapshot, self.schemas, self.severity)

    def load_dependencies(self, codes):
        def staged(dataset, *rows):
            content = b"".join(json.dumps(row).encode("utf-8") + b"\n" for row in rows)
            key = self.ingest(dataset, content, 1)["snapshot_id"]
            self.assertEqual(self.stage(key)["accepted"], len(rows))
            return key

        load_currency(self.conn, staged("src_currency", dict(currency_code="TRY", iso_numeric_code="949"),
                                        dict(currency_code="USD", iso_numeric_code="840")), META)
        period = dict(valid_from=self.day_text, valid_to=None)
        product = staged("src_product", dict(period, product_code="SYN-DEMAND", product_family="DEPOSIT"))
        branch = staged("src_branch", dict(period, branch_code="SYN-B01", region_code="SYN-R1"))
        load_catalogue(self.conn, product, META, "product")
        load_catalogue(self.conn, branch, META, "branch")
        customer = staged("src_customer", dict(customer_id="SYN-C1", acquisition_date=self.day_text,
                                               customer_type="INDIVIDUAL", city_code="34", customer_status="ACTIVE"))
        segment = staged("src_customer_segment_history", dict(period, customer_id="SYN-C1", segment_code="MASS"))
        load_customer(self.conn, customer, segment)
        accounts = staged("src_account", *(dict(account_id=f"SYN-{code}", customer_id="SYN-C1", currency_code=code,
                                                product_code="SYN-DEMAND", opened_at=self.day_text, closed_at=None,
                                                account_status="ACTIVE", is_technical=False)
                                           for code in ("TRY", "USD")))
        assignments = staged("src_account_branch_history", *(dict(period, account_id=f"SYN-{code}", branch_code="SYN-B01")
                                                             for code in ("TRY", "USD")))
        load_account(self.conn, accounts, assignments)
        catalogue = self.folder / "indicators.yml"
        definitions = [dict(indicator_code=code, source_series_code=code, effective_from=self.day_text, unit_code=unit,
                            source_organization="Synthetic fixture", indicator_name_tr="Sentetik gösterge",
                            indicator_name_en="Synthetic indicator", frequency_code="MONTHLY",
                            aggregation_semantics="AVERAGE") for code, unit in codes]
        catalogue.write_text(yaml.safe_dump({"indicators": definitions}), encoding="utf-8")
        load_indicators(self.conn, catalogue)

    def raw_evidence(self, snapshot):
        inventory = self.conn.execute("""
            SELECT pipeline_run_id, source_sha256, source_bytes, row_count
            FROM raw.snapshot WHERE snapshot_id=%s
        """, (snapshot,)).fetchone()
        records = self.conn.execute("""
            SELECT record_no, payload_text, source_record_hash FROM raw.source_record
            WHERE snapshot_id=%s ORDER BY record_no
        """, (snapshot,)).fetchall()
        return inventory, records

    def snapshot_inventory(self, dataset):
        return self.conn.execute("""
            SELECT source_extract_date, revision, snapshot_id FROM raw.snapshot
            WHERE source_system=%s AND dataset_code=%s ORDER BY source_extract_date, revision
        """, (self.source, dataset)).fetchall()

    def assert_fixture(self, folder):
        manifest = json.loads((folder / "manifest.json").read_bytes())
        self.assertIs(manifest["synthetic"], True)
        expected = {f"{dataset}.jsonl" for dataset in (FX, BALANCE, MACRO, SECTOR)}
        self.assertEqual(set(manifest["files"]), expected)
        self.assertEqual({path.relative_to(folder).as_posix() for path in folder.rglob("*.jsonl") if path.is_file()},
                         expected)
        return manifest["files"]

    def staging_evidence(self, dataset, snapshot):
        table = sql.Identifier("stg", dataset.removeprefix("src_"))
        with self.conn.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(sql.SQL("""
                SELECT * FROM {} WHERE snapshot_id=%s ORDER BY record_no
            """).format(table), (snapshot,)).fetchall()
            quarantine = cursor.execute("""
                SELECT * FROM audit.quarantine_record WHERE snapshot_id=%s ORDER BY record_no
            """, (snapshot,)).fetchall()
        return rows, quarantine

    def assert_extract(self, folder, entries, dataset, revision, accepted, rejected):
        name = f"{dataset}.jsonl"
        content = (folder / name).read_bytes()
        self.assertTrue(content.endswith(b"\n"), f"{name} is missing its final LF")
        lines = content[:-1].decode("utf-8").split("\n")
        row_count = len(lines)
        digest = hashlib.sha256(content).hexdigest()
        self.assertEqual(entries[name], dict(rows=row_count, bytes=len(content), sha256=digest))
        loaded = self.ingest(dataset, content, revision)
        snapshot = UUID(loaded["snapshot_id"])
        self.assertEqual((loaded["status"], loaded["rows_loaded"]), ("SUCCEEDED", row_count))
        raw = self.raw_evidence(snapshot)
        self.assertEqual(raw[0], (UUID(loaded["pipeline_run_id"]), digest, content, row_count))
        self.assertEqual(raw[1], [(n, line, hashlib.sha256(line.encode("utf-8")).hexdigest())
                                  for n, line in enumerate(lines, 1)])
        staged = self.stage(snapshot)
        self.assertEqual(staged, dict(snapshot_id=str(snapshot), dataset=dataset, status="STAGED",
                                      raw=row_count, accepted=len(accepted), quarantined=len(rejected)))
        evidence = self.staging_evidence(dataset, snapshot)
        self.assertEqual([row["record_no"] for row in evidence[0]], accepted)
        self.assertEqual([(row["record_no"], row["failed_rule_codes"]) for row in evidence[1]], rejected)
        return snapshot, content, raw, staged, evidence

    def assert_extract_replay(self, dataset, revision, evidence):
        snapshot, content, raw, staged, persisted = evidence
        replay = self.ingest(dataset, content, revision)
        self.assertEqual((replay["snapshot_id"], replay["status"], replay["rows_loaded"], replay["snapshot_rows"]),
                         (str(snapshot), "REPLAYED", 0, staged["raw"]))
        self.assertNotEqual(UUID(replay["pipeline_run_id"]), raw[0][0])
        self.assertEqual(self.stage(snapshot), dict(staged, status="REPLAYED"))
        self.assertEqual(self.raw_evidence(snapshot), raw)
        self.assertEqual(self.staging_evidence(dataset, snapshot), persisted)

    def fact_count(self, table):
        return self.conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("dw", table))).fetchone()[0]

    def fact_evidence(self, table, audit, snapshot):
        fact_rows = self.conn.execute(sql.SQL("""
            SELECT * FROM {} WHERE load_batch_id=%s ORDER BY source_record_no
        """).format(sql.Identifier("dw", table)), (snapshot,)).fetchall()
        audit_row = self.conn.execute(sql.SQL("""
            SELECT * FROM {} WHERE snapshot_id=%s
        """).format(sql.Identifier("audit", audit)), (snapshot,)).fetchone()
        return fact_rows, audit_row

    def test_synthetic_manifest_staging_fact_and_replay_for_four_sources(self):
        macro_code, sector_code = self.source + ":MACRO", self.source + ":SECTOR"
        self.load_dependencies(((macro_code, "PERCENT"), (sector_code, "INDEX")))
        currency_amounts = (("TRY", "1", "100.05", "91.05"), ("USD", "31.125", "3.46", "-1.01"))
        fx = [dict(rate_date=self.day_text, currency_code=code, rate_type_code="MID",
                   rate_to_try=Decimal(rate), source_published_at=self.published) for code, rate, _, _ in currency_amounts]
        balances = [dict(account_id=f"SYN-{code}", balance_date=self.day_text, currency_code=code,
                         ledger_balance=Decimal(ledger), available_balance=Decimal(available))
                    for code, _, ledger, available in currency_amounts]
        macro = observations(macro_code, "PERCENT", self.day_text, self.published, "-2.2500000001", "-1.2500000001")
        sector = observations(sector_code, "INDEX", self.day_text, self.published, "201.0000000001", "202.0000000001")
        healthy = {FX: fx, BALANCE: balances, MACRO: macro, SECTOR: sector}
        faults = {FX: dict(fx[1], rate_to_try=0), BALANCE: balances[0],
                  MACRO: dict(macro[1], unit_code=""), SECTOR: dict(sector[1], unit_code="")}
        first, rejected = self.folder / "r1", self.folder / "r2"
        write_fixture(first, healthy)
        write_fixture(rejected, {name: [rows[0], faults[name]] for name, rows in healthy.items()})
        first_entries = self.assert_fixture(first)
        rejected_entries = self.assert_fixture(rejected)
        cases = (
            (FX, load_fx_rates, FxRateLoadError, "fact_fx_rate_daily", "fx_rate_fact_load", [1], [(2, ["REF-006"])]),
            (BALANCE, load_account_balances, AccountBalanceLoadError, "fact_account_balance_daily",
             "account_balance_fact_load", [], [(1, ["ACC-004"]), (2, ["ACC-004"])]),
            (MACRO, load_external_indicators, ExternalIndicatorLoadError, "fact_external_indicator_observation",
             "external_indicator_fact_load", [1], [(2, ["CON-001", "REF-009"])]),
            (SECTOR, load_external_indicators, ExternalIndicatorLoadError, "fact_external_indicator_observation",
             "external_indicator_fact_load", [1], [(2, ["CON-001", "REF-009"])]),
        )
        for dataset, loader, error, fact, audit, accepted, quarantine in cases:
            with self.subTest(dataset=dataset), self.conn.transaction():
                self.assertEqual(self.snapshot_inventory(dataset), [])
                fact_count = self.fact_count(fact)
                initial = self.assert_extract(first, first_entries, dataset, 1, [1, 2], [])
                snapshot = initial[0]
                self.assertEqual(self.snapshot_inventory(dataset), [(self.day, 1, snapshot)])
                for statement in ("UPDATE raw.snapshot SET row_count=row_count WHERE snapshot_id=%s",
                                  "DELETE FROM raw.source_record WHERE snapshot_id=%s"):
                    with self.assertRaisesRegex(psycopg.errors.RaiseException, "append-only"), self.conn.transaction():
                        self.conn.execute(statement, (snapshot,))
                self.assertEqual(loader(self.conn, snapshot), dict(snapshot_id=str(snapshot), status="LOADED",
                                                                   matched=2, inserted=2))
                self.conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
                self.assertEqual(self.fact_count(fact), fact_count + 2)
                before = self.fact_evidence(fact, audit, snapshot)
                self.assertEqual(len(before[0]), 2)
                self.assertIsNotNone(before[1])
                self.assert_fact_values(dataset, snapshot, healthy[dataset])

                invalid = self.assert_extract(rejected, rejected_entries, dataset, 2, accepted, quarantine)
                snapshot_inventory = [(self.day, 1, snapshot), (self.day, 2, invalid[0])]
                self.assertEqual(self.snapshot_inventory(dataset), snapshot_inventory)
                with self.assertRaisesRegex(error, "REC-001"):
                    loader(self.conn, invalid[0])
                self.assertEqual(self.fact_count(fact), fact_count + 2)
                self.assert_extract_replay(dataset, 2, invalid)
                with self.assertRaisesRegex(error, "REC-001"):
                    loader(self.conn, invalid[0])
                self.assertEqual(self.fact_evidence(fact, audit, invalid[0]), ([], None))
                self.assertEqual(self.fact_count(fact), fact_count + 2)
                self.assertEqual(self.snapshot_inventory(dataset), snapshot_inventory)
                self.assert_extract_replay(dataset, 1, initial)
                self.assertEqual(loader(self.conn, snapshot), dict(snapshot_id=str(snapshot), status="REPLAYED",
                                                                   matched=2, inserted=0))
                self.assertEqual(self.fact_evidence(fact, audit, snapshot), before)
                self.assertEqual(self.fact_count(fact), fact_count + 2)
                self.assertEqual(self.snapshot_inventory(dataset), snapshot_inventory)
                self.assertEqual(self.raw_evidence(snapshot), initial[2])

    def assert_fact_values(self, dataset, snapshot, source_rows):
        if dataset == FX:
            statement = """
                SELECT source_record_no, rate_date_key, currency_code, rate_type_code, rate_to_try,
                       publication_timestamp, is_fallback_eligible
                FROM dw.fact_fx_rate_daily f JOIN dw.dim_currency USING (currency_key)
                WHERE f.load_batch_id=%s ORDER BY source_record_no
            """
            expected = [(n, self.date_key, row["currency_code"], row["rate_type_code"], row["rate_to_try"],
                         datetime.fromisoformat(row["source_published_at"]), True)
                        for n, row in enumerate(source_rows, 1)]
        elif dataset == BALANCE:
            statement = """
                SELECT f.source_record_no, f.balance_date_key, a.account_id, c.currency_code,
                       f.ledger_balance_original, f.available_balance_original,
                       f.ledger_balance_try, f.available_balance_try, f.fx_rate_date_key, f.fx_rate_type_code
                FROM dw.fact_account_balance_daily f JOIN dw.dim_account a USING (account_key)
                JOIN dw.dim_currency c ON c.currency_key=f.currency_key
                WHERE f.load_batch_id=%s ORDER BY f.source_record_no
            """
            # The USD values round to TRY 107.69 and -31.44 at the synthetic rate 31.125.
            converted = [(Decimal("100.05"), Decimal("91.05"), None), (Decimal("107.69"), Decimal("-31.44"), "MID")]
            expected = [(n, self.date_key, row["account_id"], row["currency_code"], row["ledger_balance"],
                         row["available_balance"], ledger, available, self.date_key, kind)
                        for n, (row, (ledger, available, kind)) in enumerate(zip(source_rows, converted, strict=True), 1)]
        else:
            statement = """
                SELECT source_record_no, dataset_code, indicator_code, observation_date_key, revision_number,
                       observation_value, unit_code, publication_date_key, published_at, source_label
                FROM dw.fact_external_indicator_observation WHERE load_batch_id=%s ORDER BY source_record_no
            """
            expected = [(n, dataset, row["indicator_code"], self.date_key, row["revision_number"],
                         row["observation_value"], row["unit_code"], self.date_key,
                         datetime.fromisoformat(row["published_at"]), row["source_label"])
                        for n, row in enumerate(source_rows, 1)]
        self.assertEqual(self.conn.execute(statement, (snapshot,)).fetchall(), expected)
