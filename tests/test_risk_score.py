import unittest
from datetime import datetime, timezone

from risk_score import build_risk_result, WEIGHTS


def component(raw, score):
    return {
        "raw": raw,
        "score": score,
        "as_of": "2026-11-30",
        "status": "정상" if score is not None else "수집실패",
        "error": None,
    }


class RiskScorePartialDataTests(unittest.TestCase):
    def test_partial_data_renormalizes_only_available_weights(self):
        components = {
            "vix": component(30.0, 70),
            "high_yield_spread": component(None, None),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": component(-6.0, 70),
        }
        result = build_risk_result(components, now=datetime(2026, 11, 30, tzinfo=timezone.utc))
        expected_weight = WEIGHTS["vix"] + WEIGHTS["yield_curve_10y2y"] + WEIGHTS["kospi_drawdown_pct"]
        expected_score = round((70 * 0.30 + 40 * 0.20 + 70 * 0.20) / expected_weight)
        self.assertEqual(result["composite_score"], expected_score)
        self.assertEqual(result["coverage_pct"], 70)
        self.assertEqual(result["data_quality"]["status"], "부분수집")
        self.assertIn("high_yield_spread", result["data_quality"]["missing"])
        self.assertNotIn("high_yield_spread", result["weights_used"])

    def test_missing_indicator_is_not_silently_scored_zero(self):
        components = {
            "vix": component(None, None),
            "high_yield_spread": component(4.0, 40),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": component(None, None),
        }
        result = build_risk_result(components)
        self.assertEqual(result["coverage_pct"], 50)
        self.assertEqual(result["composite_score"], 40)
        self.assertEqual(result["weights_used"], {
            "high_yield_spread": 0.6,
            "yield_curve_10y2y": 0.4,
        })

    def test_below_minimum_coverage_aborts_instead_of_publishing_score(self):
        components = {
            "vix": component(None, None),
            "high_yield_spread": component(None, None),
            "yield_curve_10y2y": component(0.2, 40),
            "kospi_drawdown_pct": component(None, None),
        }
        with self.assertRaisesRegex(ValueError, "산출 보류"):
            build_risk_result(components)


if __name__ == "__main__":
    unittest.main()
