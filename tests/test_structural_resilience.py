"""구조적 재발 방지 회귀 테스트 (SSOT 미확정 응답 차단 · 공용 캐시 보호 · risk_monitor DataFrame/dict 호환)."""
import json
import pathlib
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import pandas as pd

import backtest as bt
import krx_etf_holdings
import krx_openapi
import risk_monitor


class StructuralResilienceTests(unittest.TestCase):
    def test_ssot_rejects_unfinalized_zero_nav_and_aum_and_date_mismatch(self):
        zero_df = pd.DataFrame(
            {"기준일": ["20261230", "20261230"], "종가": [10000.0, 20000.0], "NAV": [0.0, 0.0], "순자산총액": [0.0, 0.0]},
            index=["069500", "102110"],
        )
        self.assertIsNotNone(krx_openapi.etf_daily_frame_problem(zero_df, requested_date="20261230"))

        mismatch_df = pd.DataFrame(
            {"기준일": ["20261229"], "종가": [10000.0], "NAV": [10000.0], "순자산총액": [1e9]},
            index=["069500"],
        )
        self.assertIsNotNone(krx_openapi.etf_daily_frame_problem(mismatch_df, requested_date="20261230"))

        valid_df = pd.DataFrame(
            {"기준일": ["20261230"], "종가": [10000.0], "NAV": [10010.0], "순자산총액": [1e9]},
            index=["069500"],
        )
        self.assertIsNone(krx_openapi.etf_daily_frame_problem(valid_df, requested_date="20261230"))

    def test_krx_etf_holdings_skips_unfinalized_zero_nav_day(self):
        zero_day = pd.DataFrame(
            {"기준일": ["20261230"], "종가": [10000.0], "NAV": [0.0], "순자산총액": [0.0]},
            index=["069500"],
        )
        valid_day = pd.DataFrame(
            {"기준일": ["20261229"], "종가": [10000.0], "NAV": [10005.0], "순자산총액": [5e9]},
            index=["069500"],
        )

        def fake_fetch(day):
            return zero_day if day == "20261230" else (valid_day if day == "20261229" else pd.DataFrame())

        with mock.patch.object(krx_etf_holdings, "fetch_etf_daily_trade", side_effect=fake_fetch):
            found = krx_etf_holdings.latest_etf_trading_dates(["069500"], today=datetime(2026, 12, 30, 10, 0))
        self.assertEqual(found, {"069500": "20261229"})

    def test_backtest_preserves_rich_discovery_cache_and_rejects_unfinalized_df(self):
        with tempfile.TemporaryDirectory() as tmp:
            rich_path = Path(tmp) / "20261229.json"
            rich_payload = {
                "success": True,
                "fetched_at": "2026-12-30T01:00:00Z",
                "rows": {"069500": {"종가": 35000.0, "NAV": 35010.0, "순자산총액": 5e11}},
            }
            rich_path.write_text(json.dumps(rich_payload), encoding="utf-8")

            zero_df = pd.DataFrame(
                {"기준일": ["20261230"], "종가": [35000.0], "NAV": [0.0], "순자산총액": [0.0]},
                index=["069500"],
            )
            with mock.patch.object(bt.krx_openapi, "fetch_etf_daily_trade", return_value=zero_df):
                bt.fetch_close_series_map(
                    ["069500"],
                    cache_dir=tmp,
                    lookback_days=5,
                    min_points=5,
                    now=datetime(2026, 12, 30, 16, 0, tzinfo=bt.KST),
                )

            reloaded = json.loads(rich_path.read_text(encoding="utf-8"))
            self.assertEqual(reloaded["fetched_at"], rich_payload["fetched_at"])
            self.assertEqual(reloaded["rows"]["069500"]["NAV"], 35010.0)
            self.assertFalse((Path(tmp) / "20261230.json").exists())

    def test_risk_monitor_reads_dict_cache_and_dataframe_fetcher_without_clobbering_rich_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            rich_path = Path(tmp) / "20261228.json"
            rich_payload = {
                "success": True,
                "fetched_at": "2026-12-29T01:00:00Z",
                "rows": {"069500": {"종가": 34000.0, "NAV": 34010.0, "순자산총액": 4e11}},
            }
            rich_path.write_text(json.dumps(rich_payload), encoding="utf-8")

            def fake_fetch(day):
                if day == "20261229":
                    return pd.DataFrame(
                        {"기준일": ["20261229"], "종가": [34500.0], "NAV": [34510.0], "순자산총액": [4.1e11]},
                        index=["069500"],
                    )
                if day == "20261230":
                    return pd.DataFrame(
                        {"기준일": ["20261230"], "종가": [34500.0], "NAV": [0.0], "순자산총액": [0.0]},
                        index=["069500"],
                    )
                return pd.DataFrame()

            series = risk_monitor.load_etf_close_series(
                ["069500"],
                end_date=date(2026, 12, 30),
                lookback_days=5,
                cache_dir=tmp,
                fetcher=fake_fetch,
                max_api_fetches=5,
            )
            self.assertIn("069500", series)
            df = series["069500"]
            self.assertEqual(list(df.index), ["20261228", "20261229"])
            self.assertEqual(float(df.loc["20261228", "종가"]), 34000.0)
            self.assertEqual(float(df.loc["20261229", "종가"]), 34500.0)
            # rich cache untouched
            reloaded = json.loads(rich_path.read_text(encoding="utf-8"))
            self.assertEqual(reloaded["rows"]["069500"]["NAV"], 34010.0)
            self.assertFalse((Path(tmp) / "20261230.json").exists())


