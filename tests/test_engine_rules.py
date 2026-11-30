import unittest

import pandas as pd

from etf_discovery import (
    BASE_WEIGHTS,
    EXCLUDE_KEYWORDS,
    classify_opportunity,
    evaluate_volume,
)
from risk_monitor import price_change_level


class OpportunityRulesTests(unittest.TestCase):
    def test_weights_sum_to_one(self):
        self.assertAlmostEqual(sum(BASE_WEIGHTS.values()), 1.0)

    def test_missing_coverage_is_not_scored_as_opportunity(self):
        self.assertEqual(classify_opportunity(95, 0.6499), "판단보류")

    def test_opportunity_boundaries(self):
        self.assertEqual(classify_opportunity(75, 0.65), "매수기회")
        self.assertEqual(classify_opportunity(60, 0.65), "관심")
        self.assertEqual(classify_opportunity(45, 0.65), "관망")
        self.assertEqual(classify_opportunity(44.99, 0.65), "기회부족")

    def test_bond_mixed_etfs_are_not_excluded_by_broad_bond_keyword(self):
        self.assertNotIn("채권혼합", EXCLUDE_KEYWORDS)
        self.assertNotIn("채권", EXCLUDE_KEYWORDS)

    def test_volume_compares_recent_five_with_previous_twenty(self):
        frame = pd.DataFrame({"거래량": [100] * 20 + [200] * 5})
        ratio, score, label = evaluate_volume(frame, 5.0)
        self.assertEqual(ratio, 2.0)
        self.assertEqual(score, 75)
        self.assertEqual(label, "급증")

    def test_volume_direction_changes_interpretation(self):
        frame = pd.DataFrame({"거래량": [100] * 20 + [200] * 5})
        self.assertEqual(evaluate_volume(frame, -5.0)[1], 25)
        self.assertEqual(evaluate_volume(frame, None)[1], 50)

    def test_insufficient_volume_history_is_not_scored(self):
        frame = pd.DataFrame({"거래량": [100] * 24})
        self.assertEqual(evaluate_volume(frame, 1.0), (None, None, "데이터부족"))


class RiskSignalTests(unittest.TestCase):
    def test_positive_price_move_is_not_a_risk_level(self):
        self.assertIsNone(price_change_level(12.0))
        self.assertIsNone(price_change_level(3.0))
        self.assertIsNone(price_change_level(0.0))

    def test_negative_price_move_maps_to_decline_severity(self):
        self.assertEqual(price_change_level(-10.0), "긴급")
        self.assertEqual(price_change_level(-7.0), "경고")
        self.assertEqual(price_change_level(-5.0), "주의")
        self.assertEqual(price_change_level(-3.0), "정보")
        self.assertIsNone(price_change_level(-2.99))


if __name__ == "__main__":
    unittest.main()
