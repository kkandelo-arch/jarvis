import unittest
from datetime import date, datetime, timedelta

import daily_data_pipeline as dp
import system_health as sh

SESSIONS = [date(2026, 12, d) for d in (14, 15, 16, 17, 18, 21, 22, 23, 24)]


def at(month, day, hour, minute):
    return datetime(2026, month, day, hour, minute, tzinfo=sh.KST)


class TestLastClosedTradingDay(unittest.TestCase):
    def test_same_cases_as_run_guard_last_closed(self):
        # tests/test_run_guard.py test_last_closed와 같은 경우 (E32 기준 통일)
        cases = [
            (at(12, 17, 9, 30), date(2026, 12, 16)),
            (at(12, 16, 15, 39), date(2026, 12, 15)),
            (at(12, 16, 15, 40), date(2026, 12, 16)),
            (at(12, 19, 10, 0), date(2026, 12, 18)),
            (at(12, 28, 9, 30), date(2026, 12, 24)),
        ]
        for now, expected in cases:
            with self.subTest(now=now):
                self.assertEqual(sh.last_closed_trading_day_for(now, SESSIONS), expected)

    def test_saturday_gap_between_publish_rule_and_close_rule(self):
        # 12-19(토) 10:16: 공개 기준 기대일 12-17, 마감 기준 12-18 (271차 진단)
        now = at(12, 19, 10, 16)
        self.assertEqual(sh.expected_trading_day_for(now, SESSIONS), date(2026, 12, 17))
        self.assertEqual(sh.last_closed_trading_day_for(now, SESSIONS), date(2026, 12, 18))


class TestRiskScoreFreshness(unittest.TestCase):
    def test_missing_last_closed_session_is_lag(self):
        status = sh.evaluate_risk_score_freshness("2026-12-17", date(2026, 12, 17), date(2026, 12, 18))
        self.assertEqual(status, sh.RISK_SCORE_LAG_STATUS)

    def test_lag_does_not_request_rerun(self):
        s = sh.RISK_SCORE_LAG_STATUS
        self.assertNotIn(s, ("오래됨", "파일없음"))
        self.assertFalse(s.startswith("확인불가"))

    def test_other_cases_unchanged(self):
        f = sh.evaluate_risk_score_freshness
        self.assertEqual(f("2026-12-18", date(2026, 12, 17), date(2026, 12, 18)), "정상")
        self.assertEqual(f("2026-12-16", date(2026, 12, 17), date(2026, 12, 18)), "오래됨")
        self.assertEqual(f("2026-12-17", date(2026, 12, 17), None), "정상")
        self.assertEqual(f(None, date(2026, 12, 17), date(2026, 12, 18)), "확인불가(시장 기준일 없음)")

    def test_morning_file_is_normal_in_evening(self):
        # 09:37에 만든 파일의 마감 기준은 전날이라 저녁 자가검증에서 지연으로 보지 않는다
        made = sh.last_closed_trading_day_for(at(12, 18, 9, 37), SESSIONS)
        self.assertEqual(made, date(2026, 12, 17))
        self.assertEqual(sh.evaluate_risk_score_freshness("2026-12-17", date(2026, 12, 17), made), "정상")


class TestRiskScoreIntradayValue(unittest.TestCase):
    """W13: 기준일이 생성 시점의 마감 거래일보다 뒤이면 장중 값이다 (F72)."""

    def test_value_after_last_closed_is_not_normal(self):
        # 12-21 10:38 생성(마감 거래일 12-18)에 기준일 12-21
        status = sh.evaluate_risk_score_freshness("2026-12-21", date(2026, 12, 17), date(2026, 12, 18))
        self.assertEqual(status, sh.RISK_SCORE_INTRADAY_STATUS)

    def test_intraday_value_warns_without_rerun(self):
        status = sh.RISK_SCORE_INTRADAY_STATUS
        self.assertFalse(status.startswith("정상"))
        self.assertFalse(status.startswith("확인불가"))
        self.assertNotIn(status, ("오래됨", "파일없음"))
        self.assertNotIn("확인 필요", status)

    def test_closed_value_stays_normal(self):
        self.assertEqual(sh.evaluate_risk_score_freshness("2026-12-18", date(2026, 12, 17), date(2026, 12, 18)), "정상")

    def test_close_done_same_in_three_places(self):
        import os
        import pathlib
        import re
        import sys

        root = pathlib.Path(__file__).resolve().parent.parent
        found = re.search(r"^CLOSE_DONE_HM_KST = \((\d+), (\d+)\)", (root / "risk_score.py").read_text(encoding="utf-8"), re.M)
        self.assertIsNotNone(found)
        self.assertEqual((int(found.group(1)), int(found.group(2))), sh.CLOSE_DONE_HM_KST)
        sys.path.insert(0, os.path.join(str(root), "ci"))
        import run_guard

        self.assertEqual((run_guard.CLOSE_DONE.hour, run_guard.CLOSE_DONE.minute), sh.CLOSE_DONE_HM_KST)


class TestChecksAndHolidays(unittest.TestCase):
    def test_portfolio_snapshot_not_checked(self):
        self.assertNotIn("data/portfolio_snapshot.json", [c["file"] for c in sh.CHECKS])

    def test_holiday_list_warning_30_days_before_last_holiday(self):
        last = max(sh.KRX_HOLIDAYS)
        self.assertFalse(sh.holiday_list_warning(last - timedelta(days=31)))
        self.assertTrue(sh.holiday_list_warning(last - timedelta(days=30)))


class TestDailyHealthWarnings(unittest.TestCase):
    def test_only_actionable_statuses_warn(self):
        health = {"checks": [
            {"file": "a", "status": "정상"},
            {"file": "b", "status": "정상(직전 거래일 기준, 오늘 장마감 전)"},
            {"file": "c", "status": "분석 유니버스 확인 필요"},
            {"file": "d", "status": "유니버스 미확정"},
            {"file": "e", "status": sh.RISK_SCORE_LAG_STATUS},
            {"file": "f", "status": "오래됨"},
            {"file": "g", "status": "확인 불가"},
        ]}
        self.assertEqual(dp._health_stale_files(health), ["e", "f", "g"])

    def test_holiday_warning_message(self):
        self.assertIsNone(dp._health_holiday_warning({"holiday_list_warning": False}))
        msg = dp._health_holiday_warning({"holiday_list_warning": True, "holiday_list_until": "2027-02-09"})
        self.assertIn("2027-02-09", msg)


if __name__ == "__main__":
    unittest.main()
