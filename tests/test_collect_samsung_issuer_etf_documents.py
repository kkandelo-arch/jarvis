import unittest
from unittest.mock import patch
from collect_samsung_issuer_etf_documents import parse_samsung_library, parse_samsung_product_page, verify_pdf_url


class SamsungLibraryTests(unittest.TestCase):
    def setUp(self):
        self.products = {"069500": {
            "ticker": "069500", "isin": "KR7069500007",
            "name": "KODEX 200", "issuer": "삼성자산운용(주)",
        }}

    def test_matches_krx_identity_and_three_document_columns(self):
        html = """
        <table>
          <tr><th>종목명</th><th>집합투자규약</th><th>투자설명서</th><th>간이 투자설명서</th></tr>
          <tr><td>KODEX 200 개인 퇴직 069500</td>
            <td><a href="/docs/trust.pdf">다운받기</a></td>
            <td><a href="/docs/prospectus.pdf">다운받기</a></td>
            <td><a href="/docs/simple.pdf">다운받기</a></td></tr>
        </table>
        """
        result = parse_samsung_library(html, self.products, "2026-12-02")
        self.assertEqual(result["found_count"], 1)
        record = result["records"][0]
        self.assertTrue(record["identity_match"])
        self.assertEqual(record["source_status"], "document_links_verified")
        self.assertEqual({x["document_type"] for x in record["documents"]},
                         {"trust_agreement", "prospectus", "simplified_prospectus"})
        self.assertTrue(all(x["url"].startswith("https://www.samsungfund.com/") for x in record["documents"]))


    def test_product_page_indexes_three_verified_document_links(self):
        html = """
        <html><body>
          <h1>KODEX 200</h1><div>종목코드 : 069500</div>
          <a href="/docs/rules.pdf">집합투자규약</a>
          <a href="/docs/prospectus.pdf">투자설명서</a>
          <a href="/docs/simple.pdf">간이투자설명서</a>
        </body></html>
        """
        result = parse_samsung_product_page(html, self.products, "2026-12-02")
        self.assertEqual(result["found_count"], 1)
        record = result["records"][0]
        self.assertEqual(record["source_status"], "document_links_verified")
        self.assertEqual({x["document_type"] for x in record["documents"]},
                         {"trust_agreement", "prospectus", "simplified_prospectus"})


    def test_pdf_endpoint_requires_real_pdf_signature(self):
        class FakeResponse:
            status_code = 200
            headers = {"Content-Type": "application/pdf"}
            def raise_for_status(self):
                return None
            def iter_content(self, chunk_size):
                yield b"%PDF-1.7"
            def close(self):
                return None
        with patch("collect_samsung_issuer_etf_documents.requests.get", return_value=FakeResponse()):
            result = verify_pdf_url("https://www.samsungfund.com/docs/test.pdf")
        self.assertTrue(result["pdf_signature_verified"])
        self.assertEqual(result["http_status"], 200)

    def test_pdf_endpoint_rejects_html_response(self):
        class FakeResponse:
            status_code = 200
            headers = {"Content-Type": "text/html"}
            def raise_for_status(self):
                return None
            def iter_content(self, chunk_size):
                yield b"<html"
            def close(self):
                return None
        with patch("collect_samsung_issuer_etf_documents.requests.get", return_value=FakeResponse()):
            with self.assertRaises(ValueError):
                verify_pdf_url("https://www.samsungfund.com/docs/test.pdf")

    def test_rejects_wrong_ticker_even_if_name_matches(self):
        html = """
        <table><tr><th>종목명</th><th>집합투자규약</th><th>투자설명서</th><th>간이투자설명서</th></tr>
        <tr><td>KODEX 200 123456</td><td><a href="/a.pdf">다운받기</a></td>
        <td><a href="/b.pdf">다운받기</a></td><td><a href="/c.pdf">다운받기</a></td></tr></table>
        """
        result = parse_samsung_library(html, self.products)
        self.assertEqual(result["found_count"], 0)

    def test_rejects_external_document_host(self):
        html = """
        <table><tr><th>종목명</th><th>집합투자규약</th><th>투자설명서</th><th>간이투자설명서</th></tr>
        <tr><td>KODEX 200 069500</td><td><a href="https://example.com/a.pdf">다운받기</a></td>
        <td><a href="/b.pdf">다운받기</a></td><td><a href="/c.pdf">다운받기</a></td></tr></table>
        """
        result = parse_samsung_library(html, self.products)
        self.assertEqual(result["found_count"], 1)
        self.assertEqual(result["records"][0]["source_status"], "partial")
        self.assertEqual(result["error_count"], 1)


if __name__ == "__main__":
    unittest.main()
