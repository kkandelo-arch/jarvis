import unittest
from datetime import datetime, timezone

from risk_score import build_risk_result, WEIGHTS
from unittest import mock
import pathlib
import pandas as pd
import risk_score as rs


def component(raw, score):
    return {
        "raw": raw,
        "score": score,
        "as_of": "2026-11-30",
        "status": "정상" if score is not None else "수집실패",
        "error": None,
    }


class RiskScorePartialDataTests(unittest.TestCase):
    def test_partial_data_renormalizes_only_available_weights(self):
        components = {
            "vix": component(30.0, 70),
            "high_yield_spread": component(None, None),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": component(-6.0, 70),
        }
        result = build_risk_result(components, now=datetime(2026, 11, 30, tzinfo=timezone.utc))
        expected_weight = WEIGHTS["vix"] + WEIGHTS["yield_curve_10y2y"] + WEIGHTS["kospi_drawdown_pct"]
        expected_score = round((70 * 0.30 + 40 * 0.20 + 70 * 0.20) / expected_weight)
        self.assertEqual(result["composite_score"], expected_score)
        self.assertEqual(result["coverage_pct"], 70)
        self.assertEqual(result["data_quality"]["status"], "부분수집")
        self.assertIn("high_yield_spread", result["data_quality"]["missing"])
        self.assertNotIn("high_yield_spread", result["weights_used"])

    def test_missing_indicator_is_not_silently_scored_zero(self):
        components = {
            "vix": component(None, None),
            "high_yield_spread": component(4.0, 40),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": component(None, None),
        }
        result = build_risk_result(components)
        self.assertEqual(result["coverage_pct"], 50)
        self.assertEqual(result["composite_score"], 40)
        self.assertEqual(result["weights_used"], {
            "high_yield_spread": 0.6,
            "yield_curve_10y2y": 0.4,
        })

    def test_below_minimum_coverage_aborts_instead_of_publishing_score(self):
        components = {
            "vix": component(None, None),
            "high_yield_spread": component(None, None),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": component(None, None),
        }
        with self.assertRaisesRegex(ValueError, "산출 보류"):
            build_risk_result(components)


def frame(*days, tz="Asia/Seoul"):
    index = pd.DatetimeIndex([pd.Timestamp(day) for day in days])
    if tz:
        index = index.tz_localize(tz)
    return pd.DataFrame({"Close": [float(i + 1) for i in range(len(days))]}, index=index)


def kst(month, day, hour, minute):
    return datetime(2026, month, day, hour, minute, tzinfo=rs.KST)


