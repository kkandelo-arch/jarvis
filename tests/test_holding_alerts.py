import re
import unittest
from datetime import datetime, timezone

import holding_alerts as h

EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def make(ticker, name=None, date="2026-04-20", action="매수 검토", holding_action="보유 유지", score=72.0, mom=5.2, flow=42.5, **extra):
    row = {
        "ticker": ticker,
        "name": name or f"ETF {ticker}",
        "judgment_date": date,
        "action": action,
        "holding_action": holding_action,
        "score": score,
        "reason": "기본 사유",
        "holding_reason": f"{holding_action} 사유",
        "components": {"momentum_20d_pct": mom, "fund_flow_20d_eok": flow},
    }
    row.update(extra)
    return row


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
        new_state, results, warnings = h.run(doc, ["A", "B"], {}, FakeSend(), datetime(2026, 4, 20, tzinfo=timezone.utc))
        self.assertEqual(len(results), 2)
        self.assertEqual(warnings, [])
        self.assertEqual(set(new_state["by_ticker"]), {"A", "B"})

    def test_same_judgment_date_is_not_resent(self):
        doc = {"actions": [make("A", date="2026-04-20")]}
        state = {"by_ticker": {"A": {"judgment_date": "2026-04-20", "holding_action": "보유 유지"}}}
        alerts, _ = h.build_alerts(doc, ["A"], state)
        self.assertEqual(alerts, [])

    def test_changed_action_is_marked_in_title_and_body(self):
        doc = {"actions": [make("A", date="2026-04-21", holding_action="매도 검토")]}
        state = {"by_ticker": {"A": {"judgment_date": "2026-04-20", "holding_action": "보유 유지"}}}
        alerts, _ = h.build_alerts(doc, ["A"], state)
        self.assertEqual(len(alerts), 1)
        self.assertIn("[매도 검토로 변경]", alerts[0]["title"])
        self.assertIn("판정 변경: 보유 유지 -> 매도 검토", alerts[0]["body"])
        self.assertIsNone(EMOJI_RE.search(alerts[0]["title"]))
        self.assertIsNone(EMOJI_RE.search(alerts[0]["body"]))

    def test_same_action_next_day_has_no_change_mark(self):
        doc = {"actions": [make("A", date="2026-04-21", holding_action="보유 유지")]}
        state = {"by_ticker": {"A": {"judgment_date": "2026-04-20", "holding_action": "보유 유지"}}}
        alerts, _ = h.build_alerts(doc, ["A"], state)
        self.assertEqual(len(alerts), 1)
        self.assertNotIn("변경", alerts[0]["title"])
        self.assertNotIn("판정 변경", alerts[0]["body"])

    def test_missing_ticker_is_warning(self):
        alerts, warnings = h.build_alerts({"actions": [make("A")]}, ["A", "Z"], {})
        self.assertEqual(len(alerts), 1)
        self.assertEqual(len(warnings), 1)
        self.assertIn("Z", warnings[0])

    def test_replacement_candidates_rule_and_plain_format(self):
        actions = [
            make("A", holding_action="매도 검토", action="제외 권장", score=30),
            make("H", holding_action="보유 유지", action="매수 검토", score=99),
            make("B", action="매수 검토", score=80),
            make("C", action="매수 검토", score=88),
            make("D", action="관망", score=95),
            make("E", action="매수 검토", score=None),
            make("F", action="소액 분할 매수", score=85),
            make("G", action="소액 분할 매수", score=70),
        ]
        picked = [c["ticker"] for c in h.replacement_candidates(actions, ["A", "H"])]
        self.assertEqual(picked, ["C", "B", "F"])
        alerts, _ = h.build_alerts({"actions": actions}, ["A", "H"], {})
        body = next(a["body"] for a in alerts if a["ticker"] == "A")
        self.assertIn("갈아탈 후보: 1) ETF C(88점)", body)
        self.assertNotIn("W14", body)
        self.assertIsNone(EMOJI_RE.search(body))
        self.assertLess(body.index("ETF C"), body.index("ETF B"))

    def test_replacement_candidates_deduplicate_same_underlying_exposure(self):
        actions = [
            make("A", name="KODEX 2차전지산업", holding_action="매도 검토", action="제외 권장", score=30),
            make("B1", name="KODEX 미국S&P500TR", action="매수 검토", score=90),
            make("B2", name="TIGER 미국S&P500", action="매수 검토", score=89),
            make("B3", name="ACE 미국S&P500(H)", action="매수 검토", score=88),
            make("C1", name="KODEX 은행", action="매수 검토", score=85),
            make("D1", name="ACE KRX금현물", action="매수 검토", score=82),
        ]
        picked = [c["ticker"] for c in h.replacement_candidates(actions, ["A"])]
        self.assertEqual(picked, ["B1", "C1", "D1"])

    def test_nav_warning_is_shown_when_overpriced(self):
        doc = {"actions": [make("A", holding_action="비중 확대 검토", nav_price_notice="NAV 프리미엄 1.50% · 추가 매수 가격 주의")]}
        alerts, _ = h.build_alerts(doc, ["A"], {})
        self.assertIn("실제가치(NAV)보다 비쌉니다", alerts[0]["body"])

    def test_no_candidates_for_keep_or_add(self):
        actions = [make("A", holding_action="비중 확대 검토"), make("B", score=99)]
        alerts, _ = h.build_alerts({"actions": actions}, ["A"], {})
        self.assertNotIn("갈아탈 후보", alerts[0]["body"])

    def test_failed_send_keeps_state_for_retry(self):
        doc = {"actions": [make("A")]}
        state, results, _ = h.run(doc, ["A"], {}, FakeSend(ok=False))
        self.assertEqual(state["by_ticker"], {})
        self.assertFalse(results[0][1])

    def test_missing_metrics_are_listed(self):
        doc = {"actions": [make("A", score=None, mom=None, flow=None)]}
        alerts, _ = h.build_alerts(doc, ["A"], {})
        self.assertIn("빠진 자료: 종합점수, 최근 1개월 수익률, 자금 흐름", alerts[0]["body"])


if __name__ == "__main__":
    unittest.main()
