import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import holding_alerts as h  # noqa: E402


def make(ticker, action="매수 검토", score=80, mom=1.0, flow=1.0, holding_action="보유 유지", date="2026-12-21", cov=100):
    metrics = {
        "momentum_20d": {"value": mom},
        "opportunity_score": {"value": score, "coverage_pct": cov},
        "band_252d_position": {"value": 50.0},
        "momentum_60d_alternative": {"value": 1.0},
        "trend_score_input": {"value": 1.0},
    }
    return {"ticker": ticker, "name": f"ETF {ticker}", "action": action, "score": score,
            "fund_flow_net_eok": flow, "holding_action": holding_action, "holding_reason": "사유",
            "judgment_target_date": date, "coverage_pct": cov, "judgment_evidence": {"metrics": metrics}}


class FakeSend:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def __call__(self, title, body, url=None, icon=None):
        self.calls.append((title, body))
        return self.ok


class HoldingAlertTests(unittest.TestCase):
    def test_only_tickers_are_read_from_holdings(self):
        a = [{"ticker": "A", "quantity": 10, "avg_price": 1000, "purchase_date": "2026-01-02", "name": "x"}]
        b = [{"ticker": "A", "quantity": 999, "avg_price": 5, "purchase_date": "2025-05-05", "name": "y"}]
        self.assertEqual(h.held_tickers(a), ["A"])
        doc = {"actions": [make("A", holding_action="비중 축소 검토"), make("B")]}
        self.assertEqual(h.build_alerts(doc, h.held_tickers(a), {}), h.build_alerts(doc, h.held_tickers(b), {}))

    def test_one_alert_per_holding_including_keep(self):
        doc = {"actions": [make("A", holding_action="보유 유지"), make("B", holding_action="비중 확대 검토")]}
        new_state, results, _ = h.run(doc, ["A", "B"], {}, FakeSend())
        self.assertEqual(len(results), 2)
        self.assertNotIn("변경", results[0][0]["title"])
        self.assertEqual(new_state["by_ticker"]["A"]["judgment_date"], "2026-12-21")

    def test_same_judgment_date_is_not_resent(self):
        doc = {"actions": [make("A")]}
        state, _, _ = h.run(doc, ["A"], {}, FakeSend())
        send = FakeSend()
        h.run(doc, ["A"], state, send)
        self.assertEqual(send.calls, [])

    def test_changed_action_is_marked_in_title(self):
        state = {"by_ticker": {"A": {"judgment_date": "2026-12-18", "holding_action": "보유 유지"}}}
        doc = {"actions": [make("A", holding_action="비중 축소 검토")]}
        alerts, _ = h.build_alerts(doc, ["A"], state)
        self.assertIn("(변경: 보유 유지 → 비중 축소 검토)", alerts[0]["title"])

    def test_same_action_next_day_has_no_change_mark(self):
        state = {"by_ticker": {"A": {"judgment_date": "2026-12-18", "holding_action": "보유 유지"}}}
        alerts, _ = h.build_alerts({"actions": [make("A")]}, ["A"], state)
        self.assertEqual(len(alerts), 1)
        self.assertNotIn("변경", alerts[0]["title"])

    def test_replacement_candidates_rule(self):
        actions = [
            make("A", holding_action="비중 축소 검토"),
            make("H", action="매수 검토", score=99),
            make("B", action="매수 검토", score=90, mom=5.0),
            make("C", action="분할 매수 검토", score=90, mom=10.0),
            make("D", action="매수 검토", score=95, cov=80),
            make("E", action="매수 대기", score=99),
            make("F", action="매수 검토", score=80),
            make("G", action="매수 검토", score=70),
        ]
        picked = [c["ticker"] for c in h.replacement_candidates(actions, ["A", "H"])]
        self.assertEqual(picked, ["C", "B", "F"])
        alerts, _ = h.build_alerts({"actions": actions}, ["A", "H"], {})
        body = next(a["body"] for a in alerts if a["ticker"] == "A")
        self.assertIn("대체 후보(W14 승인 전 현 규칙): ① ETF C", body)
        self.assertLess(body.index("ETF C"), body.index("ETF B"))

    def test_no_candidates_for_keep_or_add(self):
        actions = [make("A", holding_action="비중 확대 검토"), make("B", score=99)]
        alerts, _ = h.build_alerts({"actions": actions}, ["A"], {})
        self.assertNotIn("대체 후보", alerts[0]["body"])

    def test_failed_send_keeps_state_for_retry(self):
        doc = {"actions": [make("A")]}
        state, results, _ = h.run(doc, ["A"], {}, FakeSend(ok=False))
        self.assertEqual(state["by_ticker"], {})
        self.assertFalse(results[0][1])

    def test_missing_metrics_are_listed(self):
        item = make("A")
        item["judgment_evidence"]["metrics"]["band_252d_position"] = {"value": None}
        alerts, _ = h.build_alerts({"actions": [item]}, ["A"], {})
        self.assertIn("⚠️ 자료 없음: 52주 위치", alerts[0]["body"])

    def test_missing_ticker_is_warning(self):
        alerts, warnings = h.build_alerts({"actions": []}, ["Z"], {})
        self.assertEqual(alerts, [])
        self.assertEqual(len(warnings), 1)


if __name__ == "__main__":
    unittest.main()