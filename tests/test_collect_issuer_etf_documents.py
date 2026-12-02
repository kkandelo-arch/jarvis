import unittest

from collect_issuer_etf_documents import parse_hanaro_library


class HanaroDocumentIndexTests(unittest.TestCase):
    def setUp(self):
        self.products = {
            "293180": {
                "ticker": "293180",
                "isin": "KR7293180009",
                "name": "HANARO 200",
                "issuer": "엔에이치아문디자산운용(주)",
            }
        }

    def test_matches_ticker_and_name_and_indexes_three_official_documents(self):
        html = """
        <section>
          <h4>HANARO 200</h4>
          <div>종목코드 : 293180 개인연금 퇴직연금</div>
          <a href="/_upload/public/fund/trust.pdf">집합투자규약 파일받기</a>
          <a href="/_upload/public/fund/prospectus.pdf">투자설명서 파일받기</a>
          <a href="/_upload/public/fund/simple.pdf">간이투자설명서 파일받기</a>
        </section>
        """
        result = parse_hanaro_library(html, self.products, "2026-12-02T00:00:00+00:00")
        self.assertEqual(result["found_count"], 1)
        record = result["records"][0]
        self.assertEqual(record["ticker"], "293180")
        self.assertEqual(record["source_status"], "document_links_verified")
        self.assertEqual(
            {x["document_type"] for x in record["documents"]},
            {"trust_agreement", "prospectus", "simplified_prospectus"},
        )
        self.assertTrue(all(x["url"].startswith("https://www.hanaroetf.com/") for x in record["documents"]))
        self.assertEqual(record["document_content_status"], "not_fetched")

    def test_rejects_name_mismatch_for_same_ticker(self):
        html = """
        <section>
          <h4>HANARO 다른상품</h4>
          <div>종목코드 : 293180</div>
          <a href="/trust.pdf">집합투자규약 파일받기</a>
        </section>
        """
        result = parse_hanaro_library(html, self.products)
        self.assertEqual(result["found_count"], 0)
        self.assertEqual(result["errors"][0]["error"], "product_name_mismatch")

    def test_rejects_non_official_document_host(self):
        html = """
        <section>
          <h4>HANARO 200</h4>
          <div>종목코드 : 293180</div>
          <a href="https://example.com/trust.pdf">집합투자규약 파일받기</a>
          <a href="/prospectus.pdf">투자설명서 파일받기</a>
          <a href="/simple.pdf">간이투자설명서 파일받기</a>
        </section>
        """
        result = parse_hanaro_library(html, self.products)
        self.assertEqual(result["found_count"], 1)
        self.assertEqual(result["records"][0]["source_status"], "partial")
        self.assertEqual(result["errors"][0]["error"], "non_official_document_domain")


if __name__ == "__main__":
    unittest.main()
