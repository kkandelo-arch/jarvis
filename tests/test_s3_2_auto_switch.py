"""S3-2 (W5·W6) 자동 전환 및 단일 일정 모듈(market_schedule) 회귀 시험."""
import os
import sys
import unittest
from datetime import date, datetime
from unittest import mock

import market_schedule as ms

HERE = os.path.dirname(os.path.abspath(__file__))
CI_DIR = os.path.join(HERE, "..", "ci")
if CI_DIR not in sys.path:
    sys.path.insert(0, CI_DIR)
import run_guard as g  # noqa: E402
import tick as t  # noqa: E402


def kst(iso_text):
    return datetime.fromisoformat(iso_text + "+09:00")


class MarketScheduleCutoverTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("MARKET_DATA_SOURCE", None)

    def test_cutover_boundary_before_and_on_2027_01_29(self):
        before = kst("2027-01-28T23:59")
        on_day = kst("2027-01-29T00:00")
        after = kst("2027-02-01T10:00")

        self.assertFalse(ms.is_portal_default(before))
        self.assertTrue(ms.is_portal_default(on_day))
        self.assertTrue(ms.is_portal_default(after))

        self.assertEqual(ms.publish_hour_kst(before), 11)
        self.assertEqual(ms.publish_hour_kst(on_day), 14)
        self.assertEqual(ms.cache_ready_hour_kst(before), 8)
        self.assertEqual(ms.cache_ready_hour_kst(on_day), 13)
        self.assertEqual(ms.daily_tick_window(before), ("08:00", "13:00"))
        self.assertEqual(ms.daily_tick_window(on_day), ("13:30", "19:00"))
        self.assertEqual(ms.health_tick_window(before), ("11:05", "13:00", "11:00"))
        self.assertEqual(ms.health_tick_window(on_day), ("14:05", "18:00", "14:00"))

    def test_env_override_takes_precedence_both_ways(self):
        before = kst("2026-12-23T10:00")
        after = kst("2027-02-01T10:00")

        self.assertEqual(ms.publish_hour_kst(before, env={"MARKET_DATA_SOURCE": "portal"}), 14)
        self.assertEqual(ms.daily_tick_window(before, env={"MARKET_DATA_SOURCE": "portal"}), ("13:30", "19:00"))
        self.assertEqual(ms.publish_hour_kst(after, env={"MARKET_DATA_SOURCE": "krx"}), 11)
        self.assertEqual(ms.daily_tick_window(after, env={"MARKET_DATA_SOURCE": "krx"}), ("08:00", "13:00"))

    def test_f102_cache_ready_respects_holidays_and_source_hours(self):
        # 2026-12-24(목) 자료: 12-25(금 성탄절 휴장) 수집은 다음 거래일(12-28 월 08:00 KST) 전이므로 재수집
        self.assertTrue(ms.is_fetched_before_publish("20261224", "2026-12-25T01:00:00+00:00"))
        self.assertTrue(ms.is_fetched_before_publish("20261224", "2026-12-27T22:59:00+00:00"))   # 12-28 07:59 KST
        self.assertFalse(ms.is_fetched_before_publish("20261224", "2026-12-27T23:00:00+00:00"))  # 12-28 08:00 KST

        # 2027-01-29(금) 전환 후 자료: 다음 거래일 2027-02-01(월) 13:00 KST 전 수집은 재수집, 13:00 이후 유지
        self.assertTrue(ms.is_fetched_before_publish("20270129", "2027-02-01T03:59:00+00:00"))   # 12:59 KST
        self.assertFalse(ms.is_fetched_before_publish("20270129", "2027-02-01T04:00:00+00:00"))  # 13:00 KST


class GuardAndTickCutoverTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("MARKET_DATA_SOURCE", None)
        self.cal = g.Cal(ms.KRX_HOLIDAYS)

    def test_guard_expected_day_uses_14_after_cutover(self):
        self.assertEqual(self.cal.expected_day(kst("2027-02-01T13:59")), date(2027, 1, 28))
        self.assertEqual(self.cal.expected_day(kst("2027-02-01T14:00")), date(2027, 1, 29))

    def test_guard_skips_morning_daily_schedule_after_portal_cutover(self):
        files = {
            "data/daily_data_pipeline.json": {
                "target_market_date": "2027-01-28",
                "status": "success",
                "data_dates": {"etf_master": "2027-01-28", "etf_discovery": "2027-01-28"},
            },
            "data/risk_score.json": {"market_data_as_of": "2027-01-28"},
        }
        reader = lambda p: files[p]
        # 2027-02-01 09:37 KST (포털 13시 전): schedule 건너뜀, dispatch는 항상 실행
        self.assertFalse(g.evaluate("daily", "schedule", kst("2027-02-01T09:37"), self.cal, reader)[0])
        self.assertTrue(g.evaluate("daily", "workflow_dispatch", kst("2027-02-01T09:37"), self.cal, reader)[0])
        # 2027-02-01 13:30 KST (포털 공개 후): 정상 실행
        self.assertTrue(g.evaluate("daily", "schedule", kst("2027-02-01T13:30"), self.cal, reader)[0])

    def test_tick_switches_daily_and_health_windows_after_cutover(self):
        pol_after = t.policy_for("daily", kst("2027-02-01T14:00"))
        self.assertEqual((pol_after[1], pol_after[2]), ("13:30", "19:00"))
        self.assertFalse(t.plan(kst("2027-02-01T10:00"), True, [], pol_after)[0])
        self.assertTrue(t.plan(kst("2027-02-01T14:00"), True, [], pol_after)[0])

        self.assertFalse(t.plan_health(kst("2027-02-01T11:10"), True, [])[0])
        self.assertTrue(t.plan_health(kst("2027-02-01T14:10"), True, [])[0])
        self.assertFalse(
            t.plan_health(kst("2027-02-01T14:30"), True, [{"createdAt": "2027-02-01T05:05:00Z", "status": "completed"}])[0]
        )


class FullIntegrationCutoverTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in ("KRX_OPEN_API_KEY", "DATA_GO_KR_SERVICE_KEY", "MARKET_DATA_SOURCE"):
            os.environ.pop(k, None)

    def test_krx_openapi_auto_switches_to_portal_on_2027_01_29(self):
        try:
            import krx_openapi as ko
        except ImportError:
            self.skipTest("pandas/requests not installed in local env")

        os.environ["KRX_OPEN_API_KEY"] = "krx-key"
        os.environ["DATA_GO_KR_SERVICE_KEY"] = "portal-key"
        sample = [{
            "basDt": "20270128", "srtnCd": "069500", "itmsNm": "KODEX 200",
            "clpr": "50000", "nav": "49950", "nPptTotAmt": "1000000000", "stLstgCnt": "20000",
        }]
        with mock.patch.object(ko, "_today_kst", return_value="20270129"):
            self.assertEqual(ko.describe_active_etf_market_source(), "data.go.kr getETFPriceInfo_V2")
            with mock.patch.object(ko, "_fetch_etf_daily_trade_krx", side_effect=AssertionError("KRX must not be called")):
                with mock.patch.object(ko, "_fetch_portal_items", return_value=sample) as portal:
                    frame = ko.fetch_etf_daily_trade("20270128")
        portal.assert_called_once()
        self.assertEqual(len(frame), 1)

        # MARKET_DATA_SOURCE=krx 지정은 전환일 이후에도 우선
        os.environ["MARKET_DATA_SOURCE"] = "krx"
        with mock.patch.object(ko, "_today_kst", return_value="20270129"):
            self.assertTrue(ko._use_krx_first(None))
            self.assertEqual(ko.describe_active_etf_market_source(), "KRX Open API etf_bydd_trd")

    def test_system_health_expected_day_auto_switches_to_14(self):
        try:
            import system_health as sh
        except ImportError:
            self.skipTest("pykrx/requests not installed in local env")

        sessions = [date(2027, 1, 27), date(2027, 1, 28), date(2027, 1, 29)]
        self.assertEqual(sh.expected_trading_day_for(kst("2027-02-01T13:59"), sessions), date(2027, 1, 28))
        self.assertEqual(sh.expected_trading_day_for(kst("2027-02-01T14:00"), sessions), date(2027, 1, 29))




