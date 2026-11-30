import unittest
import pandas as pd

from etf_discovery import score_momentum, score_52w_band, calculate_fund_flow, rank_fund_flows


class ETFDiscoveryMetricTests(unittest.TestCase):
    def test_twenty_day_momentum_uses_twenty_trading_intervals(self):
        closes = pd.Series([100 + i for i in range(21)])
        frame = pd.DataFrame({"종가": closes})
        momentum, score = score_momentum(frame)
        self.assertAlmostEqual(momentum, 20.0, places=2)
        self.assertGreater(score, 0)


    def test_aum_nav_adjusted_flow_removes_price_return_component(self):
        # NAV +10%, AUM +10%: 순설정 추정액은 0이어야 한다.
        frame = pd.DataFrame({
            "NAV": [100, 110] + [110] * 19,
            "순자산총액": [1000, 1100] + [1100] * 19,
        })
        amount, flow_pct = calculate_fund_flow(frame)
        self.assertAlmostEqual(amount, 0.0, places=6)
        self.assertAlmostEqual(flow_pct, 0.0, places=6)

    def test_aum_growth_without_nav_growth_is_detected_as_net_creation(self):
        frame = pd.DataFrame({
            "NAV": [100] * 21,
            "순자산총액": [1_000_000_000_000] + [1_010_000_000_000] * 20,
        })
        amount, flow_pct = calculate_fund_flow(frame)
        self.assertGreater(amount, 0)
        self.assertGreater(flow_pct, 0)

    def test_fund_flow_percentile_preserves_inflow_and_outflow_direction(self):
        scores = rank_fund_flows({"out": -1.0, "flat": 0.0, "in": 1.0})
        self.assertLess(scores["out"], 50)
        self.assertEqual(scores["flat"], 50)
        self.assertGreater(scores["in"], 50)

    def test_52_week_band_requires_full_252_trading_sessions(self):
        short = pd.DataFrame({"종가": list(range(1, 252))})
        long = pd.DataFrame({"종가": list(range(1, 253))})
        self.assertEqual(score_52w_band(short), (None, 0))
        position, score = score_52w_band(long)
        self.assertEqual(position, 100.0)
        self.assertIsInstance(score, int)


if __name__ == "__main__":
    unittest.main()
