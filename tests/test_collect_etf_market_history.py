import unittest
from datetime import datetime, timezone

from collect_etf_market_history import build_manifest


class CollectEtfMarketHistoryTests(unittest.TestCase):
    def test_manifest_is_all_krx_market_data_not_dc_eligibility(self):
        class Index:
            def max(self):
                return datetime(2026, 12, 1)

        class Frame:
            empty = False
            index = Index()
        master = {
            "date_used": "20261201",
            "etfs": [{"ticker": "111111"}, {"ticker": "222222"}],
        }
        result = build_manifest(master, {"111111": Frame() },
                                now=datetime(2026, 12, 2, tzinfo=timezone.utc))
        self.assertEqual(result["universe_scope"], "all_krx_listed_etfs_for_market_data_only")
        self.assertTrue(result["not_dc_eligibility_source"])
        self.assertEqual(result["listed_etf_count"], 2)
        self.assertEqual(result["history_ticker_count"], 1)
        self.assertEqual(result["latest_market_date_coverage_pct"], 50.0)
        self.assertEqual(result["status"], "partial")


if __name__ == "__main__":
    unittest.main()
