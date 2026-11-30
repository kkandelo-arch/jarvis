import unittest
import pandas as pd

from etf_discovery import score_momentum, score_52w_band


class ETFDiscoveryMetricTests(unittest.TestCase):
    def test_twenty_day_momentum_uses_twenty_trading_intervals(self):
        closes = pd.Series([100 + i for i in range(21)])
        frame = pd.DataFrame({"종가": closes})
        momentum, score = score_momentum(frame)
        self.assertAlmostEqual(momentum, 20.0, places=2)
        self.assertGreater(score, 0)

    def test_52_week_band_requires_full_252_trading_sessions(self):
        short = pd.DataFrame({"종가": list(range(1, 252))})
        long = pd.DataFrame({"종가": list(range(1, 253))})
        self.assertEqual(score_52w_band(short), (None, 0))
        position, score = score_52w_band(long)
        self.assertEqual(position, 100.0)
        self.assertIsInstance(score, int)


if __name__ == "__main__":
    unittest.main()
