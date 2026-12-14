import unittest

from daily_data_pipeline import is_analysis_universe_ready, source_availability, verified_daily_target_date


class DailyDataPipelineTests(unittest.TestCase):
    def test_core_krx_source_is_required_but_secondary_sources_are_optional(self):
        sources = source_availability({})
        self.assertEqual(sources["krx_etf_daily"], "missing_api_key")
        self.assertEqual(sources["krx_etf_product_details"], "scheduled_unverified")
        self.assertEqual(sources["dc_etf_pre_screen"], "scheduled_unverified")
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

    def test_unconfirmed_universe_path_refreshes_health_report(self):
        from pathlib import Path
        source = Path("daily_data_pipeline.py").read_text(encoding="utf-8")
        self.assertIn('subprocess.run([sys.executable, "system_health.py"], check=True, env=health_env)', source)
        self.assertIn('"CHECK_ONLY": "true"', source)
        self.assertIn('health = _load("data/system_health.json")', source)

    def test_discovery_receives_target_date_from_validated_daily_master(self):
        from pathlib import Path
        source = Path("daily_data_pipeline.py").read_text(encoding="utf-8")
        self.assertIn('target_date = verified_daily_target_date(master)', source)
        self.assertIn('env_overrides={"JARVIS_JUDGMENT_TARGET_DATE": target_date}', source)
        self.assertIn('os.environ.get("JARVIS_JUDGMENT_TARGET_DATE")', Path("etf_discovery.py").read_text(encoding="utf-8"))

    def test_pipeline_rejects_requested_date_when_saved_response_is_previous_day(self):
        self.assertIsNone(verified_daily_target_date({
            "date_used": "20261202",
            "response_source_date": "20261201",
            "date_verification_status": "verified",
        }))
        self.assertIsNone(verified_daily_target_date({
            "date_used": "2026-99-99",
            "response_source_date": "2026-99-99",
            "date_verification_status": "verified",
        }))

    def test_pipeline_accepts_only_explicitly_verified_matching_response_date(self):
        verified = {
            "date_used": "20261202",
            "response_source_date": "20261202",
            "date_verification_status": "verified",
        }
        self.assertEqual(verified_daily_target_date(verified), "2026-12-02")
        verified.pop("date_verification_status")
        self.assertIsNone(verified_daily_target_date(verified))

    def test_collection_failure_precedes_target_promotion_and_decision_refresh(self):
        from pathlib import Path
        source = Path("daily_data_pipeline.py").read_text(encoding="utf-8")
        collect = source.index('"build_etf_master_list.py"')
        promote = source.index('status["target_market_date"] = target_date')
        decisions = source.index('"investment_decisions.py"')
        self.assertLess(collect, promote)
        self.assertLess(promote, decisions)
        self.assertIn('status["status"] = "failed"', source)

    def test_krx_authentication_is_not_assumed_from_secret_presence(self):
        sources = source_availability({"KRX_OPEN_API_KEY": "configured"})
        self.assertEqual(sources["krx_etf_daily"], "configured_unverified")


    def test_krx_reference_collectors_run_before_daily_open_api_key_gate(self):
        from pathlib import Path
        source = Path("daily_data_pipeline.py").read_text(encoding="utf-8")
        basic_step = source.index('_run_step("KRX ETF 전종목 기본정보 자동 수집"')
        product_step = source.index('"collect_krx_etf_product_details.py"')
        prescreen_step = source.index('"build_dc_etf_pre_screen.py"')
        api_key_gate = source.index('if not (os.environ.get("KRX_OPEN_API_KEY") or os.environ.get("DATA_GO_KR_SERVICE_KEY")):')
        self.assertLess(basic_step, product_step)
        self.assertLess(product_step, prescreen_step)
        self.assertLess(prescreen_step, api_key_gate)
        self.assertNotIn("KRX ETF Finder 현행목록 교차확인 수집", source)

    def test_reference_snapshots_are_persisted_even_if_market_pipeline_fails(self):
        from pathlib import Path
        workflow = Path(".github/workflows/daily_data_pipeline.yml").read_text(encoding="utf-8")
        failure_save = workflow.split('if [ "$PIPELINE_OUTCOME" = "success" ]; then', 1)[1]
        self.assertIn("data/krx_etf_listing_master.json", failure_save)
        self.assertIn("data/krx_etf_product_details.json", failure_save)
        self.assertIn("data/dc_etf_pre_screen.json", failure_save)

    def test_partial_issuer_credentials_do_not_enable_pdf_collection(self):
        sources = source_availability({"KRX_ID": "configured"})
        self.assertEqual(sources["issuer_holdings_pdf"], "skipped_no_credentials")


    def test_pipeline_accepts_only_simplified_etf_analysis_universe(self):
        self.assertTrue(is_analysis_universe_ready({
            "status": "simplified_screen_ready",
            "scope": "market_wide_current_krx_etf_population",
            "account_type": "DC",
            "audit": {"krx_master_as_of": "2026-12-02"},
        }, expected_master_as_of="2026-12-02"))
        self.assertFalse(is_analysis_universe_ready({
            "status": "confirmed",
            "scope": "market_wide_dc_eligible",
            "account_type": "DC",
        }, expected_master_as_of="2026-12-02"))
        self.assertFalse(is_analysis_universe_ready({
            "status": "simplified_screen_ready",
            "scope": "market_wide_dc_eligible",
            "account_type": "DC",
        }))


if __name__ == "__main__":
    unittest.main()
