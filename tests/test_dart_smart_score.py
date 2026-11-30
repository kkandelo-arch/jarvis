import os
import unittest

os.environ.setdefault("DART_API_KEY", "test")
from dart_smart_score import find_account, score_company

class DartAccountExtractionTests(unittest.TestCase):
    def test_q3_uses_ytd_values_not_single_quarter_values(self):
        rows = [
            {"account_nm":"매출액","account_id":"ifrs-full_Revenue","thstrm_amount":"300","thstrm_add_amount":"900","frmtrm_amount":"250","frmtrm_add_amount":"750","ord":"1"},
            {"account_nm":"영업이익","account_id":"ifrs-full_ProfitLossFromOperatingActivities","thstrm_amount":"30","thstrm_add_amount":"120","frmtrm_amount":"25","frmtrm_add_amount":"90","ord":"2"},
        ]
        _, current, prior = find_account(rows, ["매출액"], "11014")
        self.assertEqual(current, 900)
        self.assertEqual(prior, 750)

    def test_q3_does_not_fallback_to_quarter_amount_when_ytd_missing(self):
        rows = [{"account_nm":"매출액","thstrm_amount":"300","frmtrm_amount":"250"}]
        self.assertEqual(find_account(rows, ["매출액"], "11014"), (None, None, None))

    def test_exact_account_match_avoids_substring_false_positive(self):
        rows = [
            {"account_nm":"영업이익(손실) 외 기타수익","thstrm_amount":"999"},
            {"account_nm":"영업이익","thstrm_amount":"100","frmtrm_amount":"80"},
        ]
        _, current, prior = find_account(rows, ["영업이익"], "11011")
        self.assertEqual((current, prior), (100, 80))

    def test_balance_sheet_uses_point_in_time_amounts(self):
        rows = [{"account_nm":"자산총계","thstrm_amount":"1000","thstrm_add_amount":"9000","frmtrm_amount":"800"}]
        _, current, prior = find_account(rows, ["자산총계"], "11014", balance=True)
        self.assertEqual((current, prior), (1000, 800))

    def test_invalid_debt_ratio_blocks_financial_score(self):
        rows = [
            {"account_nm":"매출액","thstrm_add_amount":"1000","frmtrm_add_amount":"900"},
            {"account_nm":"영업이익","thstrm_add_amount":"200","frmtrm_add_amount":"150"},
            {"account_nm":"당기순이익","thstrm_add_amount":"150","frmtrm_add_amount":"100"},
            {"account_nm":"자산총계","thstrm_amount":"10000","frmtrm_amount":"9000"},
            {"account_nm":"부채총계","thstrm_amount":"9000","frmtrm_amount":"8000"},
            {"account_nm":"자본총계","thstrm_amount":"1","frmtrm_amount":"1000"},
            {"account_nm":"유동자산","thstrm_amount":"5000","frmtrm_amount":"4000"},
            {"account_nm":"유동부채","thstrm_amount":"2000","frmtrm_amount":"1800"},
        ]
        result = score_company(rows, "00000000", 2026, "11014", "3분기 누적", "CFS", "20261115")
        self.assertIsNone(result["financial_quality_score"])
        self.assertIn("debt_ratio_out_of_range", result["data_quality_flags"])

    def test_implausible_margin_blocks_financial_score(self):
        rows = [
            {"account_nm":"매출액","thstrm_add_amount":"100","frmtrm_add_amount":"90"},
            {"account_nm":"영업이익","thstrm_add_amount":"2605","frmtrm_add_amount":"100"},
            {"account_nm":"당기순이익","thstrm_add_amount":"20","frmtrm_add_amount":"10"},
            {"account_nm":"영업활동현금흐름","thstrm_add_amount":"20","frmtrm_add_amount":"10"},
            {"account_nm":"자산총계","thstrm_amount":"1000","frmtrm_amount":"900"},
            {"account_nm":"부채총계","thstrm_amount":"300","frmtrm_amount":"300"},
            {"account_nm":"자본총계","thstrm_amount":"700","frmtrm_amount":"600"},
            {"account_nm":"유동자산","thstrm_amount":"500","frmtrm_amount":"400"},
            {"account_nm":"유동부채","thstrm_amount":"200","frmtrm_amount":"200"},
        ]
        result = score_company(rows, "00000000", 2026, "11014", "3분기 누적", "CFS", "20261115")
        self.assertIsNone(result["financial_quality_score"])
        self.assertIn("operating_margin_out_of_range", result["data_quality_flags"])

if __name__ == "__main__":
    unittest.main()
