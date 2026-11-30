import unittest
from unittest.mock import Mock, patch

from issuer_etf_holdings import get_issuer_holdings, ISSUER_PAGES


class IssuerHoldingsTests(unittest.TestCase):
    def test_unknown_fund_returns_no_issuer_override(self):
        date, frame = get_issuer_holdings("000000")
        self.assertIsNone(date)
        self.assertIsNone(frame)

    def test_rise_official_pages_cover_currently_unavailable_funds(self):
        for ticker in ("0218J0", "460660", "475350", "498610"):
            self.assertIn(ticker, ISSUER_PAGES)
            self.assertTrue(ISSUER_PAGES[ticker][0].startswith("https://riseetf.co.kr/"))

    def test_official_holdings_table_parses_names_codes_weights_and_date(self):
        html = """
        <div>구성종목 기준일 2026.11.28</div>
        <table>
          <thead><tr><th>번호</th><th>종목명</th><th>종목코드</th><th>수량(주)</th><th>보유비중(%)</th><th>평가금액(원)</th></tr></thead>
          <tbody>
            <tr><td>1</td><td>Apple Inc</td><td>US0378331005</td><td>10</td><td>60.0</td><td>600000</td></tr>
            <tr><td>2</td><td>Berkshire Hathaway Inc</td><td>US0846707026</td><td>5</td><td>40.0</td><td>400000</td></tr>
            <tr><td>3</td><td>설정현금액</td><td>CASH00000001</td><td>0</td><td>0</td><td>0</td></tr>
          </tbody>
        </table>
        """
        response = Mock()
        response.text = html
        response.raise_for_status = Mock()
        with patch("issuer_etf_holdings.requests.get", return_value=response) as get:
            as_of, frame = get_issuer_holdings("475350")
        get.assert_called_once()
        self.assertEqual(as_of, "2026-11-28")
        self.assertIn("US0378331005", frame.index)
        self.assertEqual(frame.loc["US0378331005", "name"], "Apple Inc")
        self.assertEqual(frame.loc["US0378331005", "금액"], 600000)
        self.assertEqual(frame.attrs["source"], "RISE 공식 구성종목")


if __name__ == "__main__":
    unittest.main()
