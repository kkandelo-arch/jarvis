import unittest

from refresh_priority_etf_holdings import build_priority_queue, _cache_ttl, _optional_float, _retry_after_hours, _within_retry_cooldown


class PriorityHoldingsQueueTests(unittest.TestCase):
    def test_portfolio_precedes_buy_review_and_buy_wait(self):
        actions = {
            "portfolio": {"items": [{"ticker": "000001", "name": "Held"}]},
            "actions": [
                {"ticker": "000004", "name": "Wait", "action": "진입 보류", "score": 99},
                {"ticker": "000003", "name": "Buy lower", "action": "매수 검토", "score": 70},
                {"ticker": "000002", "name": "Buy higher", "action": "매수 검토", "score": 90},
            ],
        }
        master = {"etfs": [{"ticker": "000001", "brand": "TIGER"}]}
        queue = build_priority_queue(actions, master)
        self.assertEqual([x["ticker"] for x in queue], ["000001", "000002", "000003", "000004"])
        self.assertEqual(queue[0]["priority"], "보유")
        self.assertEqual(queue[0]["brand"], "TIGER")

    def test_duplicate_portfolio_and_action_ticker_is_only_queued_once(self):
        actions = {
            "portfolio": {"items": [{"ticker": "000001", "name": "Held"}]},
            "actions": [{"ticker": "000001", "name": "Held", "action": "매수 검토", "score": 90}],
        }
        self.assertEqual(len(build_priority_queue(actions, {"etfs": []})), 1)

    def test_cache_ttl_is_shorter_for_holdings_than_buy_wait(self):
        self.assertEqual(_cache_ttl("보유"), 1)
        self.assertEqual(_cache_ttl("매수 검토"), 3)
        self.assertEqual(_cache_ttl("매수 검토(가격 주의)"), 3)
        self.assertEqual(_cache_ttl("진입 보류"), 7)

    def test_optional_float_handles_dash_and_formatted_numbers(self):
        self.assertIsNone(_optional_float("-"))
        self.assertIsNone(_optional_float(""))
        self.assertEqual(_optional_float("1,234.5"), 1234.5)
        self.assertEqual(_optional_float("-12.5"), -12.5)

    def test_failed_pdf_cooldown_prevents_queue_starvation(self):
        from datetime import datetime, timezone, timedelta

        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        entry = {"last_attempt_at": (now - timedelta(hours=24)).isoformat(),
                 "retry_after_hours": 72}
        self.assertTrue(_within_retry_cooldown(entry, now))
        self.assertFalse(_within_retry_cooldown(
            {"last_attempt_at": (now - timedelta(hours=73)).isoformat(),
             "retry_after_hours": 72}, now
        ))
        self.assertEqual(_retry_after_hours("PDF없음", "보유"), 12)
        self.assertEqual(_retry_after_hours("PDF없음", "진입 보류"), 72)
        self.assertEqual(_retry_after_hours("조회오류", "매수 검토"), 24)


if __name__ == "__main__":
    unittest.main()
