import unittest
from datetime import datetime, timezone
from investment_decisions import calculate_opportunity, classify_action, classify_opportunity_action, classify_holding_action, build_investment_actions, apply_dart_scores, action_display_label


class InvestmentDecisionTests(unittest.TestCase):
    def item(self, ticker="123456", momentum=8, supply=100, dart=False, dart_score=None,
             momentum_score=85, band_score=80):
        return {
            "ticker": ticker, "name": "ETF",
            "components": {
                "momentum_score": momentum_score, "band_score": band_score,
                "supply_score": 90 if supply > 0 else 10, "supply_net_eok": supply,
                "momentum_20d_pct": momentum, "band_position_pct": 50, "smart_score_available": dart,
                "smart_score": dart_score,
            }
        }


    def test_action_labels_are_plain_language_without_changing_internal_actions(self):
        self.assertEqual(action_display_label("매수 검토"), "신규 매수 후보")
        self.assertEqual(action_display_label("매수 대기"), "지금은 매수 대기")
        self.assertEqual(action_display_label("보유 유지"), "계속 보유")
        self.assertEqual(action_display_label("판단보류"), "자료 부족 · 판단 보류")

    def test_missing_52_week_history_is_not_scored_as_zero(self):
        item = {
            "components": {
                "momentum_score": 70, "momentum_20d_pct": 2.5,
                "band_score": 0, "band_position_pct": None,
                "supply_score": 70, "supply_net_eok": 1.0,
                "smart_score": 75, "smart_score_available": True,
                "dart_coverage_pct": 80, "dart_scored_holdings_count": 3,
            }
        }
        result = calculate_opportunity(item)
        self.assertEqual(result["coverage_pct"], 83)
        self.assertEqual(result["score"], 71)
        self.assertIn("band_52w", result["missing"])

    def test_market_risk_and_backtest_are_not_in_opportunity_score(self):
        result = calculate_opportunity(self.item())
        self.assertEqual(result["coverage_pct"], 78)
        self.assertEqual(result["score"], 86)

    def test_60d_trend_substitutes_for_missing_52_week_band(self):
        item = {
            "components": {
                "momentum_score": 70, "momentum_20d_pct": 2.5,
                "band_score": 0, "band_position_pct": None,
                "momentum_60d_pct": 8.0, "momentum_60d_score": 70,
                "supply_score": 70, "supply_net_eok": 1.0,
                "smart_score_available": False,
            }
        }
        result = calculate_opportunity(item)
        self.assertEqual(result["coverage_pct"], 78)
        self.assertEqual(result["score"], 70)
        self.assertEqual(result["trend_basis"], "60거래일 추세 대체")
        self.assertNotIn("band_52w", result["missing"])

    def test_missing_coverage_is_not_zero_filled(self):
        item = {"components": {"momentum_score": 80, "band_score": None,
                               "supply_score": None, "supply_net_eok": None,
                               "smart_score_available": False}}
        result = calculate_opportunity(item)
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "판단보류")

    def test_large_nav_premium_blocks_new_buy_even_when_opportunity_score_is_high(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"]["premium_discount_pct"] = 3.5
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "매수 대기")
        self.assertIn("프리미엄", result["reason"])

    def test_moderate_nav_premium_changes_buy_to_staged_entry(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"]["premium_discount_pct"] = 1.5
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "분할 매수 검토")

    def test_large_nav_premium_prevents_holding_expansion(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"]["premium_discount_pct"] = 5.0
        opportunity = classify_opportunity_action(item, 20)
        result = classify_holding_action(item, opportunity)
        self.assertEqual(result["action"], "보유 유지")
        self.assertIn("추가매수", result["reason"])

    def test_holding_loss_alone_does_not_trigger_sell(self):
        item = self.item(momentum=-2, supply=100, momentum_score=40, band_score=40)
        result = classify_action(item, True, 55)
        self.assertEqual(result["action"], "보유 유지")

    def test_holdings_can_be_reviewed_for_trim_when_multiple_signals_weak(self):
        item = self.item(momentum=-12, supply=-100, momentum_score=20, band_score=30)
        result = classify_action(item, True, 55)
        self.assertEqual(result["action"], "매도 검토")

    def test_no_arbitrary_target_weights(self):
        discovery = {"timestamp": "2026-11-30", "all_results": [self.item()]}
        portfolio = {"valuation_complete": True, "items": [
            {"ticker": "123456", "name": "ETF", "eval_amount": 100, "valuation_available": True}
        ]}
        output = build_investment_actions(discovery, portfolio, [], {"composite_score": 50})
        self.assertIn("action_label", output["actions"][0])
        self.assertIsNone(output["portfolio"]["target_weights"])
        self.assertEqual(output["portfolio"]["target_weight_status"], "미설정")

    def test_dart_score_is_used_only_with_sufficient_coverage_and_freshness(self):
        item = self.item(dart=False)
        discovery = {"all_results": [item]}
        dart = {"timestamp": "2026-11-30T10:00:00+00:00", "results": [{
            "ticker": "123456", "smart_score": 90, "coverage_pct": 85,
            "scored_holdings_count": 4, "fresh_scored_holdings_count": 4,
            "freshness_coverage_pct": 80, "dart_applicable": True,
            "dart_applicable_weight_pct": 85
        }]}
        enriched, _ = apply_dart_scores(discovery, dart, now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"))
        self.assertTrue(enriched[0]["components"]["smart_score_available"])
        result = calculate_opportunity(enriched[0])
        self.assertEqual(result["coverage_pct"], 100)
        self.assertEqual(result["score"], 87)

    def test_low_coverage_dart_is_not_used_as_neutral_or_zero(self):
        item = self.item(dart=False)
        discovery = {"all_results": [item]}
        dart = {"timestamp": "2026-11-30T10:00:00+00:00", "results": [{
            "ticker": "123456", "smart_score": 99, "coverage_pct": 35,
            "scored_holdings_count": 1
        }]}
        enriched, _ = apply_dart_scores(discovery, dart, now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"))
        self.assertFalse(enriched[0]["components"]["smart_score_available"])
        self.assertEqual(calculate_opportunity(enriched[0])["coverage_pct"], 78)

    def test_old_issuer_filings_do_not_enter_dart_score_even_if_file_is_recent(self):
        item = self.item(dart=False)
        discovery = {"all_results": [item]}
        dart = {"timestamp": "2026-11-30T10:00:00+00:00", "results": [{
            "ticker": "123456", "smart_score": 95, "coverage_pct": 90,
            "scored_holdings_count": 5, "fresh_scored_holdings_count": 1,
            "freshness_coverage_pct": 25, "dart_applicable": True,
            "dart_applicable_weight_pct": 95
        }]}
        enriched, _ = apply_dart_scores(discovery, dart, now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"))
        self.assertFalse(enriched[0]["components"]["smart_score_available"])
        self.assertEqual(calculate_opportunity(enriched[0])["coverage_pct"], 78)

    def test_stale_dart_score_is_not_used(self):
        item = self.item(dart=False)
        discovery = {"all_results": [item]}
        dart = {"timestamp": "2026-11-01T10:00:00+00:00", "results": [{
            "ticker": "123456", "smart_score": 99, "coverage_pct": 90,
            "scored_holdings_count": 5, "fresh_scored_holdings_count": 5,
            "freshness_coverage_pct": 90, "dart_applicable": True,
            "dart_applicable_weight_pct": 90
        }]}
        enriched, _ = apply_dart_scores(discovery, dart, now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"))
        self.assertFalse(enriched[0]["components"]["smart_score_available"])
        self.assertEqual(calculate_opportunity(enriched[0])["coverage_pct"], 78)


if __name__ == "__main__":
    unittest.main()
