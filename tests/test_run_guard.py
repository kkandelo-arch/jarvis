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


def reader(files):
    return lambda path: files[path]


def ev(wf, now, files, event="schedule"):
    return g.evaluate(wf, event, at(now), CAL, reader(files))[0]


class GuardTest(unittest.TestCase):
    def test_holidays_from_system_health(self):
        self.assertIn(date(2026, 12, 31), g.load_holidays(os.path.join(HERE, "..", "system_health.py")))

    def test_expected_day(self):
        self.assertEqual(CAL.expected_day(at("2026-12-16T04:41")), date(2026, 12, 14))
        self.assertEqual(CAL.expected_day(at("2026-12-16T11:30")), date(2026, 12, 15))
        self.assertEqual(CAL.expected_day(at("2026-12-19T10:00")), date(2026, 12, 17))
        self.assertEqual(CAL.expected_day(at("2027-01-04T12:00")), date(2026, 12, 30))

    def test_non_schedule_always_runs(self):
        for event in ("push", "workflow_dispatch", ""):
            self.assertTrue(ev("daily", "2026-12-16T04:41", {}, event))

    def test_last_closed(self):
        self.assertEqual(CAL.last_closed(at("2026-12-17T09:30"), g.CLOSE_DONE), date(2026, 12, 16))
        self.assertEqual(CAL.last_closed(at("2026-12-16T15:39"), g.CLOSE_DONE), date(2026, 12, 15))
        self.assertEqual(CAL.last_closed(at("2026-12-16T15:40"), g.CLOSE_DONE), date(2026, 12, 16))
        self.assertEqual(CAL.last_closed(at("2026-12-19T10:00"), g.CLOSE_DONE), date(2026, 12, 18))
        self.assertEqual(CAL.last_closed(at("2026-12-28T09:30"), g.CLOSE_DONE), date(2026, 12, 24))

    def test_daily(self):
        def f(day, status="success_with_warnings", kospi="same"):
            return {"data/daily_data_pipeline.json": {"target_market_date": day, "status": status,
                                                      "data_dates": {"etf_master": day, "etf_discovery": day}},
                    "data/risk_score.json": {"market_data_as_of": day if kospi == "same" else kospi}}
        # E32: 09:30 정시 run은 직전 거래일 자료를 받아야 하므로 실행
        self.assertTrue(ev("daily", "2026-12-17T09:30", f("2026-12-15")))
        self.assertFalse(ev("daily", "2026-12-17T09:30", f("2026-12-16")))
        # 12-16 10:08처럼 자료를 이미 받은 뒤에는 같은 기준일 재처리를 건너뜀
        self.assertFalse(ev("daily", "2026-12-16T10:30", f("2026-12-15")))
        self.assertTrue(ev("daily", "2026-12-16T04:41", f("2026-12-14")))
        self.assertTrue(ev("daily", "2026-12-16T16:00", f("2026-12-15")))
        self.assertFalse(ev("daily", "2026-12-19T10:00", f("2026-12-18")))
        self.assertFalse(ev("daily", "2026-12-28T09:30", f("2026-12-24")))
        self.assertTrue(ev("daily", "2026-12-17T09:30", f("2026-12-16", "failed")))
        # W11 B(362차, F90·F110): Daily 기준일이 최신이면 KOSPI 지연만으로 무거운 Daily를 재실행하지 않고 risk_score로 분리
        self.assertFalse(ev("daily", "2026-12-22T09:15", f("2026-12-21", kospi="2026-12-18")))
        self.assertFalse(ev("daily", "2026-12-22T09:15", f("2026-12-21")))
        # risk_score 가드가 KOSPI 지연·결측을 전담 판단한다
        self.assertTrue(ev("risk_score", "2026-12-22T09:15", f("2026-12-21", kospi="2026-12-18")))
        self.assertFalse(ev("risk_score", "2026-12-22T09:15", f("2026-12-21")))
        self.assertTrue(ev("risk_score", "2026-12-22T09:15", f("2026-12-21", kospi=None)))
        no_risk = f("2026-12-21")
        del no_risk["data/risk_score.json"]
        self.assertTrue(ev("risk_score", "2026-12-22T09:15", no_risk))
        # F108(350차): 비거래일(12-19 토)에는 daily·risk_score 모두 실행하지 않는다
        self.assertFalse(ev("daily", "2026-12-19T10:00", f("2026-12-18", kospi="2026-12-17")))
        self.assertFalse(ev("risk_score", "2026-12-19T10:00", f("2026-12-18", kospi="2026-12-17")))
        # W11 B 거래일 사례: 12-21(월) 10:00 자료 12-18, KOSPI 12-17이면 risk_score만 실행
        self.assertFalse(ev("daily", "2026-12-21T10:00", f("2026-12-18", kospi="2026-12-17")))
        self.assertTrue(ev("risk_score", "2026-12-21T10:00", f("2026-12-18", kospi="2026-12-17")))

    def test_unreadable_or_missing_key_runs(self):
        self.assertTrue(ev("daily", "2026-12-16T04:41", {}))
        self.assertTrue(ev("daily", "2026-12-16T04:41", {"data/daily_data_pipeline.json": {"status": "success"}}))
        self.assertTrue(ev("unknown", "2026-12-16T04:41", {}))

    def test_stock_master(self):
        def f(day):
            return {"data/krx_stock_master.json": {"date_used": day}}
        self.assertTrue(ev("stock_master", "2026-12-16T04:41", f("20261214")))
        self.assertFalse(ev("stock_master", "2026-12-16T11:30", f("20261215")))
        self.assertTrue(ev("stock_master", "2026-12-16T15:50", f("20261215")))
        self.assertFalse(ev("stock_master", "2026-12-17T09:00", f("20261216")))

    def test_etfro(self):
        f = {"data/etfro_holdings.json": {"generated_at": "2026-12-15T04:55:00+00:00"}}
        self.assertFalse(ev("etfro", "2026-12-15T15:00", f))
        self.assertTrue(ev("etfro", "2026-12-16T09:17", f))

    def test_etf_ranking(self):
        partial = {"data/etf_ranking.json": {"data_as_of": "2026-12-15", "timestamp": "2026-12-15T02:55:00+00:00"}}
        done = {"data/etf_ranking.json": {"data_as_of": "2026-12-15", "timestamp": "2026-12-15T07:00:00+00:00"}}
        self.assertFalse(ev("etf_ranking", "2026-12-16T09:17", partial))
        self.assertTrue(ev("etf_ranking", "2026-12-16T08:00", partial))
        self.assertFalse(ev("etf_ranking", "2026-12-16T08:00", done))

    def test_risk_monitor(self):
        f = {"data/risk_alerts.json": {"timestamp": "2026-12-15T18:11:00+00:00"}}
        self.assertTrue(ev("risk_monitor", "2026-12-16T10:00", f))
        self.assertFalse(ev("risk_monitor", "2026-12-16T08:00", f))
        self.assertTrue(ev("risk_monitor", "2026-12-16T16:00", f))

    def test_backtest_and_dart(self):
        b = {"data/backtest_result.json": {"timestamp": "2026-12-13T20:05:00+00:00"}}
        self.assertFalse(ev("backtest", "2026-12-16T10:00", b))
        self.assertTrue(ev("backtest", "2026-12-21T05:00", b))
        d = {"data/dart_corp_map.json": {"timestamp": "2026-12-02T22:00:00+00:00"}}
        self.assertFalse(ev("dart_corp_map", "2026-12-20T10:00", d))
        self.assertTrue(ev("dart_corp_map", "2027-01-02T05:00", d))


if __name__ == "__main__":
    unittest.main()
