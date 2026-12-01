import unittest

from investment_decisions import attach_constituent_market_attention, classify_action


class ConstituentMarketAttentionTests(unittest.TestCase):
    def item(self, risk_weight=0, opportunity_weight=0, verified=True, coverage=80):
        return {
            "ticker": "123456",
            "components": {
                "momentum_score": 40,
                "band_score": 40,
                "supply_score": 30,
                "supply_net_eok": -100,
                "momentum_20d_pct": -6,
                "band_position_pct": 30,
                "constituent_signals": {
                    "verified": verified,
                    "not_applicable": False,
                    "risk_weight_pct": 0,
                    "opportunity_weight_pct": 0,
                    "stock_market_signals": {
                        "status": "편입기업 가격 신호",
                        "as_of": "2026-12-01",
                        "coverage_pct": coverage,
                        "risk_weight_pct": risk_weight,
                        "opportunity_weight_pct": opportunity_weight,
                        "companies": [
                            {"name": "위험기업", "signal": "하락·거래량 급증 점검", "weight_pct": risk_weight},
                            {"name": "기회기업", "signal": "상승·거래량 급증 관찰", "weight_pct": opportunity_weight},
                        ],
                    },
                },
            },
        }

    def test_verified_stock_price_risk_adds_priority_attention_but_does_not_trigger_reduction(self):
        item = self.item(risk_weight=35)
        result = classify_action(item, True, 50)
        self.assertEqual(result["action"], "보유 유지")
        self.assertEqual(result["constituent_market_attention"]["risk_weight_pct"], 35)
        self.assertEqual(result["constituent_market_attention"]["risk_companies"], ["위험기업"])
        self.assertIn("위험기업", result["reason"])
        self.assertEqual(result["constituent_market_attention"]["effect_on_trade_action"], "참고·우선확인 전용")

    def test_market_risk_alone_does_not_make_a_new_buy_candidate(self):
        item = self.item(opportunity_weight=60)
        item["components"]["momentum_score"] = 90
        item["components"]["band_score"] = 90
        item["components"]["supply_score"] = 90
        item["components"]["supply_net_eok"] = 100
        item["components"]["momentum_20d_pct"] = 8
        item["components"]["constituent_signals"]["opportunity_weight_pct"] = 0
        result = classify_action(item, False, 20)
        self.assertNotIn(result["action"], ("매수 검토", "분할 매수 검토"))
        self.assertEqual(result["constituent_market_attention"]["opportunity_weight_pct"], 60)
        self.assertIn("기회기업", result["reason"])

    def test_unverified_holdings_never_create_market_attention(self):
        item = self.item(risk_weight=80, verified=False)
        result = classify_action(item, True, 50)
        self.assertNotIn("constituent_market_attention", result)
        self.assertNotIn("위험기업", result["reason"])

    def test_low_market_data_coverage_never_creates_market_attention(self):
        item = self.item(risk_weight=80, coverage=49)
        result = attach_constituent_market_attention({"action": "보유 유지", "reason": "기존 판단"}, item)
        self.assertNotIn("constituent_market_attention", result)
        self.assertEqual(result["reason"], "기존 판단")


if __name__ == "__main__":
    unittest.main()
