import contextlib
import json
import os
import tempfile
import unittest
from unittest import mock

import pandas as pd

import risk_monitor


def _fail(*args, **kwargs):
    raise RuntimeError("mock-fail")


class TestRiskMonitorGuard(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("data")
        with open("data/risk_alerts.json", "w", encoding="utf-8") as f:
            json.dump({"alert_count": 7}, f)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def patched(self, universe, fetch):
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(risk_monitor, "load_universe", return_value=universe))
        stack.enter_context(mock.patch.object(risk_monitor.stock, "get_etf_ohlcv_by_date", side_effect=fetch))
        self.push = stack.enter_context(mock.patch.object(risk_monitor, "send_notification", return_value=True))
        return stack

    def saved(self):
        with open("data/risk_alerts.json", encoding="utf-8") as f:
            return json.load(f)

    def test_all_lookups_failing_keeps_previous_result_and_fails(self):
        universe = [("069500", "KODEX 200", "보유종목"), ("102110", "TIGER 200", "거래대금상위")]
        with self.patched(universe, _fail):
            with self.assertRaises(SystemExit):
                risk_monitor.main()
        self.assertEqual(self.saved(), {"alert_count": 7})
        self.assertEqual(self.push.call_count, 1)

    def test_partial_failure_is_saved_with_counts(self):
        universe = [("069500", "KODEX 200", "보유종목"), ("102110", "TIGER 200", "거래대금상위")]
        ok = pd.DataFrame({"종가": [100.0, 101.0]})

        def fetch(fromdate, todate, ticker):
            if ticker == "069500":
                return ok
            raise RuntimeError("mock-fail")

        with self.patched(universe, fetch):
            risk_monitor.main()
        out = self.saved()
        self.assertEqual(out["target_count"], 2)
        self.assertEqual(out["checked_count"], 1)
        self.assertEqual(out["skipped_count"], 1)
        self.assertEqual(out["skipped"][0]["ticker"], "102110")

    def test_excluded_only_universe_is_not_a_failure(self):
        universe = [("122630", "KODEX 레버리지", "거래대금상위")]
        with self.patched(universe, _fail):
            risk_monitor.main()
        out = self.saved()
        self.assertEqual(out["target_count"], 0)
        self.assertEqual(out["checked_count"], 0)


if __name__ == "__main__":
    unittest.main()
