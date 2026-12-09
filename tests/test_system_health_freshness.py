"""Regression tests for market-date and explicit fetch-time freshness."""
import unittest
from datetime import date, datetime, timezone

from system_health import build_krx_market_checks, evaluate_market_freshness, parse_market_date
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

    def test_krx_close_and_nav_keep_separate_quality_statuses(self):
        discovery = {
            "source_as_of": "2026-12-02",
            "fetched_at": "2026-12-03T00:00:00Z",
            "market_data_total_ticker_count": 3,
            "market_data_valid_close_ticker_count": 3,
            "market_data_valid_nav_ticker_count": 2,
            "market_data_source_date_status": "normal",
            "market_data_close_status": "normal",
            "market_data_nav_status": "partial",
        }
        checks = build_krx_market_checks(
            discovery, {}, {}, date(2026, 12, 2), date(2026, 12, 1),
            now=datetime(2026, 12, 3, tzinfo=timezone.utc),
        )
        price, nav = checks
        self.assertEqual(price["data_type"], "KRX 가격(종가)")
        self.assertEqual(price["valid_ticker_count"], 3)
        self.assertEqual(price["total_ticker_count"], 3)
        self.assertEqual(price["quality_status"], "normal")
        self.assertEqual(price["status"], "정상")
        self.assertEqual(nav["valid_ticker_count"], 2)
        self.assertEqual(nav["total_ticker_count"], 3)
        self.assertEqual(nav["quality_status"], "partial")
        self.assertEqual(nav["status"], "partial")
        self.assertEqual(price["source_as_of"], nav["source_as_of"])
        self.assertEqual(price["fetched_at"], nav["fetched_at"])

    def test_legacy_discovery_uses_date_only_and_leaves_new_fields_unknown(self):
        discovery = {"timestamp": "2026-12-03T00:00:00Z"}
        master = {"date_used": "20261202", "timestamp": "2026-12-03T00:00:00Z"}
        checks = build_krx_market_checks(
            discovery, master, {}, date(2026, 12, 2), date(2026, 12, 1),
            now=datetime(2026, 12, 3, tzinfo=timezone.utc),
        )
        for check in checks:
            self.assertEqual(check["source_as_of"], "2026-12-02")
            self.assertIsNone(check["fetched_at"])
            self.assertIsNone(check["last_updated_utc"])
            self.assertIsNone(check["valid_ticker_count"])
            self.assertIsNone(check["total_ticker_count"])
            self.assertEqual(check["quality_status"], "확인 불가")
            self.assertEqual(check["status"], "확인 불가")

    def test_failed_latest_krx_refresh_does_not_replace_saved_success(self):
        discovery = {
            "source_as_of": "2026-12-01",
            "fetched_at": "2026-12-02T00:00:00Z",
            "market_data_total_ticker_count": 3,
            "market_data_valid_close_ticker_count": 3,
            "market_data_valid_nav_ticker_count": 3,
            "market_data_source_date_status": "normal",
            "market_data_close_status": "normal",
            "market_data_nav_status": "normal",
        }
        failed_at = "2026-12-03T01:15:00+00:00"
        pipeline = {
            "status": "failed",
            "current_step": "KRX ETF 일별매매자료 기준일 갱신",
            "failed_at": failed_at,
            "error": "KRX request timed out",
            "completed_steps": [],
        }
        checks = build_krx_market_checks(
            discovery, {"date_used": "20261202"}, pipeline,
            date(2026, 12, 1), date(2026, 11, 30),
            now=datetime(2026, 12, 3, 2, tzinfo=timezone.utc),
        )
        for check in checks:
            self.assertEqual(check["source_as_of"], "2026-12-01")
            self.assertEqual(check["fetched_at"], "2026-12-02T00:00:00+00:00")
            self.assertEqual(check["latest_attempt"]["status"], "failed")
            self.assertEqual(check["latest_attempt"]["at"], failed_at)
            self.assertEqual(check["latest_attempt"]["error"], "KRX request timed out")


if __name__ == "__main__":
    unittest.main()
