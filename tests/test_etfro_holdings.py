import json
import unittest
from unittest.mock import patch
from io import BytesIO

import collect_etfro_holdings as collector


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.payload


def payload(policy="all", limit=None, count=2, disclosed=2, items=None, code="069500"):
    return {
        "code": code,
        "name": "KODEX 200",
        "as_of": 20261201,
        "holdings": {
            "as_of": 20261201,
            "count": count,
            "disclosure": {"policy": policy, "limit": limit, "disclosed": disclosed},
            "items": items if items is not None else [
                {"rank": 1, "name": "A", "code": "000001", "weight_pct": 60.0, "unit1_cu_stocks": 1},
                {"rank": 2, "name": "B", "code": "000002", "weight_pct": 40.0, "unit1_cu_stocks": 2},
            ],
            "derivatives": {"count": 0},
        },
    }


class EtfroCollectorTests(unittest.TestCase):
    @patch.object(collector, "urlopen")
    def test_full_disclosure_and_weight_sum(self, mocked):
        mocked.return_value = FakeResponse(payload())
        ticker, result = collector.fetch_one({"ticker": "069500"})
        self.assertEqual(ticker, "069500")
        self.assertEqual(result["status"], "OK")
        self.assertTrue(result["full_list"])
        self.assertEqual(result["row_count"], 2)
        self.assertEqual(result["weight_sum_pct"], 100.0)

    @patch.object(collector, "urlopen")
    def test_top_n_is_not_full_list(self, mocked):
        mocked.return_value = FakeResponse(payload(policy="top_n", limit=10))
        _, result = collector.fetch_one({"ticker": "069500"})
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["full_list"])

    @patch.object(collector, "urlopen")
    def test_count_mismatch_is_not_full_list(self, mocked):
        mocked.return_value = FakeResponse(payload(count=3, disclosed=2))
        _, result = collector.fetch_one({"ticker": "069500"})
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["full_list"])

    @patch.object(collector, "urlopen")
    def test_unranked_derivative_is_additional_not_in_security_count(self, mocked):
        rows = [
            {"rank": 1, "name": "A", "code": "000001", "weight_pct": 100.0},
            {"rank": None, "name": "INDEX FUTURE", "code": "FUT", "weight_pct": None},
        ]
        mocked.return_value = FakeResponse(payload(count=1, disclosed=1, items=rows))
        _, result = collector.fetch_one({"ticker": "069500"})
        self.assertEqual(result["status"], "OK")
        self.assertTrue(result["full_list"])
        self.assertTrue(result["rows"][1]["is_derivative"])
        self.assertIsNone(result["rows"][1]["weight_pct"])

    @patch.object(collector, "urlopen")
    def test_alphanumeric_krx_ticker_is_valid(self, mocked):
        mocked.return_value = FakeResponse(payload(code="0000D0"))
        ticker, result = collector.fetch_one({"ticker": "0000D0"})
        self.assertEqual(ticker, "0000D0")
        self.assertEqual(result["status"], "OK")

    @patch.object(collector, "urlopen")
    def test_ticker_mismatch_is_rejected(self, mocked):
        bad = payload()
        bad["code"] = "123456"
        mocked.return_value = FakeResponse(bad)
        _, result = collector.fetch_one({"ticker": "069500"})
        self.assertEqual(result["status"], "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
