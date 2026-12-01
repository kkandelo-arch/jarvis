import unittest
from unittest.mock import patch
import pandas as pd

from etf_discovery import score_momentum, score_52w_band, score_60d_trend, calculate_fund_flow, rank_fund_flows, _load_or_fetch_market_day


class ETFDiscoveryMetricTests(unittest.TestCase):
    def test_twenty_day_momentum_uses_twenty_trading_intervals(self):
        closes = pd.Series([100 + i for i in range(21)])
        frame = pd.DataFrame({"종가": closes})
        momentum, score = score_momentum(frame)
        self.assertAlmostEqual(momentum, 20.0, places=2)
        self.assertGreater(score, 0)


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
                    "rows": {"123456": {"종가": 100, "NAV": 99}}
                }), encoding="utf-8")
                with patch("etf_discovery.fetch_etf_daily_trade") as fetch:
                    rows, success = _load_or_fetch_market_day("20261127", {"123456"})
                fetch.assert_not_called()
                self.assertTrue(success)
                self.assertEqual(rows["123456"]["종가"], 100)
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


if __name__ == "__main__":
    unittest.main()
