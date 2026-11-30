import unittest
from unittest.mock import Mock

from krx_openapi import fetch_etf_daily_trade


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
