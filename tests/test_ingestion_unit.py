import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from banking_dw.config import connection_info
from banking_dw.ingestion import MAX_BYTES, parse_extract
from psycopg.conninfo import conninfo_to_dict
from pglast import parse_sql


class ExtractTest(unittest.TestCase):
    def test_hash_is_over_exact_file_bytes(self):
        data = b'{"id":"A"}\n'
        self.assertEqual(parse_extract(data).digest, hashlib.sha256(data).hexdigest())

    def test_money_text_is_not_rounded_through_float(self):
        line = '{"amount":9999999999999999.99}'
        self.assertEqual(parse_extract(line.encode()).lines, (line,))

    def test_business_duplicate_rows_survive_raw(self):
        self.assertEqual(len(parse_extract(b'{"id":1}\n{"id":1}\n').lines), 2)

    def test_json_property_duplicates_rejected(self):
        with self.assertRaises(ValueError):
            parse_extract(b'{"id":1,"id":2}')

    def test_non_object_rejected(self):
        with self.assertRaises(ValueError):
            parse_extract(b'[]')

    def test_non_finite_rejected(self):
        for value in (b'NaN', b'Infinity', b'-Infinity'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_extract(b'{"amount":' + value + b'}')

    def test_blank_record_rejected(self):
        with self.assertRaises(ValueError):
            parse_extract(b'{"id":1}\n\n')

    def test_empty_extract_is_preserved(self):
        self.assertEqual(parse_extract(b'').lines, ())

    def test_malformed_json_rejected(self):
        with self.assertRaises(ValueError):
            parse_extract(b'{"id":')

    def test_oversize_rejected(self):
        with self.assertRaises(ValueError):
            parse_extract(b" " * (MAX_BYTES + 1))

    def test_invalid_utf8_rejected(self):
        with self.assertRaises(UnicodeDecodeError):
            parse_extract(b"\xff")


class ConfigurationTest(unittest.TestCase):
    def test_password_required(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(os.environ, {"POSTGRES_PASSWORD": ""}, clear=True):
                with self.assertRaises(ValueError):
                    connection_info(Path(folder))

    def test_special_characters_in_password_are_escaped(self):
        password = "test-only a'b\\c"
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(os.environ, {"POSTGRES_PASSWORD": password}, clear=True):
                params = conninfo_to_dict(connection_info(Path(folder)))
                self.assertEqual(params["password"], password)


class SqlSyntaxTest(unittest.TestCase):
    def test_postgresql_outer_ddl_parses(self):
        root = Path(__file__).resolve().parents[1]
        for path in sorted((root / "sql/migrations").glob("*.sql")):
            with self.subTest(file=path.name):
                self.assertTrue(parse_sql(path.read_text(encoding="utf-8")))
        # This is syntax parsing, NOT execution of PL/pgSQL bodies or triggers.