if __name__ == "__main__":
    unittest.main()


class Phase2ResilienceTests(unittest.TestCase):
    def test_market_schedule_uses_dynamic_extra_holidays_by_default(self):
        import market_schedule as ms
        from datetime import date

        with tempfile.TemporaryDirectory() as tmp:
            extra_file = pathlib.Path(tmp) / "extra.json"
            # 2028-05-10(수)은 기본 KRX_HOLIDAYS에 없는 평일
            extra_file.write_text(json.dumps({"holidays": ["2028-05-10"]}), encoding="utf-8")
            with mock.patch.object(ms, "EXTRA_HOLIDAYS_PATH", str(extra_file)):
                ms._EXTRA_HOLIDAYS_CACHE["key"] = None
                ms._EXTRA_HOLIDAYS_CACHE["holidays"] = None
                self.assertFalse(ms.is_trading_day(date(2028, 5, 10)))
                self.assertEqual(ms.prev_trading_day(date(2028, 5, 11)), date(2028, 5, 9))
                self.assertEqual(ms.next_trading_day(date(2028, 5, 9)), date(2028, 5, 11))

    def test_backtest_cache_write_does_not_overwrite_rich_discovery_cache(self):
        import backtest as bt

        with tempfile.TemporaryDirectory() as tmp:
            rich = {
                "success": True,
                "fetched_at": "2026-12-23T01:00:00+00:00",
                "rows": {"069500": {"종가": 35000.0, "NAV": 35010.0, "순자산총액": 5e12}},
            }
            p = pathlib.Path(tmp) / "20261222.json"
            p.write_text(json.dumps(rich), encoding="utf-8")
            df = pd.DataFrame({"종가": [35000.0]}, index=["069500"])
            bt._save_day_closes_to_cache(tmp, "20261222", df)
            loaded = json.loads(p.read_text(encoding="utf-8"))
            self.assertTrue(loaded["success"])
            self.assertEqual(loaded["rows"]["069500"]["NAV"], 35010.0)

    def test_risk_monitor_reads_dict_cache_skips_failed_and_preserves_rich_cache(self):
        import risk_monitor as rm

        with tempfile.TemporaryDirectory() as tmp:
            rich = {
                "success": True,
                "fetched_at": "2026-12-23T01:00:00+00:00",
                "rows": {"069500": {"종가": 35500.0, "NAV": 35510.0}},
            }
            p = pathlib.Path(tmp) / "20261222.json"
            p.write_text(json.dumps(rich), encoding="utf-8")
            failed = {"success": False, "rows": {}}
            (pathlib.Path(tmp) / "20261221.json").write_text(json.dumps(failed), encoding="utf-8")

            loaded = rm._load_cached_rows("20261222", tmp)
            self.assertIsInstance(loaded, list)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(rm._extract_ticker_close(loaded[0]), ('069500', 35500.0))
            self.assertIsNone(rm._load_cached_rows("20261221", tmp))

            rm._save_cached_rows("20261222", [{"ISU_SRT_CD": "069500", "TDD_CLSPRC": "1"}], tmp)
            after = json.loads(p.read_text(encoding="utf-8"))
            self.assertTrue(after["success"])
            self.assertEqual(after["rows"]["069500"]["종가"], 35500.0)

    def test_core_data_workflows_share_daily_concurrency_group(self):
        for wf in (
            ".github/workflows/daily_data_pipeline.yml",
            ".github/workflows/etf_discovery.yml",
            ".github/workflows/investment_decisions.yml",
            ".github/workflows/dart_smart_score.yml",
            ".github/workflows/build_etf_master_list.yml",
        ):
            text = pathlib.Path(wf).read_text(encoding="utf-8")
            self.assertIn("group: daily-investment-data", text, wf)

    def test_master_payload_keeps_source_and_records_actual_source(self):
        import build_etf_master_list as bem

        payload = bem.build_etf_master_payload(
            "20261222",
            [{"ticker": "069500", "name": "KODEX 200"}],
            response_source_date="20261222",
        )
        self.assertEqual(payload["source"], "KRX Open API etf_bydd_trd")
        self.assertTrue(payload.get("actual_source"))

    def test_index_html_allows_same_day_followup_decision_regeneration(self):
        html = pathlib.Path("docs/index.html").read_text(encoding="utf-8")
        self.assertIn("MAX_SAME_DAY_RECALC_MS", html)
        self.assertNotIn(
            'if (decisionAt > completedAt) return result("unknown", "최신 판단 보류");',
            html,
        )
