"""S7+(362차) 안정성 보강 단위 시험: tick 회로차단(B48) + ops_alerts 증상 기반 운영 알림(F111)."""
import os
import sys
import unittest
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "ci"))

import ops_alerts as oa  # noqa: E402
import run_guard as g  # noqa: E402
import tick as t  # noqa: E402


def at(s):
    return datetime.fromisoformat(s + "+09:00")


def run_item(created, event="workflow_dispatch", status="completed", conclusion="success"):
    return {"createdAt": created, "event": event, "status": status, "conclusion": conclusion}


class FakeSend:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def __call__(self, title, body, url=None, icon=None):
        self.calls.append((title, body))
        return self.ok


class TickCircuitBreakerTests(unittest.TestCase):
    def test_consecutive_failures_trip_circuit_breaker(self):
        pol = t.POLICY["daily"]
        runs = [
            run_item("2026-12-22T23:00:00Z", conclusion="failure"),  # 08:00 KST
            run_item("2026-12-23T00:05:00Z", conclusion="failure"),  # 09:05 KST
        ]
        go, why = t.plan(at("2026-12-23T10:30"), True, runs, pol)
        self.assertFalse(go)
        self.assertIn("회로차단", why)

    def test_no_progress_limit_stops_fruitless_retries(self):
        pol = t.POLICY["daily"]
        runs = [
            run_item("2026-12-22T23:00:00Z", conclusion="success"),
            run_item("2026-12-23T00:10:00Z", conclusion="success"),
        ]
        go, why = t.plan(at("2026-12-23T11:30"), True, runs, pol, no_progress_limit=2)
        self.assertFalse(go)
        self.assertIn("무효 재실행 차단", why)

    def test_risk_score_policy_allows_morning_then_afternoon_portal_retry(self):
        pol = t.POLICY["risk_score"]
        morning_run = [run_item("2026-12-22T23:40:00Z", conclusion="success")]  # 08:40 KST
        # 오전(13시 전)에는 no_progress_limit=1로 헛실행 차단
        go_am, _ = t.plan(at("2026-12-23T10:30"), True, morning_run, pol, no_progress_limit=1)
        self.assertFalse(go_am)
        # 오후 13:30(포털 공개 뒤)에는 no_progress_limit=2로 2차 복구 허용
        go_pm, _ = t.plan(at("2026-12-23T13:30"), True, morning_run, pol, no_progress_limit=2)
        self.assertTrue(go_pm)


class OpsAlertsTests(unittest.TestCase):
    def test_daily_failure_sends_once_per_day(self):
        doc = {"status": "failed", "current_step": "시장 위험지표 수집", "target_market_date": "2026-12-22", "error": "timeout"}
        alerts = oa.build_daily_failure_alerts(doc, "failure", {}, now=at("2026-12-23T09:40"))
        self.assertEqual(len(alerts), 1)
        send = FakeSend()
        state, results = oa.run_alerts(alerts, {}, send, now=at("2026-12-23T09:40"))
        self.assertEqual(len(send.calls), 1)
        self.assertTrue(results[0][1])
        # 같은 날 같은 서명은 재발송 안 함
        again = oa.build_daily_failure_alerts(doc, "failure", state, now=at("2026-12-23T10:40"))
        self.assertEqual(again, [])

    def test_daily_success_sends_no_alert(self):
        doc = {"status": "success_with_warnings", "target_market_date": "2026-12-22"}
        self.assertEqual(oa.build_daily_failure_alerts(doc, "success", {}, now=at("2026-12-23T09:40")), [])

    def test_health_alerts_ignore_transient_delay_and_before_publish(self):
        health = {
            "expected_trading_day": "2026-12-22",
            "any_stale": True,
            "holiday_list_warning": False,
            "checks": [
                {"file": "data/risk_score.json", "data_as_of": "2026-12-21", "status": "오래됨"},
                {"file": "data/etf_discovery.json", "data_as_of": "2026-12-21", "status": "지연(마감 거래일 미반영)"},
            ],
        }
        # 공개 시각(11시) 전에는 알리지 않음
        self.assertEqual(oa.build_health_alerts(health, {}, now=at("2026-12-23T10:30")), [])
        # 공개 시각(11시) 이후에는 '오래됨'만 알리고 '지연'은 제외
        alerts = oa.build_health_alerts(health, {}, now=at("2026-12-23T11:10"))
        self.assertEqual(len(alerts), 1)
        self.assertIn("risk_score.json", alerts[0]["body"])
        self.assertNotIn("etf_discovery.json", alerts[0]["body"])

    def test_holiday_warning_respects_7day_cooldown(self):
        health = {"expected_trading_day": "2027-01-11", "any_stale": False, "holiday_list_warning": True, "holiday_list_until": "2027-02-09", "checks": []}
        alerts1 = oa.build_health_alerts(health, {}, now=at("2027-01-11T11:10"))
        self.assertEqual(len(alerts1), 1)
        state, _ = oa.run_alerts(alerts1, {}, FakeSend(), now=at("2027-01-11T11:10"))
        # 3일 뒤에는 쿨다운으로 미발송
        self.assertEqual(oa.build_health_alerts(health, state, now=at("2027-01-14T11:10")), [])
        # 7일 뒤에는 재발송
        self.assertEqual(len(oa.build_health_alerts(health, state, now=at("2027-01-18T11:10"))), 1)

    def test_failed_send_preserves_state_for_retry(self):
        doc = {"status": "failed", "current_step": "수집", "error": "err"}
        alerts = oa.build_daily_failure_alerts(doc, "failure", {}, now=at("2026-12-23T09:40"))
        state, results = oa.run_alerts(alerts, {}, FakeSend(ok=False), now=at("2026-12-23T09:40"))
        self.assertFalse(results[0][1])
        self.assertEqual(state["by_key"], {})


if __name__ == "__main__":
    unittest.main()
