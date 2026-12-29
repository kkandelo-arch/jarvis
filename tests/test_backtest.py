from unittest.mock import patch
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import pandas as pd

import backtest as bt


def _write_cache_days(cache_dir, ticker, start_price=10000.0, days=120, step=15.0):
    dates = pd.bdate_range("2026-01-02", periods=days)
    for i, dt in enumerate(dates):
        key = dt.strftime("%Y%m%d")
        payload = {"date": key, "rows": {ticker: {"close": start_price + i * step}}}
        with open(os.path.join(cache_dir, f"{key}.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f)


class BacktestOfficialApiTests(unittest.TestCase):
    def test_backtest_has_no_pykrx_dependency(self):
        src = Path(bt.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import pykrx", src)
        self.assertNotIn("from pykrx", src)

    def test_fetch_close_series_prefers_official_cache_when_sufficient(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_cache_days(tmp, "069500", days=100)
            with mock.patch.object(bt.krx_openapi, "fetch_etf_daily_trade") as api_mock:
                series_map = bt.fetch_close_series_map(["069500"], cache_dir=tmp, min_points=90)
            api_mock.assert_not_called()
            self.assertEqual(len(series_map["069500"]), 100)

    def test_fetch_close_series_falls_back_to_krx_openapi_daily_trade(self):
        fake_df = pd.DataFrame({"종가": [21500.0]}, index=pd.Index(["069500"], name="ticker"))
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(bt.krx_openapi, "fetch_etf_daily_trade", return_value=fake_df) as api_mock:
                series_map = bt.fetch_close_series_map(
                    ["069500"],
                    cache_dir=tmp,
                    lookback_days=7,
                    min_points=1,
                    now=datetime(2026, 12, 23, 16, 0, tzinfo=bt.KST),
                )
            self.assertGreaterEqual(api_mock.call_count, 1)
            self.assertGreaterEqual(len(series_map["069500"]), 1)
            self.assertAlmostEqual(float(series_map["069500"].iloc[-1]), 21500.0)

    def test_score_risk_adjusted_momentum_prefers_uptrend_over_downtrend(self):
        idx = pd.bdate_range("2026-01-02", periods=140)
        up = pd.Series([10000.0 * (1.0015 ** i) for i in range(140)], index=idx)
        down = pd.Series([10000.0 * (0.9985 ** i) for i in range(140)], index=idx)
        s_up = bt.score_risk_adjusted_momentum(up)
        s_down = bt.score_risk_adjusted_momentum(down)
        self.assertIsNotNone(s_up)
        self.assertIsNotNone(s_down)
        self.assertGreater(s_up, s_down)

    def test_evaluate_ticker_series_returns_valid_metrics(self):
        idx = pd.bdate_range("2026-01-02", periods=160)
        up = pd.Series([10000.0 * (1.002 ** i) for i in range(160)], index=idx)
        res = bt.evaluate_ticker_series("069500", "KODEX 200", up)
        self.assertIsNotNone(res)
        self.assertGreater(res["signals"], 0)
        self.assertEqual(res["win_rate"], 100.0)
        self.assertEqual(res["confidence"], "높음")

    def test_run_backtest_preserves_existing_file_when_zero_valid_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_file = os.path.join(tmp, "backtest_result.json")
            original = {"preserved": True, "results": {"069500": {"confidence": "보통"}}}
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(original, f)
            empty_cache = os.path.join(tmp, "empty_cache")
            os.makedirs(empty_cache, exist_ok=True)
            with mock.patch.object(bt.krx_openapi, "fetch_etf_daily_trade", side_effect=RuntimeError("offline")):
                result = bt.run_backtest(
                    output_path=out_file,
                    cache_dir=empty_cache,
                    tickers=[("069500", "KODEX 200")],
                    now=datetime(2026, 12, 23, 16, 0, tzinfo=bt.KST),
                )
            self.assertIsNone(result)
            with open(out_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            self.assertEqual(loaded, original)


    def test_fetch_close_series_saves_api_result_to_cache_for_reuse(self):
        fake_df = pd.DataFrame({"종가": [22000.0]}, index=["069500"])
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(bt.krx_openapi, "fetch_etf_daily_trade", return_value=fake_df) as api_mock:
                first = bt.fetch_close_series_map(
                    ["069500"],
                    cache_dir=tmp,
                    lookback_days=3,
                    min_points=1,
                    now=datetime(2026, 12, 29, 15, 0, tzinfo=bt.KST),
                )
            self.assertGreaterEqual(api_mock.call_count, 1)
            self.assertGreaterEqual(len(first["069500"]), 1)

            with patch.object(bt.krx_openapi, "fetch_etf_daily_trade", side_effect=AssertionError("should reuse cache")):
                second = bt.fetch_close_series_map(
                    ["069500"],
                    cache_dir=tmp,
                    lookback_days=3,
                    min_points=1,
                    now=datetime(2026, 12, 29, 15, 0, tzinfo=bt.KST),
                )
            self.assertEqual(len(second["069500"]), len(first["069500"]))


if __name__ == "__main__":
    unittest.main()
