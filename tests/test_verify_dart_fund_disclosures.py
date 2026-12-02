import unittest
from unittest.mock import patch

from verify_dart_fund_disclosures import (
    fetch_fund_disclosures,
    find_issuer,
    normalize_name,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class TestDartFundDisclosureDiscovery(unittest.TestCase):
    def test_normalizes_company_and_fund_names(self):
        self.assertEqual(normalize_name("삼성자산운용(주)"), "삼성자산운용")
        self.assertEqual(normalize_name("KODEX 200"), "KODEX200")

    def test_matches_issuer_to_unique_dart_corp_code(self):
        corp = find_issuer(
            [{"corp_code": "00123456", "corp_name": "삼성자산운용(주)", "stock_code": ""}],
            "삼성자산운용",
        )
        self.assertEqual(corp["corp_code"], "00123456")

    def test_refuses_ambiguous_issuer_match(self):
        rows = [
            {"corp_code": "00123456", "corp_name": "삼성자산운용(주)", "stock_code": ""},
            {"corp_code": "00999999", "corp_name": "삼성자산운용대체투자(주)", "stock_code": ""},
        ]
        with self.assertRaisesRegex(RuntimeError, "Could not uniquely map"):
            find_issuer(rows, "삼성자산운용")

    @patch("verify_dart_fund_disclosures.requests.get")
    def test_fetches_all_pages_of_fund_disclosures(self, get):
        get.side_effect = [
            FakeResponse({"status": "000", "total_page": 2, "list": [{"rcept_no": "1"}]}),
            FakeResponse({"status": "000", "total_page": 2, "list": [{"rcept_no": "2"}]}),
        ]
        rows, truncated = fetch_fund_disclosures("key", "00123456", "G001")
        self.assertEqual([row["rcept_no"] for row in rows], ["1", "2"])
        self.assertFalse(truncated)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].kwargs["params"]["pblntf_detail_ty"], "G001")

    @patch("verify_dart_fund_disclosures.requests.get")
    def test_empty_fund_disclosure_result_is_not_an_error(self, get):
        get.return_value = FakeResponse({"status": "013", "message": "조회된 데이타가 없습니다."})
        rows, truncated = fetch_fund_disclosures("key", "00123456", "G002")
        self.assertEqual(rows, [])
        self.assertFalse(truncated)

    @patch("verify_dart_fund_disclosures.requests.get")
    def test_marks_sample_search_truncated_after_page_limit(self, get):
        get.return_value = FakeResponse({"status": "000", "total_page": 2, "list": [{"rcept_no": "1"}]})
        rows, truncated = fetch_fund_disclosures("key", "00123456", "G001", max_pages=1)
        self.assertEqual(len(rows), 1)
        self.assertTrue(truncated)


if __name__ == "__main__":
    unittest.main()
