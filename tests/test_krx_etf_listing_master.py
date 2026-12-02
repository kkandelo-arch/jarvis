import unittest

from build_krx_etf_listing_master import build_payload, parse_krx_etf_basic_payload


class TestKrxEtfListingMaster(unittest.TestCase):
    def sample(self):
        return {
            "output": [{
                "ISU_CD": "KR7000000001",
                "ISU_SRT_CD": "000001",
                "ISU_NM": "테스트 ETF",
                "ISU_ABBRV": "테스트",
                "ISU_ENG_NM": "Test ETF",
                "LIST_DD": "2026/01/02",
                "ETF_OBJ_IDX_NM": "테스트지수",
                "ETF_REPLICA_METHD_TP_CD": "실물",
                "IDX_MKT_CLSS_NM": "국내",
                "IDX_ASST_CLSS_NM": "주식",
                "LIST_SHRS": "100,000",
                "COM_ABBRV": "테스트자산운용",
                "CU_QTY": "10,000",
                "ETF_TOT_FEE": "0.100",
                "TAX_TP_CD": "비과세",
            }]
        }

    def test_parses_official_basic_info_fields(self):
        rows = parse_krx_etf_basic_payload(self.sample())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ticker"], "000001")
        self.assertEqual(rows[0]["isin"], "KR7000000001")
        self.assertEqual(rows[0]["listing_date"], "2026/01/02")
        self.assertEqual(rows[0]["listing_status"], "listed")
        self.assertEqual(rows[0]["issuer"], "테스트자산운용")

    def test_rejects_empty_or_unexpected_response_without_creating_empty_master(self):
        with self.assertRaises(RuntimeError):
            parse_krx_etf_basic_payload({"output": []})
        with self.assertRaises(RuntimeError):
            parse_krx_etf_basic_payload({"output": [{"ISU_SRT_CD": "000001"}]})

    def test_deduplicates_by_ticker(self):
        payload = self.sample()
        payload["output"].append(dict(payload["output"][0]))
        self.assertEqual(len(parse_krx_etf_basic_payload(payload)), 1)

    def test_payload_does_not_claim_delisted_history_or_dc_eligibility(self):
        payload = build_payload(parse_krx_etf_basic_payload(self.sample()), "2026-12-02T00:00:00+00:00")
        self.assertEqual(payload["coverage_scope"], "current_krx_etf_basic_information")
        self.assertTrue(payload["listing_status_included"])
        self.assertFalse(payload["delisted_history_included"])
        self.assertIn("not a DC-eligible count", payload["count_semantics"])


if __name__ == "__main__":
    unittest.main()
