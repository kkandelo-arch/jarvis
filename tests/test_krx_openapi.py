import unittest
from unittest.mock import Mock

from krx_openapi import fetch_etf_daily_trade, fetch_stock_daily_trade, fetch_stock_basic_info


class KRXOpenAPITests(unittest.TestCase):
    def test_etf_daily_trade_uses_auth_header_and_normalizes_fields(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "OutBlock_1": [{
                "BAS_DD": "20261130",
                "ISU_CD": "069500",
                "ISU_NM": "KODEX 200",
                "TDD_CLSPRC": "50,000",
                "NAV": "49,950.25",
                "INVSTASST_NETASST_TOTAMT": "1,234,000,000",
                "LIST_SHRS": "24,680,000",
            }]
        }
        session = Mock()
        session.get.return_value = response

        frame = fetch_etf_daily_trade("20261130", api_key="test-key", session=session)

        session.get.assert_called_once()
        args, kwargs = session.get.call_args
        self.assertIn("etf_bydd_trd", args[0])
        self.assertEqual(kwargs["params"], {"basDd": "20261130"})
        self.assertEqual(kwargs["headers"], {"AUTH_KEY": "test-key"})
        self.assertEqual(frame.loc["069500", "종가"], 50000)
        self.assertEqual(frame.loc["069500", "NAV"], 49950.25)
        self.assertEqual(frame.loc["069500", "순자산총액"], 1234000000)


    def test_kospi_stock_daily_trade_uses_approved_market_endpoint(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"OutBlock_1": [{
            "BAS_DD": "20261130", "ISU_CD": "KR7005930003", "ISU_NM": "삼성전자",
            "MKT_NM": "KOSPI", "TDD_CLSPRC": "100,000", "ACC_TRDVOL": "1,234",
            "ACC_TRDVAL": "123,400,000", "MKTCAP": "600,000,000,000",
            "LIST_SHRS": "6,000,000,000",
        }]}
        session = Mock()
        session.get.return_value = response
        frame = fetch_stock_daily_trade("KOSPI", "20261130", api_key="test-key", session=session)
        self.assertIn("/sto/stk_bydd_trd", session.get.call_args.args[0])
        self.assertEqual(frame.loc["KR7005930003", "종가"], 100000)
        self.assertEqual(frame.loc["KR7005930003", "거래량"], 1234)

    def test_stock_basic_info_maps_isin_to_short_ticker(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"OutBlock_1": [{
            "ISU_CD": "KR7005930003", "ISU_SRT_CD": "005930",
            "ISU_NM": "삼성전자", "MKT_TP_NM": "KOSPI",
            "LIST_DD": "19750611", "SECUGRP_NM": "주권",
        }]}
        session = Mock()
        session.get.return_value = response
        frame = fetch_stock_basic_info("KOSPI", "20261130", api_key="test-key", session=session)
        self.assertIn("/sto/stk_isu_base_info", session.get.call_args.args[0])
        self.assertEqual(frame.loc["005930", "표준코드"], "KR7005930003")
        self.assertEqual(frame.loc["005930", "종목명"], "삼성전자")

    def test_missing_api_key_fails_explicitly(self):
        with self.assertRaisesRegex(RuntimeError, "KRX_OPEN_API_KEY"):
            fetch_etf_daily_trade("20261130", api_key="", session=Mock())

    def test_invalid_date_fails_before_network_call(self):
        session = Mock()
        with self.assertRaises(ValueError):
            fetch_etf_daily_trade("2026-11-30", api_key="test-key", session=session)
        session.get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
