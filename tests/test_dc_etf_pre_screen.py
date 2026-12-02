import unittest

from build_dc_etf_pre_screen import build_prescreen, build_universe_payload, classify_product


class DcEtfPreScreenTests(unittest.TestCase):
    def setUp(self):
        self.master = {"records": [
            {"ticker": "069500", "isin": "KR7069500007"},
            {"ticker": "0000D0", "isin": "KR70000D0009"},
            {"ticker": "114800", "isin": "KR7114800001"},
            {"ticker": "130680", "isin": "KR7130680004"},
            {"ticker": "329200", "isin": "KR7329200001"},
        ]}
        base = {
            "issuer": "운용사", "fund_type": "수익증권형",
            "tracking_multiple": 1.0, "source_status": "live_verified",
            "source_url": "https://kind.krx.co.kr/example",
        }
        self.details = {
            "scope": "full_current_krx_etf_population", "master_count": 5,
            "verified_count": 5, "unverified_count": 0, "error_count": 0,
            "collected_at": "2026-12-02T05:30:00+00:00",
            "records": [
                {**base, "ticker": "069500", "isin": "KR7069500007", "name": "KODEX 200",
                 "underlying_index": "코스피 200", "product_description": "일반 현물형 ETF"},
                {**base, "ticker": "0000D0", "isin": "KR70000D0009", "name": "TIGER 합성 200",
                 "underlying_index": "KOSPI 200", "product_description": "스왑을 활용하는 합성 ETF"},
                {**base, "ticker": "114800", "isin": "KR7114800001", "name": "KODEX 인버스",
                 "underlying_index": "코스피200 선물인버스", "tracking_multiple": -1.0},
                {**base, "ticker": "130680", "isin": "KR7130680004", "name": "TIGER 원유선물",
                 "underlying_index": "원유선물 지수"},
                {**base, "ticker": "329200", "isin": "KR7329200001", "name": "TIGER 리츠부동산인프라",
                 "underlying_index": "리츠부동산인프라 지수"},
            ],
        }

    def test_simple_categories_and_synthetic_default_inclusion(self):
        result = build_prescreen(self.master, self.details, "2026-12-02T06:00:00+00:00")
        self.assertEqual(result["master_count"], 5)
        self.assertEqual(result["included_count"], 2)
        self.assertEqual(result["excluded_count"], 3)
        self.assertEqual(result["needs_review_count"], 0)
        by_ticker = {x["ticker"]: x for x in result["records"]}
        self.assertEqual(by_ticker["069500"]["analysis_universe_status"], "included")
        self.assertEqual(by_ticker["0000D0"]["analysis_universe_status"], "included")
        self.assertEqual(by_ticker["114800"]["analysis_universe_status"], "excluded_inverse")
        self.assertEqual(by_ticker["130680"]["analysis_universe_status"], "excluded_futures")
        self.assertEqual(by_ticker["329200"]["analysis_universe_status"], "excluded_reit")
        self.assertEqual(by_ticker["0000D0"]["eligibility_status"], "not_legally_assessed")

    def test_leverage_is_excluded(self):
        category, _ = classify_product({"name": "KODEX 레버리지", "underlying_index": "KOSPI200", "tracking_multiple": 2})
        self.assertEqual(category, "excluded_leverage")

    def test_ambiguous_product_only_is_reviewed(self):
        category, _ = classify_product({"name": "상품명", "underlying_index": "", "tracking_multiple": None})
        self.assertEqual(category, "needs_review")

    def test_rejects_isin_mismatch(self):
        self.details["records"][0]["isin"] = "KR7000000000"
        with self.assertRaisesRegex(ValueError, "ISIN mismatch"):
            build_prescreen(self.master, self.details)

    def test_rejects_partial_product_population(self):
        self.details["verified_count"] = 4
        self.details["unverified_count"] = 1
        with self.assertRaisesRegex(ValueError, "not fully verified"):
            build_prescreen(self.master, self.details)

    def test_rejects_non_live_verified_record(self):
        self.details["records"][0]["source_status"] = "stale_previous_verified"
        with self.assertRaisesRegex(ValueError, "not live verified"):
            build_prescreen(self.master, self.details)


    def test_builds_discovery_universe_from_simplified_screen(self):
        result = build_prescreen(self.master, self.details, "2026-12-02T06:00:00+00:00")
        universe = build_universe_payload(result)
        self.assertEqual(universe["scope"], "market_wide_current_krx_etf_population")
        self.assertEqual(universe["status"], "simplified_screen_ready")
        self.assertEqual(universe["audit"]["krx_master_count"], 5)
        self.assertEqual({x["ticker"] for x in universe["etfs"]}, {"069500", "0000D0"})
        self.assertFalse(universe["eligibility_policy"]["legal_eligibility_certification"])

    def test_rejects_inconsistent_simplified_screen_counts(self):
        result = build_prescreen(self.master, self.details, "2026-12-02T06:00:00+00:00")
        result["included_count"] = 999
        with self.assertRaisesRegex(ValueError, "counts are inconsistent"):
            build_universe_payload(result)



if __name__ == "__main__":
    unittest.main()
