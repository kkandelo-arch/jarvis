import unittest
from datetime import datetime

import pandas as pd
import requests

from build_etf_master_list import find_recent_trading_date


class TestRecentKrxEtfTradingDate(unittest.TestCase):
    def test_two_consecutive_timeouts_trip_circuit_breaker(self):
        calls = []

        def fetcher(date, session=None, timeout=None):
            calls.append((date, session, timeout))
            raise requests.exceptions.ReadTimeout("read timed out")

        date_used, frame = find_recent_trading_date(
            api_fetcher=fetcher,
            now=datetime(2026, 12, 3),
        )

        self.assertIsNone(date_used)
        self.assertIsNone(frame)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], "20261203")
        self.assertEqual(calls[1][0], "20261202")
        self.assertEqual(calls[0][1], calls[1][1])
        self.assertEqual(calls[0][2], (10, 45))

    def test_single_timeout_then_valid_market_response_recovers(self):
        calls = []

        def fetcher(date, session=None, timeout=None):
            calls.append((date, session, timeout))
            if len(calls) == 1:
                raise requests.exceptions.ReadTimeout("temporary read timeout")
            return pd.DataFrame([{"name": "KODEX 200"}], index=["069500"])

        date_used, frame = find_recent_trading_date(
            api_fetcher=fetcher,
            now=datetime(2026, 12, 3),
        )

        self.assertEqual(date_used, "20261202")
        self.assertEqual(len(frame), 1)
        self.assertEqual(len(calls), 2)
        self.assertIs(calls[0][1], calls[1][1])
        self.assertEqual(calls[1][2], (10, 45))


if __name__ == "__main__":
    unittest.main()
