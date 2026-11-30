import unittest

from refresh_priority_etf_holdings import build_priority_queue, _cache_ttl


class PriorityHoldingsQueueTests(unittest.TestCase):
    def test_portfolio_precedes_buy_review_and_buy_wait(self):
        actions = {
            "portfolio": {"items": [{"ticker": "000001", "name": "Held"}]},
            "actions": [
                {"ticker": "000004", "name": "Wait", "action": "매수 대기", "score": 99},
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
        self.assertEqual(_cache_ttl("매수 대기"), 7)


if __name__ == "__main__":
    unittest.main()