class TestKrxHolidays2027(unittest.TestCase):
    def test_2027_holidays_full_year_16_weekdays(self):
        import market_schedule as ms
        import system_health as sh

        hol_2027 = sorted(d for d in ms.KRX_HOLIDAYS if d.year == 2027)
        self.assertEqual(len(hol_2027), 16)
        self.assertEqual(len(ms.KRX_HOLIDAYS), 18)
        self.assertEqual(max(ms.KRX_HOLIDAYS), date(2027, 12, 31))
        self.assertEqual(sh.KRX_HOLIDAYS, ms.KRX_HOLIDAYS)
        for d in hol_2027:
            self.assertLess(d.weekday(), 5, f"{d} must be a weekday")
        # 2027 주요 대체공휴일 및 연말 휴장 포함 확인
        self.assertIn(date(2027, 5, 3), ms.KRX_HOLIDAYS)
        self.assertIn(date(2027, 7, 19), ms.KRX_HOLIDAYS)
        self.assertIn(date(2027, 12, 31), ms.KRX_HOLIDAYS)
        self.assertFalse(ms.is_trading_day(date(2027, 5, 3)))
        self.assertFalse(ms.is_trading_day(date(2027, 7, 19)))
        # 휴장일 만료 30일 전 경고 시점이 2027-01-10이 아니라 2027-12-01로 이동했는지 확인
        self.assertFalse(sh.holiday_list_warning(date(2027, 1, 10)))
        self.assertFalse(sh.holiday_list_warning(date(2027, 11, 30)))
        self.assertTrue(sh.holiday_list_warning(date(2027, 12, 1)))


class TestCompareKrxPortal(unittest.TestCase):
    def test_compare_frames_exact_and_diff_detection(self):
        import pandas as pd
        import ci.compare_krx_portal as cmp_mod

        krx_df = pd.DataFrame(
            [
                {
                    "ticker": "069500",
                    "name": "KODEX 200",
                    "종가": 35000.0,
                    "NAV": 35012.5,
                    "순자산총액": 5000000000000.0,
                    "상장좌수": 140000000.0,
                    "거래대금": 250000000000.0,
                },
                {
                    "ticker": "102110",
                    "name": "TIGER 200",
                    "종가": 34800.0,
                    "NAV": 34810.0,
                    "순자산총액": 2000000000000.0,
                    "상장좌수": 57000000.0,
                    "거래대금": 100000000000.0,
                },
            ]
        ).set_index("ticker")

        portal_df = pd.DataFrame(
            [
                {
                    "ticker": "069500",
                    "name": "KODEX 200",
                    "종가": 35000.0,
                    "NAV": 35012.5,
                    "순자산총액": 5000000000000.0,
                    "상장좌수": 140000000.0,
                    "거래대금": 250000000000.0,
                },
                {
                    "ticker": "102110",
                    "name": "TIGER 200",
                    "종가": 34800.0,
                    "NAV": 34820.0,
                    "순자산총액": 2000000000000.0,
                    "상장좌수": 57000000.0,
                    "거래대금": 100000000000.0,
                },
            ]
        ).set_index("ticker")

        report = cmp_mod.compare_frames(krx_df, portal_df, "20261222")
        self.assertEqual(report["common_count"], 2)
        self.assertEqual(report["columns"]["종가"]["exact_match"], 2)
        self.assertEqual(report["columns"]["NAV"]["exact_match"], 1)
        self.assertAlmostEqual(report["columns"]["종가"]["median_ratio"], 1.0, places=6)
        lines = cmp_mod.format_report(report)
        self.assertTrue(any(ln.startswith("[W4-CMP-SUMMARY]") for ln in lines))
        self.assertTrue(any(ln.startswith("[W4-CMP-PRIMARY] col=NAV") for ln in lines))
        self.assertTrue(any(ln.startswith("[W4-CMP-SAMPLE] 069500") for ln in lines))


if __name__ == "__main__":
    unittest.main()
