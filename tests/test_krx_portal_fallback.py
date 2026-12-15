import os
import unittest
from unittest import mock

import pandas as pd

import krx_openapi as m

DATE = "20261211"
ETF_ITEM = {"basDt": DATE, "srtnCd": "069500", "isinCd": "KR7069500007", "itmsNm": "SIM ETF",
            "clpr": "100", "vs": "1", "fltRt": "1.0", "nav": "100.5", "trqu": "10", "trPrc": "1000",
            "mrktTotAmt": "100000", "nPptTotAmt": "100000", "stLstgCnt": "1000",
            "bssIdxIdxNm": "SIM IDX", "bssIdxClpr": "300"}
STOCK_ITEM = {"basDt": DATE, "srtnCd": "005930", "isinCd": "KR7005930003", "itmsNm": "SIM STOCK",
              "mrktCtg": m.PORTAL_MARKETS["stk"], "clpr": "100", "vs": "1", "fltRt": "1.0",
              "trqu": "10", "trPrc": "1000", "lstgStCnt": "5000", "mrktTotAmt": "500000"}
BOTH = {"KRX_OPEN_API_KEY": "dummy", "DATA_GO_KR_SERVICE_KEY": "dummy"}
KRX_ONLY = {"KRX_OPEN_API_KEY": "dummy"}


class PortalFallbackTests(unittest.TestCase):
    """Work state F15 cases A-H plus the v6 zero-row fallback (W3)."""

    def setUp(self):
        self.calls = []
        self.portal_rows = True
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        for key in ("KRX_OPEN_API_KEY", "DATA_GO_KR_SERVICE_KEY", "MARKET_DATA_SOURCE"):
            os.environ.pop(key, None)
        portal = mock.patch.object(m, "_fetch_portal_items", side_effect=self._portal)
        portal.start()
        self.addCleanup(portal.stop)

    def _portal(self, path, date, *args, **kwargs):
        kind = "ETF" if path == m.PORTAL_ETF_PATH else "STOCK"
        self.calls.append("portal:" + kind)
        if not self.portal_rows:
            return []
        return [dict(ETF_ITEM if kind == "ETF" else STOCK_ITEM)]

    def _krx(self, name, result=None, error=None):
        def fake(*args, **kwargs):
            self.calls.append("KRX")
            if error is not None:
                raise error
            return result
        patcher = mock.patch.object(m, name, side_effect=fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _etf(self, env, result=None, error=None):
        os.environ.update(env)
        self._krx("_fetch_etf_daily_trade_krx", result, error)
        return m.fetch_etf_daily_trade(DATE)

    def _stock(self, endpoint, env, result=None, error=None):
        os.environ.update(env)
        self._krx("_fetch_krx_records_krx", result, error)
        return m._fetch_krx_records(endpoint, DATE)

    def test_etf_krx_rows_do_not_call_portal(self):
        frame = self._etf(BOTH, result=pd.DataFrame({"x": [1]}))
        self.assertEqual(self.calls, ["KRX"])
        self.assertEqual(len(frame), 1)

    def test_a_etf_krx_error_falls_back(self):
        frame = self._etf(BOTH, error=RuntimeError("HTTP 401"))
        self.assertEqual(self.calls, ["KRX", "portal:ETF"])
        self.assertEqual(len(frame), 1)

    def test_b_etf_krx_zero_rows_falls_back(self):
        frame = self._etf(BOTH, result=pd.DataFrame())
        self.assertEqual(self.calls, ["KRX", "portal:ETF"])
        self.assertEqual(len(frame), 1)

    def test_b_etf_holiday_stays_empty(self):
        self.portal_rows = False
        frame = self._etf(BOTH, result=pd.DataFrame())
        self.assertEqual(self.calls, ["KRX", "portal:ETF"])
        self.assertTrue(frame.empty)

    def test_c_etf_without_portal_key_raises(self):
        with self.assertRaises(RuntimeError):
            self._etf(KRX_ONLY, error=RuntimeError("HTTP 401"))
        self.assertEqual(self.calls, ["KRX"])

    def test_c_etf_zero_rows_without_portal_key_stays_on_krx(self):
        frame = self._etf(KRX_ONLY, result=pd.DataFrame())
        self.assertEqual(self.calls, ["KRX"])
        self.assertTrue(frame.empty)

    def test_d_portal_key_only_skips_krx(self):
        frame = self._etf({"DATA_GO_KR_SERVICE_KEY": "dummy"}, error=AssertionError("KRX must not be called"))
        self.assertEqual(self.calls, ["portal:ETF"])
        self.assertEqual(len(frame), 1)

    def test_e_portal_mode_skips_krx(self):
        env = dict(BOTH, MARKET_DATA_SOURCE="portal")
        frame = self._etf(env, error=AssertionError("KRX must not be called"))
        self.assertEqual(self.calls, ["portal:ETF"])
        self.assertEqual(len(frame), 1)

    def test_f_stock_daily_krx_error_falls_back(self):
        records = self._stock("sto/stk_bydd_trd", BOTH, error=RuntimeError("HTTP 401"))
        self.assertEqual(self.calls, ["KRX", "portal:STOCK"])
        self.assertEqual(len(records), 1)
        self.assertIn("SIM STOCK", records[0].values())

    def test_g_stock_basic_krx_error_falls_back(self):
        records = self._stock("sto/stk_isu_base_info", BOTH, error=RuntimeError("HTTP 401"))
        self.assertEqual(self.calls, ["KRX", "portal:STOCK"])
        self.assertEqual(len(records), 1)

    def test_h_stock_daily_krx_zero_rows_falls_back(self):
        records = self._stock("sto/stk_bydd_trd", BOTH, result=[])
        self.assertEqual(self.calls, ["KRX", "portal:STOCK"])
        self.assertEqual(len(records), 1)


if __name__ == "__main__":
    unittest.main()