class KrxClosedRowsTests(unittest.TestCase):
    """W13: 한국 지수 일봉에서 마감 전 행을 뺀다 (F72)."""

    DAYS = ("2026-12-17", "2026-12-18", "2026-12-21")

    def kept(self, history, now):
        return [str(ts.date()) for ts in rs.drop_unclosed_krx_rows(history, now).index]

    def test_intraday_row_is_dropped(self):
        # 12-21 10:38 Daily: 장중 행 12-21을 빼고 12-18 종가를 쓴다
        self.assertEqual(self.kept(frame(*self.DAYS), kst(12, 21, 10, 38)), ["2026-12-17", "2026-12-18"])

    def test_close_done_boundary(self):
        self.assertEqual(self.kept(frame(*self.DAYS), kst(12, 21, 15, 39)), ["2026-12-17", "2026-12-18"])
        self.assertEqual(self.kept(frame(*self.DAYS), kst(12, 21, 15, 40)), list(self.DAYS))

    def test_saturday_keeps_last_session(self):
        self.assertEqual(self.kept(frame("2026-12-17", "2026-12-18"), kst(12, 19, 10, 16)), ["2026-12-17", "2026-12-18"])

    def test_missing_last_session_row_is_left_to_health_check(self):
        # F67: 마감한 12-18 행이 Yahoo에 아직 없으면 그대로 두고 system_health D5가 지연으로 잡는다
        self.assertEqual(self.kept(frame("2026-12-16", "2026-12-17"), kst(12, 19, 10, 16)), ["2026-12-16", "2026-12-17"])

    def test_future_row_is_dropped(self):
        self.assertEqual(self.kept(frame(*self.DAYS), kst(12, 18, 16, 0)), ["2026-12-17", "2026-12-18"])

    def test_utc_index_is_compared_in_kst(self):
        index = pd.DatetimeIndex([pd.Timestamp("2026-12-17 15:00"), pd.Timestamp("2026-12-20 15:00")]).tz_localize("UTC")
        history = pd.DataFrame({"Close": [1.0, 2.0]}, index=index)
        # UTC 12-20 15:00 = KST 12-21 00:00, 오늘 장중 행이라 뺀다
        self.assertEqual(len(rs.drop_unclosed_krx_rows(history, kst(12, 21, 10, 0))), 1)

    def test_naive_index(self):
        self.assertEqual(self.kept(frame(*self.DAYS, tz=None), kst(12, 21, 10, 0)), ["2026-12-17", "2026-12-18"])

    def test_only_korean_indices_are_filtered(self):
        history = frame(*self.DAYS)
        with mock.patch.object(rs.yf, "Ticker") as ticker:
            ticker.return_value.history.return_value = history
            self.assertEqual(len(rs._closed_history("^KS11", now=kst(12, 21, 10, 0), period="2mo")), 2)
            self.assertEqual(len(rs._closed_history("^KQ11", now=kst(12, 21, 10, 0), period="5d")), 2)
            self.assertEqual(len(rs._closed_history("^VIX", now=kst(12, 21, 10, 0), period="1mo")), 3)
            ticker.return_value.history.assert_called_with(period="1mo")

    def test_every_yahoo_history_call_goes_through_helper(self):
        source = pathlib.Path(rs.__file__).read_text(encoding="utf-8")
        self.assertEqual(source.count(".history("), 1)



