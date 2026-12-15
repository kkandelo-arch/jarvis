import os
import unittest
from unittest import mock

import pandas as pd

import krx_openapi as m

ENV = {"MARKET_DATA_SOURCE": "auto", "DATA_GO_KR_SERVICE_KEY": "PORTALKEY123"}
PAST = "20261211"
TODAY = "20261215"
STOCK_EP = "sto/stk_isu_base_info"


class ZeroRowsRetryTests(unittest.TestCase):
    """W8: KRX zero rows + portal problems must not be worse than KRX's zero rows (R16)."""

    def setUp(self):
        for patcher in (
            mock.patch.dict(os.environ, ENV),
            mock.patch.object(m, "_today_kst", return_value=TODAY),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_etf_zero_rows_portal_error_returns_krx_frame(self):
        empty = pd.DataFrame()
        with mock.patch.object(m, "_fetch_etf_daily_trade_krx", return_value=empty):
            with mock.patch.object(m, "_fetch_portal_items", side_effect=RuntimeError("request failed: ConnectionError")) as portal:
                out = m.fetch_etf_daily_trade(PAST, api_key="k")
        self.assertIs(out, empty)
        portal.assert_called_once()

    def test_stock_zero_rows_portal_error_returns_krx_records(self):
        with mock.patch.object(m, "_fetch_krx_records_krx", return_value=[]):
            with mock.patch.object(m, "_fetch_portal_items", side_effect=RuntimeError("API error: None None")) as portal:
                out = m._fetch_krx_records(STOCK_EP, PAST, api_key="k")
        self.assertEqual(out, [])
        portal.assert_called_once()

    def test_etf_today_zero_rows_skips_portal(self):
        with mock.patch.object(m, "_fetch_etf_daily_trade_krx", return_value=pd.DataFrame()):
            with mock.patch.object(m, "_fetch_portal_items") as portal:
                out = m.fetch_etf_daily_trade(TODAY, api_key="k")
        self.assertTrue(out.empty)
        portal.assert_not_called()

    def test_stock_today_zero_rows_skips_portal(self):
        with mock.patch.object(m, "_fetch_krx_records_krx", return_value=[]):
            with mock.patch.object(m, "_fetch_portal_items") as portal:
                out = m._fetch_krx_records(STOCK_EP, TODAY, api_key="k")
        self.assertEqual(out, [])
        portal.assert_not_called()

    def test_etf_krx_error_then_portal_error_still_raises(self):
        with mock.patch.object(m, "_fetch_etf_daily_trade_krx", side_effect=RuntimeError("krx down")):
            with mock.patch.object(m, "_fetch_portal_items", side_effect=RuntimeError("portal down")):
                with self.assertRaises(RuntimeError):
                    m.fetch_etf_daily_trade(PAST, api_key="k")

    def test_zero_rows_message_is_info_not_failure(self):
        with mock.patch.object(m, "_fetch_etf_daily_trade_krx", return_value=pd.DataFrame()):
            with mock.patch.object(m, "_fetch_portal_items", return_value=[]):
                with mock.patch("builtins.print") as printed:
                    m.fetch_etf_daily_trade(PAST, api_key="k")
        text = " ".join(str(c.args[0]) for c in printed.call_args_list if c.args)
        self.assertIn("[정보]", text)
        self.assertNotIn("실패", text)

    def test_missing_header_error_shows_payload_without_key(self):
        m._PORTAL_CACHE.clear()
        payload = {"error": "API rate limit exceeded", "echo": "PORTALKEY123"}
        with mock.patch.object(m, "_portal_get", return_value=payload):
            with self.assertRaises(RuntimeError) as ctx:
                m._fetch_portal_items(m.PORTAL_ETF_PATH, PAST)
        message = str(ctx.exception)
        self.assertIn("rate limit", message)
        self.assertNotIn("PORTALKEY123", message)


if __name__ == "__main__":
    unittest.main()
