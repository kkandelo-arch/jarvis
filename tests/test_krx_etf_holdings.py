import unittest
from datetime import datetime
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import pandas as pd

from krx_etf_holdings import fetch_krx_etf_holdings, latest_etf_trading_dates


class KRXETFHoldingsAdapterTests(unittest.TestCase):
    def _session(self, authenticated=True, valid=True):
        session = Mock()
        session.is_authenticated = authenticated
        session.is_valid.return_value = valid
        return session

    def _patch_auth(self, authenticated=True, valid=True):
        return patch(
            "krx_etf_holdings.get_session",
            return_value=self._session(authenticated, valid),
        )

    def test_fetches_one_pdf_for_supplied_latest_trade_date(self):
        frame = pd.DataFrame(
            {
                "COMPST_ISU_CD": ["KR7005930003", "KR7000660001"],
                "COMPST_ISU_NM": ["삼성전자", "SK하이닉스"],
                "VALU_AMT": ["600,000", "400,000"],
                "COMPST_ISU_CU1_SHRS": ["1,000", "500"],
            }
        )
        with (
            self._patch_auth(),
            patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"),
            patch("krx_etf_holdings.PDF") as pdf,
        ):
            pdf.return_value.fetch.return_value = frame
            result, diagnostics = fetch_krx_etf_holdings(
                "069500",
                trade_date="20261130",
                return_diagnostics=True,
                today=datetime(2026, 11, 30, tzinfo=ZoneInfo("Asia/Seoul")),
            )
        pdf.return_value.fetch.assert_called_once_with("20261130", "KR7069500007")
        self.assertEqual(result["금액"].tolist(), [600000, 400000])
        self.assertEqual(list(result.index), ["005930", "000660"])
        self.assertEqual(result.attrs["source_type"], "KRX_PDF")
        self.assertEqual(result.attrs["as_of"], "2026-11-30")
        self.assertEqual(result.attrs["weight_source"], "VALU_AMT")
        self.assertIn("CU 기준 바스켓", result.attrs["data_definition"])
        self.assertEqual(diagnostics["trading_days_checked"], 1)

    def test_uses_official_constituent_ratio_when_evaluation_amounts_are_missing(self):
        frame = pd.DataFrame({
            "COMPST_ISU_CD": ["KR7005930003", "KR7000660001"],
            "COMPST_ISU_NM": ["삼성전자", "SK하이닉스"],
            "VALU_AMT": ["-", "-"],
            "COMPST_RTO": ["40.0", "30.0"],
        })
        with (
            self._patch_auth(),
            patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"),
            patch("krx_etf_holdings.PDF") as pdf,
        ):
            pdf.return_value.fetch.return_value = frame
            result, diagnostics = fetch_krx_etf_holdings(
                "069500", trade_date="20261130", return_diagnostics=True
            )
        self.assertEqual(result["정규화비중"].tolist(), [0.4, 0.3])
        self.assertEqual(result.attrs["weight_source"], "COMPST_RTO")
        self.assertEqual(result.attrs["weight_sum"], 0.7)
        self.assertEqual(result.attrs["weight_coverage_pct"], 70.0)
        self.assertEqual(diagnostics["status"], "성공")

    def test_reports_missing_weights_without_fabricating_zero_weights(self):
        frame = pd.DataFrame({
            "COMPST_ISU_CD": ["KR7005930003"],
            "COMPST_ISU_NM": ["삼성전자"],
            "VALU_AMT": ["-"],
            "COMPST_RTO": ["-"],
        })
        with (
            self._patch_auth(),
            patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"),
            patch("krx_etf_holdings.PDF") as pdf,
        ):
            pdf.return_value.fetch.return_value = frame
            result, diagnostics = fetch_krx_etf_holdings(
                "069500", trade_date="20261130", return_diagnostics=True
            )
        self.assertIsNone(result)
        self.assertEqual(diagnostics["status"], "구성비중·평가금액 미제공")
        self.assertEqual(diagnostics["amount_rows"], 0)
        self.assertEqual(diagnostics["ratio_rows"], 0)
    def test_uses_shared_open_api_date_lookup_and_stops_when_all_found(self):
        first = pd.DataFrame({"name": ["ETF A", "ETF B"]}, index=["069500", "102110"])
        with patch("krx_etf_holdings.fetch_etf_daily_trade", return_value=first) as api:
            result = latest_etf_trading_dates(
                ["069500", "102110"], today=datetime(2026, 11, 30), max_calendar_days=10
            )
        self.assertEqual(result, {"069500": "20261130", "102110": "20261130"})
        api.assert_called_once()

    def test_resolves_older_date_only_for_ticker_not_traded_on_latest_day(self):
        latest = pd.DataFrame({"name": ["ETF A"]}, index=["069500"])
        prior = pd.DataFrame({"name": ["ETF A", "ETF B"]}, index=["069500", "102110"])
        with patch(
            "krx_etf_holdings.fetch_etf_daily_trade", side_effect=[latest, prior]
        ) as api:
            result = latest_etf_trading_dates(
                ["069500", "102110"], today=datetime(2026, 11, 30), max_calendar_days=10
            )
        self.assertEqual(result, {"069500": "20261130", "102110": "20261127"})
        self.assertEqual(api.call_count, 2)

    def test_rejects_stale_open_api_payload_date(self):
        stale = pd.DataFrame({"기준일": ["20261129"], "name": ["ETF A"]}, index=["069500"])
        correct = pd.DataFrame({"기준일": ["20261127"], "name": ["ETF A"]}, index=["069500"])
        with patch("krx_etf_holdings.fetch_etf_daily_trade", side_effect=[stale, correct]) as api:
            result = latest_etf_trading_dates(["069500"], today=datetime(2026, 11, 30), max_calendar_days=4)
        self.assertEqual(result, {"069500": "20261127"})
        self.assertEqual(api.call_count, 2)

    def test_does_not_repeat_date_lookup_when_batch_resolution_was_empty(self):
        with (
            self._patch_auth(),
            patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"),
            patch("krx_etf_holdings.latest_etf_trading_dates", side_effect=AssertionError("duplicate lookup")),
            patch("krx_etf_holdings.PDF") as pdf,
        ):
            frame, diagnostics = fetch_krx_etf_holdings(
                "069500", trade_date=None, resolve_trade_date=False, return_diagnostics=True
            )
        self.assertIsNone(frame)
        self.assertEqual(diagnostics["status"], "최근 거래일 확인 실패")
        pdf.return_value.fetch.assert_not_called()
    def test_returns_no_date_after_bounded_calendar_scan(self):
        with patch("krx_etf_holdings.fetch_etf_daily_trade", return_value=pd.DataFrame()) as api:
            result = latest_etf_trading_dates(
                ["069500"], today=datetime(2026, 11, 30), max_calendar_days=3
            )
        self.assertEqual(result, {})
        self.assertEqual(api.call_count, 1)

    def test_missing_authenticated_session_continues_without_login(self):
        # 2026-12-25 KRX 회원 정보 파기 대비: 로그인 세션이 없어도 멈추지 않고 비로그인으로 진행한다.
        from unittest import mock
        import krx_etf_holdings

        with mock.patch.object(krx_etf_holdings, "get_session", return_value=None):
            with mock.patch.object(krx_etf_holdings, "_install_default_timeout") as install_timeout:
                self.assertIsNone(krx_etf_holdings._ensure_krx_login())
        install_timeout.assert_called_once_with(15)

    def test_rejects_session_that_is_not_authenticated(self):
        with self._patch_auth(authenticated=False):
            with self.assertRaisesRegex(RuntimeError, "인증 완료 상태"):
                fetch_krx_etf_holdings("069500", trade_date="20261130")

    def test_rejects_expired_session(self):
        with self._patch_auth(valid=False):
            with self.assertRaisesRegex(RuntimeError, "세션이 만료"):
                fetch_krx_etf_holdings("069500", trade_date="20261130")

    def test_surfaces_ticker_mapping_failure(self):
        with (
            self._patch_auth(),
            patch("krx_etf_holdings.get_etx_isin", side_effect=KeyError("0183J0")),
            patch("krx_etf_holdings._load_ticker_records", return_value=[]),
        ):
            with self.assertRaisesRegex(RuntimeError, "종목코드 매핑 실패"):
                fetch_krx_etf_holdings("0183J0", trade_date="20261130")

    def test_does_not_query_pdf_if_no_recent_trade_date_found(self):
        with (
            self._patch_auth(),
            patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"),
            patch("krx_etf_holdings.latest_etf_trading_dates", return_value={}),
            patch("krx_etf_holdings.PDF") as pdf,
        ):
            frame, diagnostics = fetch_krx_etf_holdings(
                "069500", return_diagnostics=True
            )
        self.assertIsNone(frame)
        self.assertEqual(diagnostics["status"], "최근 거래일 확인 실패")
        pdf.return_value.fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
