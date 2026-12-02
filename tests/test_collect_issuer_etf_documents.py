import json
import tempfile
import unittest
from pathlib import Path

from collect_issuer_etf_documents import load_hanaro_targets, parse_hanaro_library


class HanaroDocumentIndexTests(unittest.TestCase):
    def setUp(self):
        self.products = {
            "293180": {
                "ticker": "293180",
                "isin": "KR7293180006",
                "name": "HANARO 200",
                "issuer": "엔에이치아문디자산운용(주)",
            }
        }


    def test_loads_current_krx_master_etfs_schema_and_checks_isin(self):
        master = {
            "etfs": [
                {"ticker": "293180", "isin": "KR7293180006"},
            ]
        }
        details = {
            "scope": "full_current_krx_etf_population",
            "master_count": 1,
            "verified_count": 1,
            "unverified_count": 0,
            "error_count": 0,
            "records": [
                {
                    "ticker": "293180",
                    "isin": "KR7293180006",
                    "name": "HANARO 200",
                    "issuer": "엔에이치아문디자산운용(주)",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            master_path = Path(directory) / "master.json"
            details_path = Path(directory) / "details.json"
            master_path.write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
            details_path.write_text(json.dumps(details, ensure_ascii=False), encoding="utf-8")
            targets = load_hanaro_targets(master_path, details_path)
        self.assertEqual(set(targets), {"293180"})

    def test_rejects_master_detail_isin_mismatch(self):
        master = {"etfs": [{"ticker": "293180", "isin": "KR7293180006"}]}
        details = {
            "scope": "full_current_krx_etf_population",
            "master_count": 1,
            "verified_count": 1,
            "unverified_count": 0,
            "error_count": 0,
            "records": [{
                "ticker": "293180", "isin": "KR7000000000",
                "name": "HANARO 200", "issuer": "엔에이치아문디자산운용(주)",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            master_path = Path(directory) / "master.json"
            details_path = Path(directory) / "details.json"
            master_path.write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
            details_path.write_text(json.dumps(details, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                load_hanaro_targets(master_path, details_path)


    def test_rejects_partial_or_error_containing_product_population(self):
        master = {"etfs": [{"ticker": "293180", "isin": "KR7293180006"}]}
        details = {
            "scope": "full_current_krx_etf_population",
            "master_count": 1,
            "verified_count": 1,
            "unverified_count": 0,
            "error_count": 1,
            "records": [{
                "ticker": "293180", "isin": "KR7293180006",
                "name": "HANARO 200", "issuer": "엔에이치아문디자산운용(주)",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            master_path = Path(directory) / "master.json"
            details_path = Path(directory) / "details.json"
            master_path.write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
            details_path.write_text(json.dumps(details, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "error-free"):
                load_hanaro_targets(master_path, details_path)

    def test_rejects_different_master_and_detail_ticker_sets(self):
        master = {"etfs": [{"ticker": "293180", "isin": "KR7293180006"}]}
        details = {
            "scope": "full_current_krx_etf_population",
            "master_count": 1,
            "verified_count": 1,
            "unverified_count": 0,
            "error_count": 0,
            "records": [{
                "ticker": "000000", "isin": "KR7000000000",
                "name": "OTHER", "issuer": "엔에이치아문디자산운용(주)",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            master_path = Path(directory) / "master.json"
            details_path = Path(directory) / "details.json"
            master_path.write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
            details_path.write_text(json.dumps(details, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ticker sets differ"):
                load_hanaro_targets(master_path, details_path)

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
