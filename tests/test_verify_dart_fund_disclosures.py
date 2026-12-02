import io
import unittest
import zipfile
from unittest.mock import patch

from verify_dart_fund_disclosures import (
    document_matches_sample,
    extract_viewer_requests,
    fetch_document_text,
    fetch_fund_disclosures,
    find_issuer,
    normalize_name,
    summarize_viewer_landing,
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

    def test_exact_legal_entity_match_ignores_similarly_named_affiliate(self):
        rows = [
            {"corp_code": "00123456", "corp_name": "삼성자산운용(주)", "stock_code": ""},
            {"corp_code": "00999999", "corp_name": "삼성자산운용대체투자(주)", "stock_code": ""},
        ]
        corp = find_issuer(rows, "삼성자산운용")
        self.assertEqual(corp["corp_code"], "00123456")

    def test_refuses_duplicate_exact_issuer_matches(self):
        rows = [
            {"corp_code": "00123456", "corp_name": "삼성자산운용(주)", "stock_code": ""},
            {"corp_code": "00999999", "corp_name": "삼성자산운용", "stock_code": ""},
        ]
        with self.assertRaisesRegex(RuntimeError, "Multiple DART corp_code matches"):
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

    def test_extracts_dart_viewer_parameters_for_matching_receipt(self):
        html = "viewDoc('20261202000001', '20261202000099', '1', '0', '0', 'dart3.xsd', '');"
        found = extract_viewer_requests(html, "20261202000001")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["dcmNo"], "20261202000099")
        self.assertEqual(found[0]["dtd"], "dart3.xsd")
        self.assertEqual(found[0]["tocNo"], "")

    def test_extracts_seventh_dart_viewer_argument(self):
        html = 'viewDoc("20261202000001", "11673176", "1", "622", "3930", "dart4.xsd", "");'
        found = extract_viewer_requests(html, "20261202000001")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["dcmNo"], "11673176")
        self.assertEqual(found[0]["offset"], "622")
        self.assertEqual(found[0]["length"], "3930")
        self.assertEqual(found[0]["dtd"], "dart4.xsd")
        self.assertEqual(found[0]["tocNo"], "")

    def test_viewer_parameter_extraction_ignores_other_receipts(self):
        html = "viewDoc('20261202000002', '20261202000098', '1', '0', '0', 'dart3.xsd');"
        self.assertEqual(extract_viewer_requests(html, "20261202000001"), [])

    def test_viewer_landing_diagnostics_capture_markup_shape_with_bounded_snippets(self):
        html = '<script>openViewer("/report/viewer.do?rcpNo=20261202000001")</script><iframe id="doc" src="/report/viewer.do?rcpNo=20261202000001"></iframe>'
        diagnostics = summarize_viewer_landing(html)
        self.assertEqual(diagnostics["html_length"], len(html))
        self.assertEqual(diagnostics["viewer.do_count"], 2)
        self.assertEqual(diagnostics["iframe_count"], 2)
        self.assertTrue(any(item["token"] == "viewer.do" for item in diagnostics["snippets"]))
        self.assertTrue(any(item["token"] == "viewDoc" and "openViewer" in item["text"] for item in diagnostics["snippets"]) is False or diagnostics["viewDoc_count"] > 0)
        self.assertEqual(diagnostics["iframe_sources"], ["/report/viewer.do?rcpNo=20261202000001"])
        self.assertEqual(diagnostics["viewer_urls"], ["/report/viewer.do?rcpNo=20261202000001"])

    def test_original_document_identity_requires_fund_name_or_ticker(self):
        self.assertTrue(document_matches_sample("투자신탁명: KODEX 200"))
        self.assertTrue(document_matches_sample("종목코드 069500"))
        self.assertFalse(document_matches_sample("증권신고서(집합투자증권)"))

    @patch("verify_dart_fund_disclosures.requests.get")
    def test_surfaces_open_dart_xml_error_instead_of_bad_zip(self, get):
        response = FakeResponse({})
        response.content = b'<?xml version="1.0"?><result><status>014</status><message>File does not exist</message></result>'
        response.headers = {"Content-Type": "application/xml"}
        get.return_value = response
        with self.assertRaisesRegex(RuntimeError, "status=014.*File does not exist"):
            fetch_document_text("key", "20261202000001")

    @patch("verify_dart_fund_disclosures.requests.get")
    def test_downloads_and_reads_original_document_zip(self, get):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("document.xml", "<root>KODEX 200</root>")
        get.return_value = FakeResponse({})
        get.return_value.content = buffer.getvalue()
        text = fetch_document_text("key", "20261202000001")
        self.assertIn("KODEX 200", text)
        self.assertEqual(get.call_args.kwargs["params"]["rcept_no"], "20261202000001")

    @patch("verify_dart_fund_disclosures.requests.get")
    def test_marks_sample_search_truncated_after_page_limit(self, get):
        get.return_value = FakeResponse({"status": "000", "total_page": 2, "list": [{"rcept_no": "1"}]})
        rows, truncated = fetch_fund_disclosures("key", "00123456", "G001", max_pages=1)
        self.assertEqual(len(rows), 1)
        self.assertTrue(truncated)


if __name__ == "__main__":
    unittest.main()
