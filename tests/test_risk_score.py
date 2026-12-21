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


if __name__ == "__main__":
    unittest.main()
