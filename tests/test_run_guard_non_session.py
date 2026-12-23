"""F108(350차): 비거래일(주말·KRX_HOLIDAYS)에는 Daily를 실행하지 않는다. W11 B'는 거래일에만 적용한다."""
import os
import sys
import unittest
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "ci"))
import run_guard as g  # noqa: E402

CAL = g.Cal(frozenset({date(2026, 12, 25), date(2026, 12, 31), date(2027, 1, 1)}))


def at(s):
    return datetime.fromisoformat(s + "+09:00")


def files(day, kospi=None, status="success_with_warnings"):
    return {"data/daily_data_pipeline.json": {"target_market_date": day, "status": status,
                                              "data_dates": {"etf_master": day, "etf_discovery": day}},
            "data/risk_score.json": {"market_data_as_of": kospi or day}}


def reader(fs):
    return lambda path: fs[path]


def broken(path):
    raise OSError("읽기 실패")


class DailyNonSessionF108Test(unittest.TestCase):
    def test_saturday_skips_daily(self):
        # 12-19(토) 10:14 tick run이 확정 전 12-18 값을 저장한 사례(F102)
        run, why = g.d_daily(at("2026-12-19T10:14"), CAL, reader(files("2026-12-17")))
        self.assertFalse(run)
        self.assertIn("F108", why)

    def test_holiday_skips_daily(self):
        for now in ("2026-12-25T08:11", "2026-12-25T09:37"):
            run, _ = g.d_daily(at(now), CAL, reader(files("2026-12-23")))
            self.assertFalse(run, now)

    def test_year_end_non_sessions_skip_daily(self):
        for now in ("2026-12-26T10:00", "2026-12-27T10:00", "2026-12-31T09:37", "2027-01-01T09:37"):
            run, _ = g.d_daily(at(now), CAL, reader(files("2026-12-22", kospi="2026-12-21")))
            self.assertFalse(run, now)

    def test_session_days_still_run(self):
        self.assertTrue(g.d_daily(at("2026-12-24T10:00"), CAL, reader(files("2026-12-22")))[0])
        # W11 B(362차): 12-28(월) 자료 12-24, KOSPI 12-23이면 Daily는 건너뛰고 risk_score만 실행
        self.assertFalse(g.d_daily(at("2026-12-28T10:00"), CAL, reader(files("2026-12-24", kospi="2026-12-23")))[0])
        self.assertTrue(g.d_risk_score(at("2026-12-28T10:00"), CAL, reader(files("2026-12-24", kospi="2026-12-23")))[0])
        self.assertFalse(g.d_risk_score(at("2026-12-28T10:00"), CAL, reader(files("2026-12-24")))[0])
        self.assertFalse(g.d_risk_score(at("2026-12-25T10:00"), CAL, reader(files("2026-12-24", kospi="2026-12-23")))[0])

    def test_evaluate_schedule_skips_but_dispatch_runs(self):
        fs = reader(files("2026-12-23"))
        self.assertFalse(g.evaluate("daily", "schedule", at("2026-12-25T09:37"), CAL, fs)[0])
        self.assertTrue(g.evaluate("daily", "workflow_dispatch", at("2026-12-25T09:37"), None, fs)[0])

    def test_non_session_skips_before_reading_files(self):
        # 비거래일에는 파일을 읽기 전에 건너뛰어, 읽기 실패가 '판단 불가라 실행'으로 이어지지 않는다
        self.assertFalse(g.evaluate("daily", "schedule", at("2026-12-25T08:11"), CAL, broken)[0])
        self.assertTrue(g.evaluate("daily", "schedule", at("2026-12-24T08:11"), CAL, broken)[0])


if __name__ == "__main__":
    unittest.main()