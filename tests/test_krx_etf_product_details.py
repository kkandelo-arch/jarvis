import unittest
from unittest.mock import patch

from datetime import datetime, timezone

from collect_krx_etf_product_details import fetch_product_detail, is_fresh, parse_product_detail


SAMPLE_HTML = """
<table>
<tr><th>한글명</th><td>KODEX 200</td><th>영문명</th><td>KODEX 200</td></tr>
<tr><th>표준코드</th><td>KR7069500007</td><th>종목코드</th><td>069500</td></tr>
<tr><th>상장일</th><td>2002-10-14</td><th>펀드형태</th><td>수익증권형</td></tr>
<tr><th>기초지수명</th><td>코스피 200</td><th>추적배수</th><td>일반 (1)</td></tr>
<tr><th>자산운용사</th><td>삼성자산운용(주)</td><th>총보수(%)</th><td>0.15</td></tr>
<tr><th>과세유형</th><td>비과세</td><th>홈페이지</th><td>http://www.kodex.com</td></tr>
<tr><th>기본 정보</th><td>1좌당 순자산가치의 변동률을 KOSPI200과 유사하도록 운용합니다.</td></tr>
<tr><th>투자유의사항</th><td>거래 및 투자 위험을 확인합니다.</td></tr>
</table>
"""


class FakeResponse:
    text = SAMPLE_HTML

    def raise_for_status(self):
        return None


class FakeSession:
    def get(self, url, headers, timeout):
        self.url = url
        return FakeResponse()


class KRXETFProductDetailTests(unittest.TestCase):
    def test_parses_official_product_fields_and_tracking_multiple(self):
        result = parse_product_detail(SAMPLE_HTML)
        self.assertEqual(result["name"], "KODEX 200")
        self.assertEqual(result["ticker"], "069500")
        self.assertEqual(result["isin"], "KR7069500007")
        self.assertEqual(result["fund_type"], "수익증권형")
        self.assertEqual(result["underlying_index"], "코스피 200")
        self.assertEqual(result["tracking_multiple"], 1.0)
        self.assertEqual(result["issuer"], "삼성자산운용(주)")
        self.assertIn("KOSPI200", result["product_description"])

    def test_fetch_requires_exact_ticker_and_isin_identity(self):
        session = FakeSession()
        result = fetch_product_detail(
            session,
            {"ticker": "069500", "isin": "KR7069500007"},
        )
        self.assertEqual(result["source_status"], "live_verified")
        self.assertIn("isuCd=KR7069500007", result["source_url"])

    def test_reuses_only_fresh_verified_record_for_same_isin(self):
        record = {
            "ticker": "069500",
            "isin": "KR7069500007",
            "source_status": "live_verified",
            "source_checked_at": datetime.now(timezone.utc).isoformat(),
        }
        self.assertTrue(is_fresh(record, {"ticker": "069500", "isin": "KR7069500007"}, 30))
        self.assertFalse(is_fresh(record, {"ticker": "069500", "isin": "KR7069509999"}, 30))
        self.assertFalse(is_fresh({**record, "source_status": "stale_previous_verified"},
                                  {"ticker": "069500", "isin": "KR7069500007"}, 30))

    def test_fetch_rejects_identity_mismatch(self):
        with patch("collect_krx_etf_product_details.parse_product_detail") as parse:
            parse.return_value = {
                "name": "Other ETF",
                "ticker": "000000",
                "isin": "KR7000000000",
                "fund_type": "수익증권형",
                "underlying_index": "Index",
            }
            with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
                fetch_product_detail(
                    FakeSession(),
                    {"ticker": "069500", "isin": "KR7069500007"},
                )


if __name__ == "__main__":
    unittest.main()
