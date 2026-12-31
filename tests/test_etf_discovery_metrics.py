import unittest
from unittest.mock import patch
from datetime import datetime, timezone
import pandas as pd

from etf_discovery import score_momentum, score_52w_band, score_60d_trend, calculate_fund_flow, rank_fund_flows, _load_or_fetch_market_day, _latest_market_value_metadata, _period_metadata, _fund_flow_period_metadata


class ETFDiscoveryMetricTests(unittest.TestCase):
    def test_latest_close_and_nav_keep_their_source_dates(self):
        history = pd.DataFrame({
            "기준일": ["20261202"], "종가": [103], "NAV": [100],
        }, index=[pd.Timestamp("2026-12-02")])
        result = _latest_market_value_metadata(history, "2026-12-02")
        self.assertEqual(result["judgment_target_date"], "2026-12-02")
        self.assertEqual(result["observation_date"], "2026-12-02")
        self.assertEqual(result["market_data_freshness_status"], "current")
        self.assertEqual(result["close_as_of"], "2026-12-02")
        self.assertEqual(result["nav_as_of"], "2026-12-02")
        self.assertEqual(result["premium_discount_pct"], 3.0)
        self.assertEqual(result["premium_discount_status"], "normal")

    def test_missing_nav_keeps_close_but_does_not_calculate_premium(self):
        history = pd.DataFrame({
            "기준일": ["20261202"], "종가": [103], "NAV": [None],
        }, index=[pd.Timestamp("2026-12-02")])
        result = _latest_market_value_metadata(history, "2026-12-02")
        self.assertEqual(result["close_as_of"], "2026-12-02")
        self.assertIsNone(result["nav"])
        self.assertIsNone(result["nav_as_of"])
        self.assertIsNone(result["premium_discount_pct"])
        self.assertEqual(result["premium_discount_status"], "nav_unavailable")

    def test_old_nav_date_is_preserved_and_premium_is_unavailable(self):
        history = pd.DataFrame({
            "기준일": ["20261202"], "종가 기준일": ["20261202"],
            "NAV 기준일": ["20261201"], "종가": [103], "NAV": [100],
        }, index=[pd.Timestamp("2026-12-02")])
        result = _latest_market_value_metadata(history, "2026-12-02")
        self.assertEqual(result["close_as_of"], "2026-12-02")
        self.assertEqual(result["nav_as_of"], "2026-12-01")
        self.assertIsNone(result["premium_discount_pct"])
        self.assertEqual(result["premium_discount_status"], "nav_source_date_mismatch")

    def test_legacy_row_without_source_date_is_not_assigned_a_date(self):
        history = pd.DataFrame({"종가": [103], "NAV": [100]}, index=[pd.Timestamp("2026-12-02")])
        result = _latest_market_value_metadata(history, "2026-12-02")
        self.assertIsNone(result["close_as_of"])
        self.assertIsNone(result["nav_as_of"])
        self.assertIsNone(result["premium_discount_pct"])
        self.assertEqual(result["premium_discount_status"], "close_source_date_unavailable")

    def test_stale_ticker_history_does_not_define_judgment_target_date(self):
        history = pd.DataFrame({
            "기준일": ["20261120"], "종가": [103], "NAV": [100],
        }, index=[pd.Timestamp("2026-11-20")])
        result = _latest_market_value_metadata(history, "2026-12-02")
        self.assertEqual(result["judgment_target_date"], "2026-12-02")
        self.assertEqual(result["observation_date"], "2026-11-20")
        self.assertEqual(result["market_data_freshness_status"], "stale")
        self.assertEqual(result["premium_discount_status"], "observation_date_mismatch")
        self.assertIsNone(result["premium_discount_pct"])

    def test_unknown_judgment_target_date_is_not_filled_from_last_observation(self):
        history = pd.DataFrame({
            "기준일": ["20261202"], "종가": [103], "NAV": [100],
        }, index=[pd.Timestamp("2026-12-02")])
        result = _latest_market_value_metadata(history, None)
        self.assertIsNone(result["judgment_target_date"])
        self.assertEqual(result["observation_date"], "2026-12-02")
        self.assertEqual(result["market_data_freshness_status"], "unknown")
        self.assertEqual(result["premium_discount_status"], "judgment_target_date_unavailable")
        self.assertIsNone(result["premium_discount_pct"])

    def test_twenty_day_momentum_uses_twenty_trading_intervals(self):
        closes = pd.Series([100 + i for i in range(21)])
        frame = pd.DataFrame({"종가": closes})
        momentum, score = score_momentum(frame)
        self.assertAlmostEqual(momentum, 20.0, places=2)
        self.assertGreater(score, 0)

    def test_metric_period_metadata_keeps_exact_source_dates_and_window_size(self):
        dates = pd.date_range("2026-11-02", periods=22, freq="B")
        history = pd.DataFrame({
            "종가": range(100, 122),
            "NAV": [100.0] * 22,
            "순자산총액": [1_000_000_000 + i * 10_000_000 for i in range(22)],
        }, index=dates)
        momentum_period = _period_metadata(history, "종가", 21)
        flow_period = _fund_flow_period_metadata(history, 20)
        self.assertEqual(momentum_period["start"], dates[1].date().isoformat())
        self.assertEqual(momentum_period["end"], dates[-1].date().isoformat())
        self.assertEqual(momentum_period["observations"], 21)
        self.assertEqual(flow_period["start"], dates[1].date().isoformat())
        self.assertEqual(flow_period["end"], dates[-1].date().isoformat())
        self.assertEqual(flow_period["observations"], 20)
        self.assertEqual(flow_period["window"], 20)


    def test_daily_market_cache_reuses_saved_krx_response(self):
        import json
        import tempfile
        from pathlib import Path
        import etf_discovery

        with tempfile.TemporaryDirectory() as tmp:
            old_dir = etf_discovery.MARKET_HISTORY_CACHE_DIR
            try:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = tmp
                path = Path(tmp) / "20261127.json"
                path.write_text(json.dumps({
                    "success": True,
                    "requested_date": "2026-11-27",
                    "source_as_of": "2026-11-27",
                    "fetched_at": "2026-11-27T08:15:00+00:00",
                    "total_ticker_count": 1,
                    "valid_close_ticker_count": 1,
                    "valid_nav_ticker_count": 1,
                    "source_date_status": "normal",
                    "close_status": "normal",
                    "nav_status": "normal",
                    "rows": {"123456": {"종가": 100, "NAV": 99}}
                }), encoding="utf-8")
                with patch("etf_discovery.fetch_etf_daily_trade") as fetch:
                    rows, success, metadata = _load_or_fetch_market_day(
                        "20261127", {"123456"}, include_metadata=True
                    )
                fetch.assert_not_called()
                self.assertTrue(success)
                self.assertEqual(rows["123456"]["종가"], 100)
                self.assertEqual(metadata["fetched_at"], "2026-11-27T08:15:00+00:00")
                self.assertEqual(metadata["valid_nav_ticker_count"], 1)
            finally:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = old_dir

    def test_daily_market_cache_records_separate_close_and_nav_coverage(self):
        import json
        import tempfile
        from pathlib import Path
        import etf_discovery

        frame = pd.DataFrame({
            "기준일": ["20261201", "20261201", "20261201"],
            "종가": [100, 101, 102],
            "NAV": [99, None, 97],
        }, index=["123456", "234567", "345678"])
        with tempfile.TemporaryDirectory() as tmp:
            old_dir = etf_discovery.MARKET_HISTORY_CACHE_DIR
            try:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = tmp
                with patch("etf_discovery.fetch_etf_daily_trade", return_value=frame):
                    rows, success, metadata = _load_or_fetch_market_day(
                        "20261201", set(frame.index), include_metadata=True
                    )
                cache = json.loads((Path(tmp) / "20261201.json").read_text(encoding="utf-8"))
                self.assertTrue(success)
                self.assertEqual(len(rows), 3)
                self.assertEqual(metadata["source_as_of"], "2026-12-01")
                self.assertEqual(metadata["total_ticker_count"], 3)
                self.assertEqual(metadata["valid_close_ticker_count"], 3)
                self.assertEqual(metadata["valid_nav_ticker_count"], 2)
                self.assertEqual(metadata["close_status"], "normal")
                self.assertEqual(metadata["nav_status"], "partial")
                fetched_at = datetime.fromisoformat(metadata["fetched_at"])
                self.assertEqual(fetched_at.utcoffset(), timezone.utc.utcoffset(fetched_at))
                self.assertEqual(cache["fetched_at"], metadata["fetched_at"])
                self.assertEqual(cache["valid_nav_ticker_count"], 2)
            finally:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = old_dir

    def test_legacy_market_cache_without_fetch_time_stays_unknown(self):
        import json
        import tempfile
        from pathlib import Path
        import etf_discovery

        with tempfile.TemporaryDirectory() as tmp:
            old_dir = etf_discovery.MARKET_HISTORY_CACHE_DIR
            try:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = tmp
                path = Path(tmp) / "20261127.json"
                path.write_text(json.dumps({
                    "success": True,
                    "rows": {"123456": {"종가": 100, "NAV": 99}}
                }), encoding="utf-8")
                with patch("etf_discovery.fetch_etf_daily_trade") as fetch:
                    rows, success, metadata = _load_or_fetch_market_day(
                        "20261127", {"123456"}, include_metadata=True
                    )
                fetch.assert_not_called()
                self.assertTrue(success)
                self.assertEqual(rows["123456"]["NAV"], 99)
                self.assertIsNone(metadata["fetched_at"])
                self.assertIsNone(metadata["source_as_of"])
                self.assertIsNone(metadata["total_ticker_count"])
                self.assertIsNone(metadata["nav_status"])
            finally:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = old_dir

    def test_recent_empty_market_cache_is_retried(self):
        import json
        import tempfile
        from pathlib import Path
        from datetime import datetime
        import etf_discovery

        with tempfile.TemporaryDirectory() as tmp:
            old_dir, old_today = etf_discovery.MARKET_HISTORY_CACHE_DIR, etf_discovery.TODAY
            try:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = tmp
                etf_discovery.TODAY = datetime(2026, 12, 1)
                path = Path(tmp) / "20261201.json"
                path.write_text(json.dumps({"success": False, "rows": {}}), encoding="utf-8")
                frame = pd.DataFrame({"종가": [100], "NAV": [99]}, index=["123456"])
                with patch("etf_discovery.fetch_etf_daily_trade", return_value=frame) as fetch:
                    rows, success = _load_or_fetch_market_day("20261201", {"123456"})
                fetch.assert_called_once()
                self.assertTrue(success)
                self.assertEqual(rows["123456"]["종가"], 100)
            finally:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = old_dir
                etf_discovery.TODAY = old_today

    def test_old_empty_market_cache_is_treated_as_non_trading_day(self):
        import json
        import tempfile
        from pathlib import Path
        from datetime import datetime
        import etf_discovery

        with tempfile.TemporaryDirectory() as tmp:
            old_dir, old_today = etf_discovery.MARKET_HISTORY_CACHE_DIR, etf_discovery.TODAY
            try:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = tmp
                etf_discovery.TODAY = datetime(2026, 12, 1)
                path = Path(tmp) / "20261120.json"
                path.write_text(json.dumps({"success": False, "rows": {}}), encoding="utf-8")
                with patch("etf_discovery.fetch_etf_daily_trade") as fetch:
                    rows, success = _load_or_fetch_market_day("20261120", {"123456"})
                fetch.assert_not_called()
                self.assertFalse(success)
                self.assertEqual(rows, {})
            finally:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = old_dir
                etf_discovery.TODAY = old_today

    def test_60d_trend_is_available_for_etfs_without_252_sessions(self):
        frame = pd.DataFrame({"종가": [100 + i * 0.2 for i in range(61)]})
        ret, score = score_60d_trend(frame)
        self.assertAlmostEqual(ret, 12.0, places=2)
        self.assertEqual(score, 80)
        self.assertEqual(score_60d_trend(frame.iloc[:60]), (None, None))

    def test_aum_nav_adjusted_flow_removes_price_return_component(self):
        # NAV +10%, AUM +10%: 순설정 추정액은 0이어야 한다.
        frame = pd.DataFrame({
            "NAV": [100, 110] + [110] * 19,
            "순자산총액": [1000, 1100] + [1100] * 19,
        })
        amount, flow_pct = calculate_fund_flow(frame)
        self.assertAlmostEqual(amount, 0.0, places=6)
        self.assertAlmostEqual(flow_pct, 0.0, places=6)

    def test_aum_growth_without_nav_growth_is_detected_as_net_creation(self):
        frame = pd.DataFrame({
            "NAV": [100] * 21,
            "순자산총액": [1_000_000_000_000] + [1_010_000_000_000] * 20,
        })
        amount, flow_pct = calculate_fund_flow(frame)
        self.assertGreater(amount, 0)
        self.assertGreater(flow_pct, 0)

    def test_fund_flow_percentile_preserves_inflow_and_outflow_direction(self):
        scores = rank_fund_flows({"out": -1.0, "flat": 0.0, "in": 1.0})
        self.assertLess(scores["out"], 50)
        self.assertEqual(scores["flat"], 50)
        self.assertGreater(scores["in"], 50)

    def test_52_week_band_requires_full_252_trading_sessions(self):
        short = pd.DataFrame({"종가": list(range(1, 252))})
        long = pd.DataFrame({"종가": list(range(1, 253))})
        self.assertEqual(score_52w_band(short), (None, 0))
        position, score = score_52w_band(long)
        self.assertEqual(position, 100.0)
        self.assertIsInstance(score, int)



