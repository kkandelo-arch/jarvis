import unittest

from daily_data_pipeline import compare_listing_masters, source_availability


class TestDailyPipelineKrxListingSource(unittest.TestCase):
    def test_full_etf_basic_info_collection_is_scheduled_without_api_key(self):
        sources = source_availability({})
        self.assertEqual(sources["krx_etf_listing_master"], "scheduled_unverified")
        self.assertEqual(sources["krx_etf_finder"], "scheduled_unverified")
        self.assertEqual(sources["krx_etf_daily"], "missing_api_key")

    def test_daily_market_feed_and_full_listing_master_are_separate_sources(self):
        sources = source_availability({"KRX_OPEN_API_KEY": "test"})
        self.assertEqual(sources["krx_etf_daily"], "configured_unverified")
        self.assertEqual(sources["krx_etf_listing_master"], "scheduled_unverified")
        self.assertEqual(sources["krx_etf_finder"], "scheduled_unverified")

    def test_listing_masters_compare_equal_current_ticker_sets(self):
        basic = {"etfs": [{"ticker": "069500"}, {"ticker": "0182R0"}]}
        finder = {"etfs": [{"ticker": "0182R0"}, {"ticker": "069500"}]}
        result = compare_listing_masters(basic, finder)
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["matched_count"], 2)

    def test_listing_master_mismatch_is_explicit_and_not_hidden(self):
        basic = {"etfs": [{"ticker": "069500"}, {"ticker": "102110"}]}
        finder = {"etfs": [{"ticker": "069500"}, {"ticker": "0182R0"}]}
        result = compare_listing_masters(basic, finder)
        self.assertEqual(result["status"], "mismatch")
        self.assertEqual(result["only_in_basic_info_sample"], ["102110"])
        self.assertEqual(result["only_in_finder_sample"], ["0182R0"])

    def test_listing_master_comparison_rejects_empty_source(self):
        with self.assertRaises(RuntimeError):
            compare_listing_masters({"etfs": []}, {"etfs": [{"ticker": "069500"}]})


if __name__ == "__main__":
    unittest.main()
