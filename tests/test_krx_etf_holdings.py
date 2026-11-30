import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from krx_etf_holdings import fetch_krx_etf_holdings


class KRXETFHoldingsAdapterTests(unittest.TestCase):
    def test_normalizes_latest_pdf_and_marks_complete_provenance(self):
        frame = pd.DataFrame(
            {"구성종목명": ["삼성전자", "SK하이닉스"], "금액": ["600,000", "400,000"], "계약수": [10, 5]},
            index=["5930", "000660"],
        )
        with patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file", return_value=frame) as fetch:
            result = fetch_krx_etf_holdings("069500", today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul")))
        fetch.assert_called_once_with("069500", "20261130")
        self.assertEqual(list(result.index), ["005930", "000660"])
        self.assertEqual(result["금액"].tolist(), [600000, 400000])
        self.assertEqual(result.attrs["source_type"], "KRX_PDF")
        self.assertTrue(result.attrs["full_list"])
        self.assertEqual(result.attrs["row_count"], 2)
        self.assertEqual(result.attrs["as_of"], "2026-11-30")

    def test_tries_previous_calendar_day_when_latest_is_empty(self):
        frame = pd.DataFrame({"금액": [100], "구성종목명": ["삼성전자"]}, index=["005930"])
        with patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file", side_effect=[pd.DataFrame(), frame]) as fetch:
            result = fetch_krx_etf_holdings("069500", lookback_days=2,
                today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul")))
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(fetch.call_args_list[1].args, ("069500", "20261129"))
        self.assertEqual(result.attrs["as_of"], "2026-11-29")

    def test_returns_none_when_no_official_pdf_is_available(self):
        with patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file", return_value=pd.DataFrame()):
            self.assertIsNone(fetch_krx_etf_holdings("069500", lookback_days=2,
                today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul"))))


if __name__ == "__main__":
    unittest.main()