import unittest


class FundFlowZeroAumF102Test(unittest.TestCase):
    """F102(345차): 12-18 하루치 순자산 0·확정 전 NAV가 캐시에 남은 사례."""

    @staticmethod
    def _flow_frame(zero_day=None):
        import pandas as pd

        index = pd.bdate_range("2026-11-02", periods=23)
        nav = [100.0] * 16 + [103.0] * 7
        aum = [1000.0 * value for value in nav]
        if zero_day is not None:
            aum[zero_day] = 0.0
        return pd.DataFrame({"NAV": nav, "순자산총액": aum}, index=index)

    @staticmethod
    def _daily(aum, nav=(100.0, 200.0)):
        import pandas as pd

        return pd.DataFrame(
            {"종가": list(nav), "NAV": list(nav), "순자산총액": [aum, aum]},
            index=["111111", "222222"],
        )

    def _run_day(self, date_key, daily, cache_payload=None):
        import json
        import os
        import tempfile
        from datetime import datetime

        import etf_discovery

        calls = []

        def fake_fetch(bas_dd, *args, **kwargs):
            calls.append(bas_dd)
            return daily()

        saved_attrs = (etf_discovery.MARKET_HISTORY_CACHE_DIR, etf_discovery.TODAY, etf_discovery.fetch_etf_daily_trade)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                etf_discovery.MARKET_HISTORY_CACHE_DIR = tmp
                etf_discovery.TODAY = datetime(2026, 12, 21)
                etf_discovery.fetch_etf_daily_trade = fake_fetch
                path = os.path.join(tmp, f"{date_key}.json")
                if cache_payload is not None:
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(cache_payload, f, ensure_ascii=False)
                rows, success = etf_discovery._load_or_fetch_market_day(date_key, {"111111", "222222"})
                with open(path, "r", encoding="utf-8") as f:
                    saved = json.load(f)
            finally:
                (etf_discovery.MARKET_HISTORY_CACHE_DIR, etf_discovery.TODAY,
                 etf_discovery.fetch_etf_daily_trade) = saved_attrs
        return rows, success, saved, calls

    def test_zero_aum_day_is_treated_as_missing(self):
        from etf_discovery import calculate_fund_flow

        amount, flow_pct = calculate_fund_flow(self._flow_frame(zero_day=15))
        self.assertIsNotNone(flow_pct)
        self.assertAlmostEqual(float(flow_pct), 0.0, places=9)
        self.assertAlmostEqual(float(amount), 0.0, places=9)

    def test_zero_aum_response_is_not_saved_as_success(self):
        rows, success, saved, calls = self._run_day("20261218", lambda: self._daily(0.0))
        self.assertEqual(calls, ["20261218"])
        self.assertFalse(success)
        self.assertEqual(rows, {})
        self.assertFalse(saved["success"])
        self.assertIn("순자산총액", saved.get("rejected_reason", ""))

    def test_cached_zero_aum_is_refetched(self):
        cache = {"success": True, "fetched_at": "2026-12-21T00:37:00+00:00", "rows": {
            "111111": {"NAV": 100.0, "순자산총액": 0.0}, "222222": {"NAV": 200.0, "순자산총액": 0.0}}}
        rows, success, saved, calls = self._run_day("20261218", lambda: self._daily(5e10), cache)
        self.assertEqual(calls, ["20261218"])
        self.assertTrue(success)
        self.assertGreater(rows["111111"]["순자산총액"], 0)

    def test_cache_fetched_before_next_weekday_is_refetched(self):
        cache = {"success": True, "fetched_at": "2026-12-19T01:15:10+00:00", "rows": {
            "111111": {"NAV": 99.0, "순자산총액": 5e10}, "222222": {"NAV": 199.0, "순자산총액": 5e10}}}
        rows, success, saved, calls = self._run_day("20261218", lambda: self._daily(5e10), cache)
        self.assertEqual(calls, ["20261218"])
        self.assertTrue(success)
        self.assertEqual(rows["111111"]["NAV"], 100.0)

    def test_cache_fetched_on_next_weekday_is_kept(self):
        cache = {"success": True, "fetched_at": "2026-12-21T00:37:00+00:00", "rows": {
            "111111": {"NAV": 99.0, "순자산총액": 5e10}, "222222": {"NAV": 199.0, "순자산총액": 5e10}}}
        rows, success, saved, calls = self._run_day("20261218", lambda: self._daily(5e10), cache)
        self.assertEqual(calls, [])
        self.assertTrue(success)
        self.assertEqual(rows["111111"]["NAV"], 99.0)


