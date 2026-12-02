import unittest
from collect_samsung_issuer_etf_documents import parse_samsung_library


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
