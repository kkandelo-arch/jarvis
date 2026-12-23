from pathlib import Path
import unittest
from datetime import date, datetime

import system_health as sh


class TestSystemHealthHolidays(unittest.TestCase):
    def setUp(self):
        sh.CALENDAR_FALLBACK = False

    def test_no_pykrx_import_in_system_health(self):
        src = (Path(__file__).resolve().parent.parent / "system_health.py").read_text(encoding="utf-8")
        self.assertNotIn("pykrx", src.lower())

    def test_christmas_is_not_assumed_to_be_a_session(self):
        now = datetime(2026, 12, 25, 12, 0, tzinfo=sh.KST)
        sessions = [date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]
        self.assertEqual(sh.expected_trading_day_for(now, sessions), date(2026, 12, 23))

    def test_latest_trading_day_skips_christmas_with_official_schedule(self):
        now = datetime(2026, 12, 28, 12, 0, tzinfo=sh.KST)
        self.assertEqual(sh.get_latest_trading_day(now=now), date(2026, 12, 24))
        self.assertFalse(sh.CALENDAR_FALLBACK)

    def test_previous_trading_day_skips_weekends_and_official_holidays(self):
        self.assertEqual(sh.get_previous_trading_day(date(2026, 12, 28)), date(2026, 12, 24))
        self.assertEqual(sh.get_previous_trading_day(date(2027, 1, 4)), date(2026, 12, 30))
        self.assertFalse(sh.CALENDAR_FALLBACK)

    def test_regular_weekday_keeps_official_schedule(self):
        now = datetime(2026, 12, 16, 12, 0, tzinfo=sh.KST)
        self.assertEqual(sh.get_latest_trading_day(now=now), date(2026, 12, 15))
        self.assertFalse(sh.CALENDAR_FALLBACK)


if __name__ == "__main__":
    unittest.main()
