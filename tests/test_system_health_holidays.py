import unittest
from datetime import date, datetime
from unittest import mock

import system_health as sh


class TestSystemHealthHolidays(unittest.TestCase):
    def setUp(self):
        sh.CALENDAR_FALLBACK = False

    def test_christmas_is_not_assumed_to_be_a_session(self):
        now = datetime(2026, 12, 25, 12, 0, tzinfo=sh.KST)
        sessions = [date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]
        self.assertEqual(sh.expected_trading_day_for(now, sessions), date(2026, 12, 23))

    def test_weekday_fallback_skips_christmas(self):
        now = datetime(2026, 12, 28, 12, 0, tzinfo=sh.KST)
        with mock.patch.object(sh.stock, "get_previous_business_days", side_effect=RuntimeError("mock-fail")):
            self.assertEqual(sh.get_latest_trading_day(now=now), date(2026, 12, 24))
        self.assertTrue(sh.CALENDAR_FALLBACK)

    def test_previous_session_fallback_skips_weekends_and_holidays(self):
        with mock.patch.object(sh.stock, "get_previous_business_days", side_effect=RuntimeError("mock-fail")):
            self.assertEqual(sh.get_previous_trading_day(date(2026, 12, 28)), date(2026, 12, 24))
            self.assertEqual(sh.get_previous_trading_day(date(2027, 1, 4)), date(2026, 12, 30))
        self.assertTrue(sh.CALENDAR_FALLBACK)

    def test_krx_calendar_success_keeps_krx_source(self):
        now = datetime(2026, 12, 16, 12, 0, tzinfo=sh.KST)
        days = [date(2026, 12, 14), date(2026, 12, 15)]
        with mock.patch.object(sh.stock, "get_previous_business_days", return_value=days):
            self.assertEqual(sh.get_latest_trading_day(now=now), date(2026, 12, 15))
        self.assertFalse(sh.CALENDAR_FALLBACK)


if __name__ == "__main__":
    unittest.main()
