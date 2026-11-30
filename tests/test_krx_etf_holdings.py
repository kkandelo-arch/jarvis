import unittest
from datetime import datetime
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import pandas as pd

import krx_etf_holdings as adapter
from krx_etf_holdings import fetch_krx_etf_holdings


class KRXETFHoldingsAdapterTests(unittest.TestCase):
    def _session(self, authenticated=True, valid=True):
        session = Mock()
        session.is_authenticated = authenticated
        session.is_valid.return_value = valid
        return session

    def test_requires_authenticated_upstream_session_and_normalizes_pdf(self):
        frame = pd.DataFrame(
            {"구성종목명": ["삼성전자", "SK하이닉스"], "금액": ["600,000", "400,000"], "계약수": [10, 5]},
            index=["5930", "000660"],
        )
        with patch("krx_etf_holdings.get_session", return_value=self._session()) as auth, \
             patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file", return_value=frame) as fetch:
            result = fetch_krx_etf_holdings(
                "069500", today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul"))
            )
        auth.assert_called_once()
        fetch.assert_called_once_with("069500", "20261130")
        self.assertEqual(list(result.index), ["005930", "000660"])
        self.assertEqual(result["금액"].tolist(), [600000, 400000])
        self.assertEqual(result.attrs["source_type"], "KRX_PDF")
        self.assertTrue(result.attrs["full_list"])
        self.assertEqual(result.attrs["row_count"], 2)
        self.assertEqual(result.attrs["as_of"], "2026-11-30")

    def test_fails_fast_when_no_authenticated_session_exists(self):
        with patch("krx_etf_holdings.get_session", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "인증 세션이 없습니다"):
                fetch_krx_etf_holdings("069500")

    def test_rejects_session_that_is_not_authenticated(self):
        with patch("krx_etf_holdings.get_session", return_value=self._session(authenticated=False)):
            with self.assertRaisesRegex(RuntimeError, "인증 완료 상태"):
                fetch_krx_etf_holdings("069500")

    def test_rejects_expired_session(self):
        with patch("krx_etf_holdings.get_session", return_value=self._session(valid=False)):
            with self.assertRaisesRegex(RuntimeError, "세션이 만료"):
                fetch_krx_etf_holdings("069500")

    def test_tries_previous_calendar_day_when_latest_is_empty(self):
        frame = pd.DataFrame({"금액": [100], "구성종목명": ["삼성전자"]}, index=["005930"])
        with patch("krx_etf_holdings.get_session", return_value=self._session()), \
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
        with patch("krx_etf_holdings.get_session", return_value=self._session()), \
             patch("krx_etf_holdings.stock.get_etf_portfolio_deposit_file", return_value=pd.DataFrame()):
            frame, diagnostics = fetch_krx_etf_holdings(
                "069500", lookback_days=2,
                today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul")),
                return_diagnostics=True,
            )
        self.assertIsNone(frame)
        self.assertEqual(diagnostics["auth"], "authenticated")
        self.assertEqual(diagnostics["empty_dates"], ["20261130", "20261129"])
        self.assertEqual(diagnostics["error_count"], 0)


if __name__ == "__main__":
    unittest.main()
