import json
import unittest
from pathlib import Path


class TestDCEtfUniversePolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = json.loads(Path("data/dc_etf_universe.json").read_text(encoding="utf-8"))
        cls.master = json.loads(Path("data/etf_master_list.json").read_text(encoding="utf-8"))

    def test_krx_master_is_verified_but_dc_eligibility_remains_unconfirmed(self):
        self.assertEqual(self.policy["status"], "unconfirmed")
        self.assertIsNone(self.policy["as_of"])
        self.assertEqual(self.policy["audit"]["krx_master_count"], 1194)
        self.assertEqual(self.policy["audit"]["krx_master_as_of"], "2026-12-02")

    def test_reit_policy_exclusion_is_separate_from_legal_eligibility(self):
        policy = self.policy["eligibility_policy"]
        self.assertTrue(policy["exclude_reit_etfs"])
        self.assertIn("universe_inclusion_status", policy["required_classification_fields"])
        self.assertIn("eligibility_status", policy["required_classification_fields"])
        self.assertIn("excluded_reit_policy", policy["universe_inclusion_statuses"])
        self.assertIn("별도", policy["legal_reit_separation"])
        self.assertIn("자동으로 ineligible로 바꾸지 않는다", policy["eligibility_vs_inclusion_rule"])

    def test_leverage_inverse_and_otc_derivative_rules_are_explicit(self):
        policy = self.policy["eligibility_policy"]
        self.assertIn("1배 초과", policy["leverage_inverse_rule"])
        self.assertIn("음의 배율", policy["leverage_inverse_rule"])
        self.assertIn("장외파생상품", policy["derivative_rule"])
        self.assertEqual(policy["risk_assessment_rule"]["default_threshold_pct"], 40)
        self.assertEqual(policy["risk_assessment_rule"]["synthetic_etf_exception_threshold_pct"], 100)
        self.assertEqual(policy["risk_assessment_rule"]["threshold_operator"], "초과 시 ineligible; 기준값 이하 허용")
        self.assertIn("management_and_improvement", policy["real_estate_fund_methods"]["dc_exception_methods"])
        self.assertIn("leasing_and_operation", policy["real_estate_fund_methods"]["dc_exception_methods"])
        self.assertEqual(policy["real_estate_fund_methods"]["minimum_investment_ratio_pct"], 50)
        self.assertEqual(policy["real_estate_fund_methods"]["minimum_investment_ratio_operator"], "greater_than")
        self.assertTrue(policy["real_estate_fund_methods"]["provider_context_required"])
        self.assertEqual(len(policy["real_estate_fund_methods"]["dc_exception_conflict_checks"]), 4)

    def test_no_broker_specific_cross_check_source_is_retained(self):
        self.assertEqual(len(self.policy["cross_check_sources"]), 1)
        self.assertEqual(self.policy["cross_check_sources"][0]["status"], "live_verified_match")
        self.assertEqual(self.policy["cross_check_sources"][0]["ticker_difference_count"], 0)
        self.assertEqual(self.policy["cross_check_sources"][0]["isin_mismatch_count"], 0)
        self.assertFalse(self.policy["eligibility_policy"]["provider_specific_universes"])

    def test_current_etf_master_is_only_a_daily_trading_snapshot(self):
        self.assertEqual(self.master["coverage_scope"], "daily_trading_records_only")
        self.assertFalse(self.master["listing_status_included"])
        self.assertIn("not the full listed ETF population", self.master["count_semantics"])

    def test_official_krx_basic_info_and_current_list_crosscheck_are_recorded(self):
        sources = {item["title"]: item for item in self.policy["krx_sources"]}
        self.assertIn("KRX Data Marketplace - ETF 전종목 기본정보", sources)
        self.assertNotIn("KRX ETF instrument finder", sources)
        finder = self.policy["cross_check_sources"][0]
        self.assertIn("finder_dataetfisu.jsp", finder["url"])
        self.assertEqual(finder["count"], 1194)


if __name__ == "__main__":
    unittest.main()