class RiskScoreStabilityS7Tests(unittest.TestCase):
    """S7+(362차): KOSPI 기준일 회귀 차단(F110) 및 공공데이터포털 지수시세 교차 폴백(F57·R16)."""

    def test_regression_guard_preserves_newer_kospi_snapshot(self):
        prev_components = {
            "vix": component(17.0, 35),
            "high_yield_spread": component(3.5, 40),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": {"raw": -6.25, "score": 70, "as_of": "2026-12-22", "status": "정상", "error": None},
        }
        prev_indices = {
            "kospi": {"label": "코스피", "value": 5173.41, "change_pct": -2.21, "as_of": "2026-12-22"},
        }
        previous = build_risk_result(prev_components, prev_indices, now=datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc))

        # 12-23 Yahoo 결측으로 12-21 값으로 되돌아가려는 상황 (F110)
        new_components = dict(prev_components)
        new_components["kospi_drawdown_pct"] = {"raw": -4.13, "score": 40, "as_of": "2026-12-21", "status": "정상", "error": None}
        new_indices = {
            "kospi": {"label": "코스피", "value": 5290.34, "change_pct": 2.72, "as_of": "2026-12-21"},
        }
        candidate = build_risk_result(new_components, new_indices, now=datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc))

        guarded = rs.preserve_newer_kospi_snapshot(candidate, previous)
        self.assertTrue(guarded.get("regression_guard_applied"))
        self.assertEqual(guarded["market_data_as_of"], "2026-12-22")
        self.assertEqual(guarded["components"]["kospi_drawdown_pct"]["raw"], -6.25)
        self.assertEqual(guarded["components"]["kospi_drawdown_pct"]["score"], 70)
        self.assertTrue(guarded["components"]["kospi_drawdown_pct"]["preserved_from_previous"])
        self.assertEqual(guarded["market_indices"]["kospi"]["as_of"], "2026-12-22")
        self.assertEqual(guarded["market_indices"]["kospi"]["value"], 5173.41)

    def test_newer_date_advances_normally_without_guard(self):
        prev_components = {
            "vix": component(17.0, 35),
            "high_yield_spread": component(3.5, 40),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": {"raw": -4.13, "score": 40, "as_of": "2026-12-21", "status": "정상", "error": None},
        }
        previous = build_risk_result(prev_components, {"kospi": {"label": "코스피", "value": 5290.34, "change_pct": 2.72, "as_of": "2026-12-21"}})
        new_components = dict(prev_components)
        new_components["kospi_drawdown_pct"] = {"raw": -6.25, "score": 70, "as_of": "2026-12-22", "status": "정상", "error": None}
        candidate = build_risk_result(new_components, {"kospi": {"label": "코스피", "value": 5173.41, "change_pct": -2.21, "as_of": "2026-12-22"}})

        result = rs.preserve_newer_kospi_snapshot(candidate, previous)
        self.assertFalse(result.get("regression_guard_applied", False))
        self.assertEqual(result["market_data_as_of"], "2026-12-22")

    def test_portal_fallback_supplements_missing_yahoo_date(self):
        yahoo_df = pd.DataFrame(
            {"Close": [5100.0, 5200.0, 5290.34]},
            index=pd.DatetimeIndex([pd.Timestamp("2026-12-17"), pd.Timestamp("2026-12-18"), pd.Timestamp("2026-12-21")], tz="Asia/Seoul"),
        )
        portal_df = pd.DataFrame(
            {"Close": [5290.34, 5173.41]},
            index=pd.DatetimeIndex([pd.Timestamp("2026-12-21"), pd.Timestamp("2026-12-22")], tz="Asia/Seoul"),
        )
        with mock.patch.dict("os.environ", {"DATA_GO_KR_SERVICE_KEY": "test-key"}),              mock.patch.object(rs, "_closed_history", return_value=yahoo_df),              mock.patch.object(rs, "fetch_portal_index_closes", return_value=portal_df):
            hist, used = rs._closed_history_with_portal_fallback("^KS11", now=kst(12, 23, 13, 30), period="2mo")
        self.assertTrue(used)
        self.assertEqual(str(hist.index[-1].date()), "2026-12-22")
        self.assertAlmostEqual(float(hist["Close"].iloc[-1]), 5173.41)

    def test_portal_fallback_failure_keeps_yahoo_result_r16(self):
        yahoo_df = pd.DataFrame(
            {"Close": [5100.0, 5290.34]},
            index=pd.DatetimeIndex([pd.Timestamp("2026-12-18"), pd.Timestamp("2026-12-21")], tz="Asia/Seoul"),
        )
        with mock.patch.dict("os.environ", {"DATA_GO_KR_SERVICE_KEY": "test-key"}),              mock.patch.object(rs, "_closed_history", return_value=yahoo_df),              mock.patch.object(rs, "fetch_portal_index_closes", side_effect=RuntimeError("portal timeout")):
            hist, used = rs._closed_history_with_portal_fallback("^KS11", now=kst(12, 23, 13, 30), period="2mo")
        self.assertFalse(used)
        self.assertEqual(str(hist.index[-1].date()), "2026-12-21")

    def test_fetch_portal_index_closes_parses_official_schema(self):
        fake_resp = mock.Mock(status_code=200)
        fake_resp.json.return_value = {
            "response": {
                "header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."},
                "body": {
                    "items": {
                        "item": [
                            {"idxNm": "코스피", "basDt": "20261221", "clpr": "5290.34"},
                            {"idxNm": "코스피", "basDt": "20261222", "clpr": "5173.41"},
                            {"idxNm": "코스피 200", "basDt": "20261222", "clpr": "700.00"},
                        ]
                    }
                },
            }
        }
        fake_session = mock.Mock()
        fake_session.get.return_value = fake_resp
        with mock.patch.dict("os.environ", {"DATA_GO_KR_SERVICE_KEY": "test-key"}):
            df = rs.fetch_portal_index_closes("^KS11", now=kst(12, 23, 13, 30), session=fake_session)
        self.assertEqual([str(ts.date()) for ts in df.index], ["2026-12-21", "2026-12-22"])
        self.assertAlmostEqual(float(df["Close"].iloc[-1]), 5173.41)




