import datetime as dt
import unittest

from system_health import expected_trading_day_for

KST = dt.timezone(dt.timedelta(hours=9))
D = dt.date
SESSIONS = [D(2026, 12, d) for d in (1, 2, 3, 4, 7, 8, 9, 10, 11)]


def at(day, hour, minute=0):
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=KST)


def until(day):
    return [d for d in SESSIONS if d.day <= day]


class ExpectedTradingDayTest(unittest.TestCase):
    def test_after_midnight_on_weekday_expects_two_sessions_back(self):
        self.assertEqual(expected_trading_day_for(at(11, 1, 37), until(10)), D(2026, 12, 9))

    def test_saturday_early_morning_expects_thursday(self):
        self.assertEqual(expected_trading_day_for(at(12, 2, 52), until(11)), D(2026, 12, 10))

    def test_weekday_after_publish_hour_with_or_without_today_in_calendar(self):
        self.assertEqual(expected_trading_day_for(at(9, 11, 28), until(8)), D(2026, 12, 8))
        self.assertEqual(expected_trading_day_for(at(9, 11, 28), until(9)), D(2026, 12, 8))

    def test_monday_switches_to_friday_at_publish_hour(self):
        self.assertEqual(expected_trading_day_for(at(14, 10, 59), until(11)), D(2026, 12, 10))
        self.assertEqual(expected_trading_day_for(at(14, 11, 0), until(11)), D(2026, 12, 11))

    def test_sunday_expects_thursday(self):
        self.assertEqual(expected_trading_day_for(at(13, 15), until(11)), D(2026, 12, 10))

    def test_publish_hour_is_configurable(self):
        self.assertEqual(expected_trading_day_for(at(9, 13), until(8), publish_hour=14), D(2026, 12, 7))
        self.assertEqual(expected_trading_day_for(at(9, 14), until(8), publish_hour=14), D(2026, 12, 8))

    def test_utc_input_is_converted_to_kst(self):
        utc = dt.datetime(2026, 12, 11, 2, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(expected_trading_day_for(utc, until(10)), D(2026, 12, 10))


if __name__ == "__main__":
    unittest.main()