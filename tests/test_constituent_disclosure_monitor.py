import unittest
from datetime import date
from constituent_disclosure_monitor import (
    build_company_queue, classify_disclosure_title, fetch_company_disclosures, select_company_batch,
    verified_etf_holdings, holdings_mapping_coverage,
)


class ConstituentDisclosureTests(unittest.TestCase):
    def valid_etf(self):
        return {
            "ticker": "123456",
            "holdings_composition_type": "FUND_HOLDINGS",
            "holdings_full_list": True,
            "holdings_source": "운용사 공식 보유내역",
            "holdings_as_of": "2026-11-30",
            "holdings_weight_source": "ISSUER_WEIGHT",
            "holdings_weight_coverage_pct": 100,
            "items": [["005930", 0.3]],
            "names": {"005930": "삼성전자"},
        }

    def test_cu_basket_or_unknown_source_is_not_queried(self):
        row = self.valid_etf()
        row["holdings_composition_type"] = "CU_BASKET"
        self.assertFalse(verified_etf_holdings(row))
        self.assertEqual(build_company_queue({"holdings": {"123456": row}}, {"mapping": {"005930": {"corp_code": "00123456", "corp_name": "삼성전자"}}}), [])

    def test_only_complete_verified_holdings_enter_queue(self):
        valid = self.valid_etf()
        invalid = dict(valid, ticker="654321", holdings_composition_type="CU_BASKET")
        queue = build_company_queue(
            {"holdings": {"123456": valid, "654321": invalid}},
            {"mapping": {"005930": {"corp_code": "00123456", "corp_name": "삼성전자"}}},
            portfolio_tickers=["123456"]
        )
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["corp_code"], "00123456")
        self.assertTrue(queue[0]["priority_holding"])

    def test_disclosure_queue_does_not_rank_companies_by_etf_weight(self):
        high_weight = {
            "corp_code": "00999999", "stock_code": "000001", "corp_name": "고비중기업",
            "aggregate_weight": 0.95, "etf_tickers": ["123456"], "priority_holding": False,
        }
        low_weight = {
            "corp_code": "00111111", "stock_code": "000002", "corp_name": "저비중기업",
            "aggregate_weight": 0.05, "etf_tickers": ["123456"], "priority_holding": False,
        }
        selected = select_company_batch([high_weight, low_weight], limit=1, rotation=0)
        self.assertEqual(selected[0]["corp_code"], "00111111")

    def test_disclosure_queue_rotates_coverage_without_weight_bias(self):
        companies = [
            {"corp_code": f"{i:08d}", "priority_holding": False, "aggregate_weight": 1 / (i + 1)}
            for i in range(1, 6)
        ]
        first = select_company_batch(companies, limit=2, rotation=0)
        second = select_company_batch(companies, limit=2, rotation=1)
        self.assertNotEqual([x["corp_code"] for x in first], [x["corp_code"] for x in second])

    def test_dart_company_mapping_coverage_is_reported(self):
        valid = self.valid_etf()
        stats = holdings_mapping_coverage(
            {"holdings": {"123456": valid}},
            {"mapping": {"005930": {"corp_code": "00123456", "corp_name": "삼성전자"}}}
        )
        self.assertEqual(stats["verified_etf_count"], 1)
        self.assertEqual(stats["verified_constituent_rows"], 1)
        self.assertEqual(stats["dart_mapping_coverage_pct"], 100)

    def test_risk_disclosure_titles_are_triaged(self):
        result = classify_disclosure_title("횡령·배임 혐의 발생")
        self.assertEqual(result["category"], "위험 점검")

    def test_dilution_disclosure_titles_are_triaged(self):
        result = classify_disclosure_title("주요사항보고서(전환사채권 발행결정)")
        self.assertEqual(result["category"], "자금조달·희석 점검")

    def test_business_opportunity_titles_are_candidates_not_buy_signals(self):
        result = classify_disclosure_title("단일판매ㆍ공급계약체결")
        self.assertEqual(result["category"], "사업기회 후보")

    def test_dart_search_records_original_disclosure_link(self):
        class FakeResponse:
            def json(self):
                return {"status": "000", "list": [{
                    "corp_name": "테스트", "stock_code": "005930",
                    "report_nm": "단일판매·공급계약체결", "rcept_dt": "20261201",
                    "rcept_no": "20261201000001"
                }]}
        class FakeSession:
            def get(self, *args, **kwargs):
                return FakeResponse()
        result = fetch_company_disclosures("00123456", "테스트", "key", today=date(2026, 12, 1), session=FakeSession())
        self.assertEqual(result["disclosures"][0]["category"], "사업기회 후보")
        self.assertIn("rcpNo=20261201000001", result["disclosures"][0]["url"])


if __name__ == "__main__":
    unittest.main()
