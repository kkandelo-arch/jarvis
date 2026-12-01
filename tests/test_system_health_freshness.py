import unittest
from datetime import date

from system_health import evaluate_market_freshness, parse_market_date


class MarketDataFreshnessTests(unittest.TestCase):
    def test_compact_krx_date_is_parsed(self):
        self.assertEqual(parse_market_date("20261201"), date(2026, 12, 1))

    def test_iso_date_is_parsed(self):
        self.assertEqual(parse_market_date("2026-12-01T00:00:00Z"), date(2026, 12, 1))

    def test_latest_completed_market_date_is_normal(self):
        self.assertEqual(evaluate_market_freshness("20261201", date(2026, 12, 1)), "정상")

    def test_old_market_date_is_stale_even_if_file_was_just_written(self):
        self.assertEqual(evaluate_market_freshness("2026-11-30", date(2026, 12, 1)), "오래됨")

    def test_missing_market_date_is_not_assumed_fresh(self):
        self.assertEqual(evaluate_market_freshness(None, date(2026, 12, 1)), "확인불가(시장 기준일 없음)")


if __name__ == "__main__":
    unittest.main()
