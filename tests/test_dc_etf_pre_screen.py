import unittest

from build_dc_etf_pre_screen import build_prescreen


class DcEtfPreScreenTests(unittest.TestCase):
    def setUp(self):
        self.master = {
            "records": [
                {"ticker": "069500", "isin": "KR7069500007"},
                {"ticker": "0000D0", "isin": "KR70000D0009"},
            ]
        }
        self.details = {
            "scope": "full_current_krx_etf_population",
            "master_count": 2,
            "verified_count": 2,
            "unverified_count": 0,
            "error_count": 0,
            "collected_at": "2026-12-02T05:30:00+00:00",
            "records": [
                {
                    "ticker": "069500", "isin": "KR7069500007", "name": "KODEX 200",
                    "issuer": "삼성자산운용", "issuer_homepage": "www.kodex.com",
                    "fund_type": "수익증권형", "underlying_index": "코스피 200",
                    "tracking_multiple": 1.0, "tracking_multiple_text": "일반 (1)",
                    "total_fee_pct": "0.15", "tax_type": "비과세",
                    "product_description": "코스피200 지수 추종",
                    "source_url": "https://kind.krx.co.kr/example/069500",
                    "source_checked_at": "2026-12-02T05:00:00+00:00",
                    "source_status": "live_verified",
                },
                {
                    "ticker": "0000D0", "isin": "KR70000D0009", "name": "TIGER 합성 레버리지",
                    "issuer": "미래에셋자산운용", "issuer_homepage": "www.tigeretf.com",
                    "fund_type": "수익증권형", "underlying_index": "합성 지수",
                    "tracking_multiple": 2.0, "tracking_multiple_text": "2X 레버리지 (2)",
                    "total_fee_pct": "0.39", "tax_type": "과세",
                    "product_description": "장외파생상품 스왑을 활용합니다.",
                    "source_url": "https://kind.krx.co.kr/example/0000D0",
                    "source_checked_at": "2026-12-02T05:00:00+00:00",
                    "source_status": "live_verified",
                },
            ],
        }

    def test_all_products_remain_review_required(self):
        result = build_prescreen(self.master, self.details, "2026-12-02T06:00:00+00:00")
        self.assertEqual(result["master_count"], 2)
        self.assertEqual(result["review_required_count"], 2)
        self.assertEqual(result["eligibility_confirmed_count"], 0)
        self.assertTrue(all(x["eligibility_status"] == "review_required" for x in result["records"]))
        leveraged = next(x for x in result["records"] if x["ticker"] == "0000D0")
        self.assertIn("leverage_multiple_over_one", leveraged["review_flags"])
        self.assertIn("otc_derivative_explicit_reference", leveraged["review_flags"])

    def test_rejects_isin_mismatch(self):
        self.details["records"][0]["isin"] = "KR7000000000"
        with self.assertRaisesRegex(ValueError, "ISIN mismatch"):
            build_prescreen(self.master, self.details)

    def test_rejects_partial_product_population(self):
        self.details["verified_count"] = 1
        self.details["unverified_count"] = 1
        with self.assertRaisesRegex(ValueError, "not fully verified"):
            build_prescreen(self.master, self.details)

    def test_rejects_non_live_verified_record(self):
        self.details["records"][0]["source_status"] = "stale_previous_verified"
        with self.assertRaisesRegex(ValueError, "not live verified"):
            build_prescreen(self.master, self.details)


if __name__ == "__main__":
    unittest.main()