class RiskScoreContinuousAndSummaryTests(unittest.TestCase):
    def test_vix_scoring_is_continuous_without_step_cliff(self):
        s_low = rs.score_vix(24.9)
        s_high = rs.score_vix(25.1)
        self.assertLessEqual(abs(s_high - s_low), 2)
        self.assertGreater(rs.score_vix(35.0), rs.score_vix(25.0))
        self.assertGreater(rs.score_vix(25.0), rs.score_vix(15.0))

    def test_hy_and_yield_curve_scoring_are_monotonic(self):
        self.assertLess(rs.score_hy_spread(3.0), rs.score_hy_spread(5.0))
        self.assertLess(rs.score_hy_spread(5.0), rs.score_hy_spread(8.0))
        self.assertGreater(rs.score_yield_curve(-0.5), rs.score_yield_curve(0.0))
        self.assertGreater(rs.score_yield_curve(0.0), rs.score_yield_curve(0.8))

    def test_kospi_drawdown_uses_60_trading_day_peak(self):
        dates = pd.bdate_range("2026-07-01", periods=65, tz="Asia/Seoul")
        closes = [3000.0] + [2640.0] * 64  # 60일 이전 고점 제외, 60일 내 고점 기준 확인
        closes[5] = 3000.0  # 최근 60거래일 안에 고점 3000 배치
        hist = pd.DataFrame({"Close": closes}, index=dates)
        with mock.patch.object(rs, "_closed_history_with_portal_fallback", return_value=(hist, False)) as m_hist:
            res = rs.score_kospi_drawdown(now=datetime(2026, 10, 5, 16, 0, tzinfo=rs.KST))
        self.assertEqual(m_hist.call_args.kwargs.get("period"), "4mo")
        self.assertEqual(res["window_days"], 60)
        self.assertAlmostEqual(res["value"], -12.0, places=1)
        self.assertGreaterEqual(res["score"], 75)

    def test_ciss_synergy_bonus_applies_on_simultaneous_high_stress(self):
        comps_two = {
            "vix": component(32.0, 80),
            "high_yield_spread": component(7.0, 85),
            "yield_curve_10y2y": component(0.5, 25),
            "kospi_drawdown_pct": component(-3.0, 25),
        }
        res_two = build_risk_result(comps_two)
        self.assertEqual(res_two["high_stress_count"], 2)
        self.assertEqual(res_two["synergy_bonus"], 5)
        self.assertEqual(res_two["composite_score"], res_two["base_composite_score"] + 5)

        comps_three = dict(comps_two)
        comps_three["kospi_drawdown_pct"] = component(-13.0, 82)
        res_three = build_risk_result(comps_three)
        self.assertEqual(res_three["high_stress_count"], 3)
        self.assertEqual(res_three["synergy_bonus"], 10)
        self.assertEqual(res_three["composite_score"], min(100, res_three["base_composite_score"] + 10))

    def test_intuitive_summary_fields_are_populated(self):
        comps = {
            "vix": component(27.4, 61),
            "high_yield_spread": component(4.2, 31),
            "yield_curve_10y2y": component(0.4, 34),
            "kospi_drawdown_pct": component(-11.2, 76),
        }
        res = build_risk_result(comps)
        self.assertIn(res["level"], res["level_badge"])
        self.assertTrue(res["summary_text"].startswith(res["level_badge"]))
        self.assertEqual(len(res["top_drivers"]), 2)
        self.assertEqual(res["top_drivers"][0]["key"], "kospi_drawdown_pct")
        self.assertTrue(len(res["action_guide"]) > 5)


if __name__ == "__main__":
    unittest.main()
