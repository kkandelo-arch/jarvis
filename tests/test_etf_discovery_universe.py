import json
import os
import tempfile
import unittest

from etf_discovery import load_universe


class ETFDiscoveryUniverseTests(unittest.TestCase):
    def write_universe(self, root, payload):
        os.makedirs(os.path.join(root, "data"), exist_ok=True)
        with open(os.path.join(root, "data", "miraeasset_dc_etf_universe.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f)

    def test_loads_only_confirmed_mirae_dc_tradable_etfs(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_universe(tmp, {
                "provider": "miraeasset", "account_type": "DC",
                "status": "confirmed", "as_of": "2026-12-01",
                "source": "미래에셋증권 공식 매매가능 ETF 목록",
                "etfs": [
                    {"ticker": "000001", "name": "ETF A", "tradable": True},
                    {"ticker": "000002", "name": "ETF B", "tradable": False},
                    {"ticker": "000001", "name": "ETF A duplicate", "tradable": True},
                    {"ticker": "000003", "name": "ETF C"}
                ]
            })
            # The all-KRX master, top30, user list and holdings must not add ETFs.
            with open(os.path.join(tmp, "data", "etf_master_list.json"), "w", encoding="utf-8") as f:
                json.dump({"etfs": [{"ticker": "000004", "name": "KRX only"}]}, f)
            with open(os.path.join(tmp, "data", "etf_top30.json"), "w", encoding="utf-8") as f:
                json.dump({"top30": [{"ticker": "000005", "name": "Top30 only"}]}, f)
            with open(os.path.join(tmp, "data", "custom_universe.json"), "w", encoding="utf-8") as f:
                json.dump([{"ticker": "000006", "name": "Custom only"}], f)
            with open(os.path.join(tmp, "data", "holdings.json"), "w", encoding="utf-8") as f:
                json.dump([{"ticker": "000007", "name": "Held only"}], f)

            old = os.getcwd()
            try:
                os.chdir(tmp)
                result = load_universe()
            finally:
                os.chdir(old)

        self.assertEqual([x[0] for x in result], ["000001"])
        self.assertEqual(result[0][1], "ETF A")
        self.assertEqual(result[0][2], "미래에셋 DC 거래가능 ETF")

    def test_unconfirmed_universe_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_universe(tmp, {
                "provider": "miraeasset", "account_type": "DC",
                "status": "unconfirmed", "as_of": None, "source": None,
                "etfs": [{"ticker": "000001", "name": "ETF A", "tradable": True}]
            })
            old = os.getcwd()
            try:
                os.chdir(tmp)
                result = load_universe()
            finally:
                os.chdir(old)
        self.assertEqual(result, [])

    def test_wrong_provider_or_account_type_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_universe(tmp, {
                "provider": "other", "account_type": "DC",
                "status": "confirmed", "as_of": "2026-12-01",
                "source": "공식 목록", "etfs": [{"ticker": "000001", "tradable": True}]
            })
            old = os.getcwd()
            try:
                os.chdir(tmp)
                result = load_universe()
            finally:
                os.chdir(old)
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
