import json
import os
import tempfile
import unittest
from unittest.mock import patch

from etf_discovery import load_universe


class ETFDiscoveryUniverseTests(unittest.TestCase):
    def test_uses_full_etf_master_instead_of_only_top30(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "data"))
            with open(os.path.join(tmp, "data", "etf_master_list.json"), "w", encoding="utf-8") as f:
                json.dump({"date_used": "20261130", "etfs": [
                    {"ticker": "000001", "name": "ETF A"},
                    {"ticker": "000002", "name": "ETF B"},
                    {"ticker": "000003", "name": "ETF C"},
                ]}, f)
            with open(os.path.join(tmp, "data", "etf_top30.json"), "w", encoding="utf-8") as f:
                json.dump({"top30": [{"ticker": "000001", "name": "ETF A"}]}, f)
            with open(os.path.join(tmp, "data", "custom_universe.json"), "w", encoding="utf-8") as f:
                json.dump([{"ticker": "000004", "name": "Custom ETF"}], f)
            with open(os.path.join(tmp, "data", "holdings.json"), "w", encoding="utf-8") as f:
                json.dump([{"ticker": "000002", "name": "ETF B"}, {"ticker": "000005", "name": "Held ETF"}], f)

            with patch("os.getcwd", return_value=tmp):
                old = os.getcwd()
                try:
                    os.chdir(tmp)
                    result = load_universe()
                finally:
                    os.chdir(old)

        tickers = [x[0] for x in result]
        self.assertEqual(tickers, ["000001", "000002", "000003", "000004", "000005"])
        self.assertEqual(result[0][2], "KRX 전체 ETF")
        self.assertEqual(result[-1][2], "보유종목")

    def test_falls_back_to_top30_only_when_master_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "data"))
            with open(os.path.join(tmp, "data", "etf_top30.json"), "w", encoding="utf-8") as f:
                json.dump({"top30": [{"ticker": "000001", "name": "ETF A"}]}, f)
            with patch("os.getcwd", return_value=tmp):
                old = os.getcwd()
                try:
                    os.chdir(tmp)
                    result = load_universe()
                finally:
                    os.chdir(old)
        self.assertEqual([x[0] for x in result], ["000001"])
        self.assertEqual(result[0][2], "기본(거래대금상위·대체)")


if __name__ == "__main__":
    unittest.main()
