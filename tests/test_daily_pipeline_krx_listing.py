import unittest

from daily_data_pipeline import source_availability


class TestDailyPipelineKrxListingSource(unittest.TestCase):
    def test_full_etf_basic_info_collection_is_scheduled_without_api_key(self):
        sources = source_availability({})
        self.assertEqual(sources["krx_etf_listing_master"], "scheduled_unverified")
        self.assertEqual(sources["krx_etf_daily"], "missing_api_key")

    def test_daily_market_feed_and_full_listing_master_are_separate_sources(self):
        sources = source_availability({"KRX_OPEN_API_KEY": "test"})
        self.assertEqual(sources["krx_etf_daily"], "configured_unverified")
        self.assertEqual(sources["krx_etf_listing_master"], "scheduled_unverified")


if __name__ == "__main__":
    unittest.main()
