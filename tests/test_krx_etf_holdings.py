import os
import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

import krx_etf_holdings as adapter
from krx_etf_holdings import fetch_krx_etf_holdings


class KRXETFHoldingsAdapterTests(unittest.TestCase):
    def setUp(self):
        adapter._KRX_LOGIN_DONE = False

    def tearDown(self):
        adapter._KRX_LOGIN_DONE = False

    def test_authenticates_before_fetching_and_normalizes_latest_pdf(self):
        frame = pd.DataFrame(
            {"구성종목명": ["삼성전자", "SK하이닉스"], "금액": ["600,000", "400,000"], "계약수": [10, 5]},
            index=["5930", "000660"],
        )
        with patch.dict(os.environ, {"KRX_ID": "test-id", "KRX_PW": "test-pw"}), \
             patch("krx_etf_holdings.login", return_value=True) as login, \
             patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file", return_value=frame) as fetch:
            result = fetch_krx_etf_holdings(
                "069500", today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul"))
            )
        login.assert_called_once_with("test-id", "test-pw")
        fetch.assert_called_once_with("069500", "20261130")
        self.assertEqual(list(result.index), ["005930", "000660"])
        self.assertEqual(result["금액"].tolist(), [600000, 400000])
        self.assertEqual(result.attrs["source_type"], "KRX_PDF")
        self.assertTrue(result.attrs["full_list"])
        self.assertEqual(result.attrs["row_count"], 2)
        self.assertEqual(result.attrs["as_of"], "2026-11-30")

    def test_fails_fast_without_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "KRX_ID/KRX_PW"):
                fetch_krx_etf_holdings("069500")

    def test_login_failure_is_not_misreported_as_missing_pdf(self):
        with patch.dict(os.environ, {"KRX_ID": "test-id", "KRX_PW": "bad"}), \
             patch("krx_etf_holdings.login", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "KRX 로그인 실패"):
                fetch_krx_etf_holdings("069500")

    def test_tries_previous_calendar_day_when_latest_is_empty(self):
        frame = pd.DataFrame({"금액": [100], "구성종목명": ["삼성전자"]}, index=["005930"])
        with patch.dict(os.environ, {"KRX_ID": "test-id", "KRX_PW": "test-pw"}), \
             patch("krx_etf_holdings.login", return_value=True), \
             patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file",
                   side_effect=[pd.DataFrame(), frame]) as fetch:
            result = fetch_krx_etf_holdings(
                "069500", lookback_days=2,
                today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul"))
            )
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(fetch.call_args_list[1].args, ("069500", "20261129"))
        self.assertEqual(result.attrs["as_of"], "2026-11-29")

    def test_returns_diagnostics_when_all_dates_have_no_pdf(self):
        with patch.dict(os.environ, {"KRX_ID": "test-id", "KRX_PW": "test-pw"}), \
             patch("krx_etf_holdings.login", return_value=True), \
             patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file", return_value=pd.DataFrame()):
            frame, diagnostics = fetch_krx_etf_holdings(
                "069500", lookback_days=2,
                today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul")),
                return_diagnostics=True,
            )
        self.assertIsNone(frame)
        self.assertEqual(diagnostics["empty_dates"], ["20261130", "20261129"])
        self.assertEqual(diagnostics["error_count"], 0)


if __name__ == "__main__":
    unittest.main()
