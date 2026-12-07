import calendar
import os
import unittest
from datetime import date, timedelta
from pathlib import Path

import psycopg

from banking_dw.config import test_cluster_id, verify_test_connection
from banking_dw.migrations import migrate


ROOT = Path(__file__).resolve().parents[1]
ENABLED = os.environ.get("BANKING_ALLOW_DB_TESTS") == "1" and bool(os.environ.get("BANKING_TEST_DSN"))


@unittest.skipUnless(ENABLED, "Dedicated PostgreSQL integration test opt-in is not configured")
class DateDimensionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = psycopg.connect(os.environ["BANKING_TEST_DSN"], autocommit=True)
        cls.addClassCleanup(cls.conn.close)
        verify_test_connection(cls.conn, test_cluster_id(ROOT))
        migrate(cls.conn, ROOT / "sql/migrations")

    def test_every_day_has_the_expected_key_labels_and_periods(self):
        rows = self.conn.execute("""
            SELECT full_date, date_key, day_of_month, day_of_week, iso_week_year, week_of_year,
                   month_number, quarter_number, calendar_year, is_weekend, is_month_end,
                   day_name_tr, month_name_tr, day_name_en, month_name_en
            FROM dw.dim_date WHERE full_date BETWEEN '2024-12-31' AND '2025-12-31' ORDER BY full_date
        """).fetchall()
        self.assertEqual(len(rows), 366)
        weekdays = "Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar".split()
        months = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
        english_days = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
        english_months = "January February March April May June July August September October November December".split()
        for offset, row in enumerate(rows):
            d = date(2024, 12, 31) + timedelta(days=offset)
            iso = d.isocalendar()
            with self.subTest(day=d):
                self.assertEqual(row, (d, int(d.strftime("%Y%m%d")), d.day, d.isoweekday(), iso.year, iso.week,
                                       d.month, (d.month-1)//3 + 1, d.year, d.weekday() >= 5,
                                       d.day == calendar.monthrange(d.year, d.month)[1], weekdays[d.weekday()],
                                       months[d.month-1], english_days[d.weekday()], english_months[d.month-1]))

    def test_previous_session_is_strict_across_closures_and_half_days(self):
        rows = self.conn.execute("""
            SELECT date_key, session_type, is_business_day, previous_business_date_key, source_system
            FROM dw.dim_date WHERE date_key BETWEEN 20241231 AND 20251231 ORDER BY date_key
        """).fetchall()
        previous = None
        for key, session, is_open, actual, source in rows:
            day = date(key//10000, key//100 % 100, key % 100)
            month = [d for d in calendar.Calendar().itermonthdates(day.year, day.month) if d.month == day.month]
            training_closure = [d for d in month if d.weekday() == calendar.WEDNESDAY][1]
            training_half_day = [d for d in month if d.weekday() == calendar.FRIDAY][3]
            expected = "FULL"
            if day.weekday() >= calendar.SATURDAY or day == training_closure:
                expected = "CLOSED"
            elif day == training_half_day:
                expected = "HALF"
            with self.subTest(key=key):
                self.assertEqual(source, "SYNTHETIC_CALENDAR_V1")
                self.assertEqual((session, is_open, actual), (expected, expected != "CLOSED", previous))
            if expected != "CLOSED":
                previous = key

    def test_special_members_immutability_and_replay(self):
        members = self.conn.execute("SELECT date_key, member_code, full_date, is_business_day FROM dw.dim_date "
                                    "WHERE date_key <= 0 ORDER BY date_key").fetchall()
        self.assertEqual(members, [(-1, "NOT_APPLICABLE", None, None), (0, "UNKNOWN", None, None)])
        with self.assertRaisesRegex(psycopg.Error, "immutable"):
            self.conn.execute("UPDATE dw.dim_date SET session_type='CLOSED' WHERE date_key=20250228")
        query = "SELECT * FROM dw.dim_date ORDER BY date_key"
        before = self.conn.execute(query).fetchall()
        self.assertEqual(migrate(self.conn, ROOT / "sql/migrations"), [])
        self.assertEqual(self.conn.execute(query).fetchall(), before)
