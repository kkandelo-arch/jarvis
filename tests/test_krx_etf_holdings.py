import unittest
from datetime import datetime
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import pandas as pd

from krx_etf_holdings import fetch_krx_etf_holdings


class KRXETFHoldingsAdapterTests(unittest.TestCase):
    def _session(self, authenticated=True, valid=True):
        session = Mock()
        session.is_authenticated = authenticated
        session.is_valid.return_value = valid
        return session

    def _patch_auth(self, authenticated=True, valid=True):
        return patch("krx_etf_holdings.get_session",
                     return_value=self._session(authenticated, valid))

    def _patch_dates(self, dates=("20261130", "20261127")):
        return patch("krx_etf_holdings._listing_and_trading_dates",
                     return_value=("2026-01-15", list(dates)))

    def test_fetches_raw_pdf_using_resolved_isin_and_listing_date(self):
        frame = pd.DataFrame(
            {"COMPST_ISU_CD": ["KR7005930003", "KR7000660001"],
             "COMPST_ISU_NM": ["삼성전자", "SK하이닉스"],
             "VALU_AMT": ["600,000", "400,000"], "COMPST_ISU_CU1_SHRS": [10, 5]},
        )
        with self._patch_auth(), self._patch_dates(("20261130",)), \
             patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007") as isin, \
             patch("krx_etf_holdings.PDF") as pdf:
            pdf.return_value.fetch.return_value = frame
            result = fetch_krx_etf_holdings(
                "069500", today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul"))
            )
        isin.assert_called_once_with("069500")
        pdf.return_value.fetch.assert_called_once_with("20261130", "KR7069500007")
        self.assertEqual(result["금액"].tolist(), [600000, 400000])
        self.assertEqual(list(result.index), ["005930", "000660"])
        self.assertEqual(result.attrs["source_type"], "KRX_PDF")
        self.assertEqual(result.attrs["etf_isin"], "KR7069500007")
        self.assertEqual(result.attrs["listing_date"], "2026-01-15")

    def test_fails_fast_when_no_authenticated_session_exists(self):
        with patch("krx_etf_holdings.get_session", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "인증 세션이 없습니다"):
                fetch_krx_etf_holdings("069500")

    def test_rejects_session_that_is_not_authenticated(self):
        with self._patch_auth(authenticated=False):
            with self.assertRaisesRegex(RuntimeError, "인증 완료 상태"):
                fetch_krx_etf_holdings("069500")

    def test_rejects_expired_session(self):
        with self._patch_auth(valid=False):
            with self.assertRaisesRegex(RuntimeError, "세션이 만료"):
                fetch_krx_etf_holdings("069500")

    def test_surfaces_ticker_mapping_failure_instead_of_empty_pdf(self):
        with self._patch_auth(), \
             patch("krx_etf_holdings.get_etx_isin", side_effect=KeyError("0183J0")):
            with self.assertRaisesRegex(RuntimeError, "종목코드 매핑 실패"):
                fetch_krx_etf_holdings("0183J0")

    def test_uses_actual_trading_dates_and_falls_back_to_earlier_pdf(self):
        frame = pd.DataFrame({"COMPST_ISU_NM": ["삼성전자"],
                              "VALU_AMT": [100]}, index=["005930"])
        with self._patch_auth(), self._patch_dates(("20261130", "20261127")), \
             patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"), \
             patch("krx_etf_holdings.PDF") as pdf:
            pdf.return_value.fetch.side_effect = [pd.DataFrame(), frame]
            result = fetch_krx_etf_holdings(
                "069500", today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul"))
            )
        self.assertEqual(pdf.return_value.fetch.call_count, 2)
        self.assertEqual(pdf.return_value.fetch.call_args_list[1].args,
                         ("20261127", "KR7069500007"))
        self.assertEqual(result.attrs["as_of"], "2026-11-27")

    def test_prioritizes_month_end_trading_sessions_after_recent_dates(self):
        dates = [
            "20261130", "20261127", "20261126", "20261125", "20261124",
            "20261123", "20261030", "20261029", "20261028", "20261027",
            "20261026", "20261023",
        ]
        with (self._patch_auth(), self._patch_dates(tuple(dates)),
              patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"),
              patch("krx_etf_holdings.PDF") as pdf):
            pdf.return_value.fetch.return_value = pd.DataFrame()
            _, diagnostics = fetch_krx_etf_holdings(
                "069500", today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul")),
                return_diagnostics=True,
            )
        checked = [call.args[0] for call in pdf.return_value.fetch.call_args_list]
        self.assertEqual(checked[:5], dates[:5])
        self.assertIn("20261030", checked[5:])
        self.assertLess(checked.index("20261030"), checked.index("20261029"))
        self.assertEqual(diagnostics["last_checked_date"], dates[-1])

    def test_returns_diagnostics_after_searching_to_listing_date(self):
        with self._patch_auth(), self._patch_dates(("20261130", "20261127", "20260115")), \
             patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"), \
             patch("krx_etf_holdings.PDF") as pdf:
            pdf.return_value.fetch.return_value = pd.DataFrame()
            frame, diagnostics = fetch_krx_etf_holdings(
                "069500", today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul")),
                return_diagnostics=True,
            )
        self.assertIsNone(frame)
        self.assertEqual(diagnostics["ticker_mapping"], "matched")
        self.assertEqual(diagnostics["listing_date"], "2026-01-15")
        self.assertEqual(diagnostics["trading_days_checked"], 3)
        self.assertEqual(diagnostics["last_checked_date"], "20260115")
        self.assertEqual(diagnostics["error_count"], 0)


if __name__ == "__main__":
    unittest.main()
