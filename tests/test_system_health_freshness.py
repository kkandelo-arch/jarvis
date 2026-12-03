"""Regression tests for market-date and explicit fetch-time freshness."""
import unittest
from datetime import date, datetime, timezone

from system_health import evaluate_market_freshness, parse_market_date
from data_freshness import build_freshness_metadata


class MarketDataFreshnessTests(unittest.TestCase):
    def test_health_freshness_metadata_exposes_fetch_age(self):
        result = build_freshness_metadata({
            "market_data_as_of": "2026-12-02",
            "fetched_at": "2026-12-03T00:00:00Z",
        }, now=datetime(2026, 12, 3, 1, 0, tzinfo=timezone.utc), max_age_hours=24)
        self.assertEqual(result["source_as_of"], "2026-12-02")
        self.assertEqual(result["data_age_hours"], 1.0)
        self.assertEqual(result["freshness_status"], "정상")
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

    def test_unready_discovery_universe_is_informational_not_stale(self):
        from system_health import evaluate_discovery_freshness
        self.assertEqual(
            evaluate_discovery_freshness({"universe_status": "unconfirmed"}, date(2026, 12, 1)),
            "분석 유니버스 확인 필요",
        )

    def test_simplified_screen_ready_discovery_requires_market_data_date(self):
        from system_health import evaluate_discovery_freshness
        self.assertEqual(
            evaluate_discovery_freshness({"universe_status": "simplified_screen_ready"}, date(2026, 12, 1)),
            "확인불가(시장 기준일 없음)",
        )


if __name__ == "__main__":
    unittest.main()
