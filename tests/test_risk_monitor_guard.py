import contextlib
import json
import os
import pathlib
import tempfile
import unittest
from datetime import date
from unittest import mock

import pandas as pd

import risk_monitor


def _fail(*args, **kwargs):
    raise RuntimeError("mock-fail")


def _has_emoji(text):
    return any(ord(ch) >= 0x2600 and ord(ch) != 0x2605 and not (0xAC00 <= ord(ch) <= 0xD7A3) for ch in str(text))


class TestRiskMonitorGuard(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("data", exist_ok=True)
        with open("data/risk_alerts.json", "w", encoding="utf-8") as f:
            json.dump({"alert_count": 7}, f)
        self.push = mock.MagicMock(return_value=True)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def saved(self):
        with open("data/risk_alerts.json", encoding="utf-8") as f:
            return json.load(f)

    @contextlib.contextmanager
    def patched(self, universe, loader, realtime=None, session="regular_close"):
        with (
            mock.patch.object(risk_monitor, "build_monitor_universe", return_value=universe),
            mock.patch.object(risk_monitor, "load_etf_close_series", side_effect=loader),
            mock.patch.object(risk_monitor, "fetch_realtime_price", return_value=realtime),
            mock.patch.object(risk_monitor, "_market_session", return_value=session),
            mock.patch.object(risk_monitor, "send_notification", self.push),
        ):
            yield

    def test_all_lookups_failing_keeps_previous_result_and_fails(self):
        universe = [("069500", "KODEX 200", "보유종목")]
        with self.patched(universe, _fail):
            with self.assertRaises(SystemExit):
                risk_monitor.main()
        self.assertEqual(self.saved(), {"alert_count": 7})
        self.assertEqual(self.push.call_count, 1)
        title = self.push.call_args.kwargs["title"]
        self.assertIn("[시스템 오류]", title)
        self.assertFalse(_has_emoji(title))

    def test_partial_failure_is_saved_with_counts(self):
        universe = [("069500", "KODEX 200", "보유종목"), ("102110", "TIGER 200", "발굴상위")]
        ok = pd.DataFrame({"종가": [100.0, 101.0]})

        def loader(tickers):
            return {"069500": ok}

        with self.patched(universe, loader):
            risk_monitor.main()
        out = self.saved()
        self.assertEqual(out["target_count"], 2)
        self.assertEqual(out["checked_count"], 1)
        self.assertEqual(out["skipped_count"], 1)
        self.assertEqual(out["skipped"][0]["ticker"], "102110")

    def test_excluded_only_universe_is_not_a_failure(self):
        universe = [("122630", "KODEX 레버리지", "발굴상위")]
        with self.patched(universe, _fail):
            risk_monitor.main()
        out = self.saved()
        self.assertEqual(out["target_count"], 0)
        self.assertEqual(out["checked_count"], 0)

    def test_load_etf_close_series_reuses_cache_and_official_fetcher(self):
        cache_dir = pathlib.Path(self.tmp.name) / "cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / "20261222.json").write_text(
            json.dumps({"date": "20261222", "rows": [{"ISU_SRT_CD": "069500", "TDD_CLSPRC": "35000"}]}),
            encoding="utf-8",
        )
        called = []

        def fake_fetch(date_str):
            called.append(date_str)
            if date_str == "20261223":
                return [{"ISU_SRT_CD": "069500", "TDD_CLSPRC": "35500"}]
            return []

        res = risk_monitor.load_etf_close_series(
            ["069500"],
            end_date=date(2026, 12, 23),
            lookback_days=2,
            cache_dir=cache_dir,
            fetcher=fake_fetch,
            max_api_fetches=5,
        )
        self.assertIn("069500", res)
        self.assertEqual(list(res["069500"]["종가"]), [35000.0, 35500.0])
        self.assertNotIn("20261222", called)
        self.assertIn("20261223", called)

    def test_no_pykrx_import_in_risk_monitor(self):
        src = pathlib.Path(risk_monitor.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import pykrx", src)
        self.assertNotIn("from pykrx", src)

    def test_volatility_normalized_level_catches_low_vol_etf_drop(self):
        closes = pd.Series([100.0 + (0.4 if i % 2 == 0 else -0.4) for i in range(65)])
        level, sigma, daily_vol = risk_monitor.classify_daily_move(-2.2, closes)
        self.assertIsNotNone(level)
        self.assertIsNotNone(sigma)
        self.assertGreaterEqual(sigma, 2.5)
        self.assertIsNotNone(daily_vol)

    def test_plain_language_no_emoji_push_notifications(self):
        prices = [200.0 - (i * 0.35) for i in range(251)] + [106.0]
        universe = [("360750", "TIGER 미국S&P500", "보유종목")]

        def loader(tickers):
            return {"360750": pd.DataFrame({"종가": prices})}

        with self.patched(universe, loader, session="intraday_provisional", realtime=100.9):
            risk_monitor.main()

        self.assertEqual(self.push.call_count, 2)
        titles = [c.kwargs["title"] for c in self.push.call_args_list]
        bodies = [c.kwargs["body"] for c in self.push.call_args_list]
        joined = "\n".join(titles + bodies)

        self.assertTrue(any("[급락 경고]" in t or "[긴급 급락]" in t for t in titles))
        self.assertTrue(any("[1년 바닥 부근]" in t for t in titles))
        self.assertIn("내 ETF", joined)
        self.assertIn("확인:", joined)
        self.assertNotIn("저가매수 검토", joined)
        self.assertNotIn("보유 긴급", joined)
        self.assertNotIn("보유 하단점검", joined)
        self.assertFalse(_has_emoji(joined))


if __name__ == "__main__":
    unittest.main()
