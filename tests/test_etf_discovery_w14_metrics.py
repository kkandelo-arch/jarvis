import unittest
import pandas as pd

from etf_discovery import (
    W14_VOL_FLOOR_PCT,
    calculate_annualized_volatility,
    calculate_drawdown_metrics,
    calculate_w14_raw_features,
    evaluate_investability_filter,
    rank_w14_cross_sectional_scores,
)


def _make_history(closes, aum=200e8, trading_value=5e8):
    n = len(closes)
    return pd.DataFrame(
        {
            "종가": closes,
            "NAV": closes,
            "순자산총액": [aum] * n,
            "거래대금": [trading_value] * n,
            "거래량": [10000] * n,
        }
    )


class ETFDiscoveryW14MetricsTests(unittest.TestCase):
    def test_annualized_volatility_applies_5pct_floor(self):
        # Almost flat series -> annualized vol near 0%, floored to 5.0%
        closes = [10000.0 + (0.01 if i % 2 == 0 else -0.01) for i in range(65)]
        ann_vol, floored = calculate_annualized_volatility(_make_history(closes))
        self.assertIsNotNone(ann_vol)
        self.assertLess(ann_vol, 1.0)
        self.assertEqual(floored, W14_VOL_FLOOR_PCT)

    def test_annualized_volatility_requires_61_sessions(self):
        closes = [10000.0 + i * 10 for i in range(60)]
        self.assertEqual(calculate_annualized_volatility(_make_history(closes)), (None, None))

    def test_drawdown_metrics_detect_peak_to_trough_and_current_dd(self):
        # 260 sessions: rises to 200, falls to 140 (-30% MDD), recovers to 160 (-20% current DD)
        closes = [100.0 + i * 0.5 for i in range(200)] + [200.0] * 10 + [140.0] * 10 + [160.0] * 40
        dd = calculate_drawdown_metrics(_make_history(closes))
        self.assertAlmostEqual(dd["mdd_252d_pct"], -30.0, places=1)
        self.assertAlmostEqual(dd["drawdown_252d_pct"], -20.0, places=1)
        self.assertAlmostEqual(dd["drawdown_60d_pct"], -20.0, places=1)

    def test_raw_features_compute_12_1_6_1_3m_and_tsmom(self):
        # Steady uptrend over 260 sessions
        closes = [10000.0 * (1.001 ** i) for i in range(260)]
        feat = calculate_w14_raw_features(_make_history(closes))
        self.assertGreater(feat["ret_12_1_pct"], 0)
        self.assertGreater(feat["ret_6_1_pct"], 0)
        self.assertGreater(feat["ret_3m_pct"], 0)
        self.assertGreater(feat["ret_120d_pct"], 0)
        self.assertEqual(feat["tsmom_basis"], "120d")
        self.assertIsNotNone(feat["m12_1_ra"])
        self.assertIsNotNone(feat["tsmom_ra"])

    def test_raw_features_fallback_to_60d_for_young_etf(self):
        closes = [10000.0 * (1.002 ** i) for i in range(70)]
        feat = calculate_w14_raw_features(_make_history(closes))
        self.assertIsNone(feat["ret_12_1_pct"])
        self.assertIsNone(feat["ret_6_1_pct"])
        self.assertIsNotNone(feat["ret_3m_pct"])
        self.assertEqual(feat["tsmom_basis"], "60d_fallback")
        self.assertEqual(feat["ret_120d_pct"], feat["ret_3m_pct"])

    def test_cross_sectional_cand_comp_a_ranks_strong_uptrend_above_downtrend(self):
        up = _make_history([10000.0 * (1.0015 ** i) for i in range(260)])
        flat = _make_history([10000.0 + (20.0 if i % 2 == 0 else -20.0) for i in range(260)])
        down = _make_history([10000.0 * (0.9985 ** i) for i in range(260)])
        raw_map = {
            "111111": calculate_w14_raw_features(up),
            "222222": calculate_w14_raw_features(flat),
            "333333": calculate_w14_raw_features(down),
        }
        ranked = rank_w14_cross_sectional_scores(raw_map)
        self.assertEqual(ranked["111111"]["w14_coverage_pct"], 100)
        self.assertGreater(ranked["111111"]["w14_opportunity_score"], ranked["222222"]["w14_opportunity_score"])
        self.assertGreater(ranked["222222"]["w14_opportunity_score"], ranked["333333"]["w14_opportunity_score"])

    def test_cross_sectional_returns_none_when_coverage_below_65(self):
        raw_map = {
            "111111": {
                "m12_1_ra": None,
                "m6_1_ra": None,
                "m3_ra": None,
                "tsmom_ra": None,
                "lowvol_dd_raw": -10.0,
            },
            "222222": {
                "m12_1_ra": 1.5,
                "m6_1_ra": 1.2,
                "m3_ra": 0.9,
                "tsmom_ra": 1.4,
                "lowvol_dd_raw": -12.0,
            },
        }
        ranked = rank_w14_cross_sectional_scores(raw_map)
        self.assertEqual(ranked["111111"]["w14_coverage_pct"], 20)
        self.assertIsNone(ranked["111111"]["w14_opportunity_score"])

    def test_investability_filter_passes_healthy_dc_etf(self):
        df = _make_history([10000.0 + i for i in range(80)], aum=500e8, trading_value=10e8)
        res = evaluate_investability_filter(df, premium_discount_pct=0.35)
        self.assertTrue(res["investable"])
        self.assertEqual(res["investability_failed_reasons"], [])
        self.assertEqual(res["aum_eok"], 500.0)
        self.assertEqual(res["avg_trading_value_20d_eok"], 10.0)
        self.assertEqual(res["history_trading_days"], 80)

    def test_investability_filter_flags_small_illiquid_short_and_dislocated_etf(self):
        df = _make_history([10000.0 + i for i in range(40)], aum=30e8, trading_value=0.2e8)
        res = evaluate_investability_filter(df, premium_discount_pct=2.8)
        self.assertFalse(res["investable"])
        joined = " | ".join(res["investability_failed_reasons"])
        self.assertIn("규모 부족", joined)
        self.assertIn("유동성 부족", joined)
        self.assertIn("상장 이력 짧음", joined)
        self.assertIn("가격 괴리 과다", joined)

    def test_investability_filter_falls_back_to_close_times_volume(self):
        df = pd.DataFrame(
            {
                "종가": [10000.0] * 70,
                "거래량": [20000] * 70,  # 2억/일
                "순자산총액": [150e8] * 70,
            }
        )
        res = evaluate_investability_filter(df, premium_discount_pct=-0.5)
        self.assertTrue(res["investable"])
        self.assertEqual(res["avg_trading_value_20d_eok"], 2.0)


if __name__ == "__main__":
    unittest.main()
