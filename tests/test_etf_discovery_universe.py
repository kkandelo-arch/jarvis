import json
import os
import tempfile
import unittest

from etf_discovery import load_universe
from test_dc_etf_universe import make_payload as valid_payload


class ETFDiscoveryUniverseTests(unittest.TestCase):
    def write_universe(self, root, payload):
        os.makedirs(os.path.join(root, "data"), exist_ok=True)
        with open(os.path.join(root, "data", "dc_etf_universe.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f)
        master_as_of = (payload.get("audit") or {}).get("krx_master_as_of") or "2026-12-02"
        with open(os.path.join(root, "data", "krx_etf_listing_master.json"), "w", encoding="utf-8") as f:
            json.dump({"collected_at": master_as_of}, f)

    def test_loads_only_audited_non_reit_dc_etfs(self):
        payload = valid_payload()
        payload["classification_records"][0]["ticker"] = "000001"
        payload["classification_records"][1]["ticker"] = "000002"
        payload["etfs"][0]["ticker"] = "000001"
        payload["etfs"][0]["name"] = "ETF A"
        payload["classification_records"][0]["name"] = "ETF A"
        with tempfile.TemporaryDirectory() as tmp:
            self.write_universe(tmp, payload)
            old = os.getcwd()
            try:
                os.chdir(tmp)
                result = load_universe()
            finally:
                os.chdir(old)
        self.assertEqual([x[0] for x in result], ["000001"])
        self.assertEqual(result[0][1], "ETF A")

    def test_unconfirmed_universe_fails_closed(self):
        payload = valid_payload()
        payload["status"] = "unconfirmed"
        with tempfile.TemporaryDirectory() as tmp:
            self.write_universe(tmp, payload)
            old = os.getcwd()
            try:
                os.chdir(tmp)
                result = load_universe()
            finally:
                os.chdir(old)
        self.assertEqual(result, [])

    def test_wrong_universe_scope_or_account_type_is_rejected(self):
        payload = valid_payload()
        payload["scope"] = "broker_specific"
        with tempfile.TemporaryDirectory() as tmp:
            self.write_universe(tmp, payload)
            old = os.getcwd()
            try:
                os.chdir(tmp)
                result = load_universe()
            finally:
                os.chdir(old)
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