if __name__ == "__main__":
    unittest.main()


class MarketPendingDatesS9Test(unittest.TestCase):
    def test_cutoff_day_is_retryable(self):
        from etf_discovery import _rejected_market_dates

        self.assertEqual(
            _rejected_market_dates({"20261230": {"rejected_reason": "invalid aum"}}, set(), "20261230"),
            [{"date": "20261230", "status": "retry", "reason": "invalid aum", "retry_until": "20270106"}],
        )

    def test_older_rejection_survives_later_success(self):
        from etf_discovery import _rejected_market_dates

        result = _rejected_market_dates(
            {"20261230": {"rejected_reason": "invalid aum"}, "20270104": {}},
            {"20270104"},
            "20261231",
        )
        self.assertEqual([(item["date"], item["status"]) for item in result], [("20261230", "excluded")])

    def test_success_and_empty_without_reason_are_omitted(self):
        from etf_discovery import _rejected_market_dates

        result = _rejected_market_dates(
            {"20261230": {"rejected_reason": "old reason"}, "20261231": {}},
            {"20261230"},
            "20261228",
        )
        self.assertEqual(result, [])

    def test_fresh_and_expired_cached_rejection_keep_reason(self):
        from tempfile import TemporaryDirectory
        import etf_discovery as module

        date = "20261230"
        wanted = {"123456"}
        daily = pd.DataFrame({"sample": [1]}, index=["123456"])
        with TemporaryDirectory() as cache, patch.object(module, "MARKET_HISTORY_CACHE_DIR", cache), \
             patch.object(module, "_market_response_metadata", return_value={"requested_date": date}), \
             patch.object(module, "fetch_etf_daily_trade", return_value=daily) as fetch, \
             patch("krx_openapi.etf_daily_frame_problem", return_value="invalid aum"):
            with patch.object(module, "TODAY", datetime(2027, 1, 6)):
                fresh = module._load_or_fetch_market_day(date, wanted, include_metadata=True)
            with patch.object(module, "TODAY", datetime(2027, 1, 7)):
                cached = module._load_or_fetch_market_day(date, wanted, include_metadata=True)
            fetch.assert_called_once_with(date, timeout=12)

        for rows, success, metadata in (fresh, cached):
            self.assertEqual(rows, {})
            self.assertFalse(success)
            self.assertEqual(metadata["rejected_reason"], "invalid aum")

    def test_ui_note_does_not_change_status_label(self):
        from pathlib import Path

        html = (Path(__file__).resolve().parents[1] / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("discovery?.market_data_pending_dates", html)
        self.assertIn("escapeHtml(pendingDatesSummary + pendingDatesMore)", html)
        self.assertIn("${pendingDatesNote}", html)
        self.assertIn('    const dataStatusLabel = healthOutdated\n      ? "최신 수집 후 검증 미갱신"\n      : stale\n        ? `원천 데이터 확인 필요${staleDetail}`\n        : `원천 기준일 확인 완료${advisoryDetail}`;\n', html)
