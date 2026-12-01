import unittest

from daily_data_pipeline import source_availability


class DailyDataPipelineTests(unittest.TestCase):
    def test_core_krx_source_is_required_but_secondary_sources_are_optional(self):
        sources = source_availability({})
        self.assertEqual(sources["krx_etf_daily"], "missing_api_key")
        self.assertEqual(sources["dart_fundamentals_and_disclosures"], "skipped_no_key")
        self.assertEqual(sources["issuer_holdings_pdf"], "skipped_no_credentials")
        self.assertEqual(sources["fred_macro"], "fallback_or_partial")

    def test_optional_sources_enable_independently(self):
        sources = source_availability({
            "KRX_OPEN_API_KEY": "configured",
            "DART_API_KEY": "configured",
            "KRX_ID": "configured",
            "KRX_PW": "configured",
            "FRED_API_KEY": "configured",
        })
        self.assertEqual(sources["krx_etf_daily"], "configured_unverified")
        self.assertEqual(sources["dart_fundamentals_and_disclosures"], "enabled")
        self.assertEqual(sources["issuer_holdings_pdf"], "enabled")
        self.assertEqual(sources["fred_macro"], "enabled")

    def test_krx_authentication_is_not_assumed_from_secret_presence(self):
        sources = source_availability({"KRX_OPEN_API_KEY": "configured"})
        self.assertEqual(sources["krx_etf_daily"], "configured_unverified")

    def test_partial_issuer_credentials_do_not_enable_pdf_collection(self):
        sources = source_availability({"KRX_ID": "configured"})
        self.assertEqual(sources["issuer_holdings_pdf"], "skipped_no_credentials")


if __name__ == "__main__":
    unittest.main()
