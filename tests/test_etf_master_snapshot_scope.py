import unittest

from build_etf_master_list import build_etf_master_payload


class TestETFMasterSnapshotScope(unittest.TestCase):
    def test_daily_trading_snapshot_is_not_labeled_as_full_listing_master(self):
        payload = build_etf_master_payload(
            "20261130",
            [{"ticker": "123456", "name": "Sample ETF"}],
            response_source_date="20261130",
        )
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["date_used"], "20261130")
        self.assertEqual(payload["coverage_scope"], "daily_trading_records_only")
        self.assertFalse(payload["listing_status_included"])
        self.assertIn("not the full listed ETF population", payload["count_semantics"])
        self.assertEqual(payload["source"], "KRX Open API etf_bydd_trd")


if __name__ == "__main__":
    unittest.main()
