import unittest
from datetime import datetime, timezone
from investment_decisions import calculate_opportunity, classify_action, classify_opportunity_action, classify_holding_action, build_investment_actions, apply_dart_scores, action_display_label, build_constituent_signal_summary, build_company_signal_universe


class InvestmentDecisionTests(unittest.TestCase):
    def item(self, ticker="123456", momentum=8, supply=100, dart=False, dart_score=None,
             momentum_score=85, band_score=80):
        return {
            "ticker": ticker, "name": "ETF",
            "components": {
                "momentum_score": momentum_score, "band_score": band_score,
                "supply_score": 90 if supply > 0 else 10, "supply_net_eok": supply,
                "momentum_20d_pct": momentum, "band_position_pct": 50, "smart_score_available": dart,
                "smart_score": dart_score, "dart_holdings_verified": True,
                "constituent_signals": {"verified": True, "not_applicable": False,
                    "status": "편입기업 실적 개선", "risk_weight_pct": 0,
                    "opportunity_weight_pct": 30, "analyzed_weight_pct": 80},
            }
        }


    def test_company_signal_universe_deduplicates_across_etfs_and_prioritizes_evidence_not_weight(self):
        low_weight_risk = {
            "stock_code": "000001", "corp_name": "위험기업", "weight_pct": 1,
            "signal": "실적 악화", "revenue_growth_pct": -20,
            "operating_profit_growth_pct": -40, "net_income_growth_pct": -30,
            "filing_date": "20261120", "source_period": "2026 3분기 누적",
        }
        high_weight_opportunity = {
            "stock_code": "000002", "corp_name": "기회기업", "weight_pct": 95,
            "signal": "실적 개선", "revenue_growth_pct": 35,
            "operating_profit_growth_pct": 50, "net_income_growth_pct": 45,
            "filing_date": "20261120", "source_period": "2026 3분기 누적",
        }
        results = [
            {"ticker": "ETF001", "components": {"constituent_signals": {
                "verified": True, "risk_companies": [low_weight_risk],
                "opportunity_companies": [], "disclosure_items": [{
                    "stock_code": "000001", "corp_name": "위험기업", "weight_pct": 1,
                    "category": "위험 점검", "report_nm": "중요한 소송 등의 제기",
                    "rcept_dt": "20261201", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1"
                }],
                "stock_market_signals": {"companies": [{
                    "ticker": "000001", "name": "위험기업", "weight_pct": 1,
                    "signal": "하락·거래량 급증 점검", "return_20d_pct": -20,
                    "volume_ratio_20d": 2.0, "status": "분석 가능", "date": "2026-12-01"
                }]}
            }}},
            {"ticker": "ETF002", "components": {"constituent_signals": {
                "verified": True, "risk_companies": [dict(low_weight_risk)],
                "opportunity_companies": [high_weight_opportunity],
                "disclosure_items": [],
                "stock_market_signals": {"companies": [{
                    "ticker": "000002", "name": "기회기업", "weight_pct": 95,
                    "signal": "상승·거래량 급증 관찰", "return_20d_pct": 20,
                    "volume_ratio_20d": 1.8, "status": "분석 가능", "date": "2026-12-01"
                }]}
            }}},
        ]
        rows = build_company_signal_universe(results)
        self.assertEqual([x["ticker"] for x in rows], ["000001", "000002"])
        self.assertEqual(rows[0]["investigation_priority"], "위기 우선확인")
        self.assertEqual(rows[0]["evidence_count"], 3)
        self.assertEqual(len(rows[0]["etf_exposures"]), 2)
        self.assertEqual(rows[0]["etf_exposures"][0]["weight_pct"], 1)
        self.assertEqual(rows[1]["investigation_priority"], "기회 후보 확인")
        self.assertEqual(rows[1]["etf_exposures"][0]["weight_pct"], 95)
        self.assertIn("자동 매수·축소·매도", rows[0]["decision_effect"])

    def test_action_labels_are_plain_language_without_changing_internal_actions(self):
        self.assertEqual(action_display_label("매수 검토"), "매수 검토")
        self.assertEqual(action_display_label("매수 검토(가격 주의)"), "매수 검토")
        self.assertEqual(action_display_label("진입 보류"), "진입 보류")
        self.assertEqual(action_display_label("보류·관찰"), "보류·관찰")
        self.assertEqual(action_display_label("후보 제외"), "후보 제외")
        self.assertEqual(action_display_label("비중 확대 검토"), "추가 매수")
        self.assertEqual(action_display_label("보유 유지"), "보유 유지")
        self.assertEqual(action_display_label("비중 축소 검토"), "비중 축소")
        self.assertEqual(action_display_label("매도 검토"), "매도 검토")
        self.assertEqual(action_display_label("판단보류"), "판단 보류")

    def test_missing_52_week_history_is_not_scored_as_zero(self):
        item = {
            "components": {
                "momentum_score": 70, "momentum_20d_pct": 2.5,
                "band_score": 0, "band_position_pct": None,
                "supply_score": 70, "supply_net_eok": 1.0,
                "smart_score": 75, "smart_score_available": True,
                "dart_coverage_pct": 80, "dart_scored_holdings_count": 3,
                "dart_holdings_verified": True,
            }
        }
        result = calculate_opportunity(item)
        self.assertEqual(result["coverage_pct"], 80)
        self.assertEqual(result["score"], 70)
        self.assertIn("band_52w", result["missing"])

    def test_market_risk_and_backtest_are_not_in_opportunity_score(self):
        result = calculate_opportunity(self.item())
        self.assertEqual(result["coverage_pct"], 100)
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
        self.assertEqual(result["coverage_pct"], 100)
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
        item["components"].update({
            "close": 102.2, "nav": 100, "premium_discount_pct": 2.2,
            "close_as_of": "2026-11-30", "nav_as_of": "2026-11-30",
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "진입 보류")
        self.assertIn("프리미엄", result["reason"])

    def test_moderate_nav_premium_changes_buy_to_price_caution(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "close": 101.5, "nav": 100, "premium_discount_pct": 1.5,
            "close_as_of": "2026-11-30", "nav_as_of": "2026-11-30",
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "매수 검토(가격 주의)")

    def test_large_nav_premium_prevents_holding_expansion(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "close": 105, "nav": 100, "premium_discount_pct": 5.0,
            "close_as_of": "2026-11-30", "nav_as_of": "2026-11-30",
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        opportunity = classify_opportunity_action(item, 20)
        result = classify_holding_action(item, opportunity)
        self.assertEqual(result["action"], "보유 유지")
        self.assertIn("추가매수", result["reason"])

    def test_missing_nav_keeps_current_sell_decision_and_separates_price_warning(self):
        item = self.item(momentum=-12, supply=-100, momentum_score=20, band_score=30)
        item["components"].update({
            "close": 105, "close_as_of": "2026-12-02", "nav": None,
            "nav_as_of": None, "premium_discount_pct": None,
            "observation_date": "2026-12-02", "judgment_target_date": "2026-12-02",
            "market_data_freshness_status": "current",
        })
        result = classify_action(item, True, 55)
        self.assertEqual(result["action"], "매도 검토")
        self.assertEqual(result["nav_price_status"], "unverified")
        self.assertIn("NAV 대비 매매 가격 미검증", result["nav_price_notice"])
        self.assertIn("NAV 자료 없음", result["nav_premium_exclusion_reason"])
        saved_action = build_investment_actions(
            {"all_results": [item]}, {}, [{"ticker": "123456", "name": "ETF"}],
            {"composite_score": 55},
        )["actions"][0]
        self.assertEqual(saved_action["action"], "매도 검토")
        self.assertEqual(saved_action["nav_price_status"], "unverified")
        self.assertIsNone(saved_action["premium_discount_pct"])

    def test_stale_nav_does_not_remove_current_opportunity_and_marks_price_unverified(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "close": 105, "close_as_of": "2026-12-02", "nav": 100,
            "nav_as_of": "2026-11-27", "premium_discount_pct": 5.0,
            "observation_date": "2026-12-02", "judgment_target_date": "2026-12-02",
            "market_data_freshness_status": "current",
        })
        result = classify_action(item, False, 55)
        self.assertEqual(result["action"], "매수 검토")
        self.assertEqual(result["nav_price_status"], "unverified")
        self.assertIn("NAV 기준일(2026-11-27)", result["nav_price_notice"])

    def test_current_high_premium_does_not_override_sell_or_trim_actions(self):
        cases = [
            (self.item(momentum=-12, supply=-100, momentum_score=20, band_score=30), "매도 검토"),
            (self.item(momentum=-8, supply=-100, momentum_score=40, band_score=40), "비중 축소 검토"),
        ]
        for item, expected in cases:
            with self.subTest(expected=expected):
                item["components"].update({
                    "close": 105, "nav": 100, "premium_discount_pct": 5.0,
                    "close_as_of": "2026-12-02", "nav_as_of": "2026-12-02",
                    "observation_date": "2026-12-02", "judgment_target_date": "2026-12-02",
                    "market_data_freshness_status": "current",
                })
                result = classify_action(item, True, 55)
                self.assertEqual(result["action"], expected)
                self.assertEqual(result["nav_price_status"], "verified")
                self.assertIn("5.00%", result["nav_price_notice"])

    def test_missing_nav_skips_only_premium_rule_and_explains_why(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "close": 103, "nav": None, "premium_discount_pct": None,
            "close_as_of": "2026-11-30", "nav_as_of": None,
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "매수 검토")
        self.assertIn("괴리율 규칙 제외: NAV 자료 없음", result["reason"])

    def test_stale_nav_skips_premium_rule_and_explains_date_mismatch(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "close": 105, "nav": 100, "premium_discount_pct": 5.0,
            "close_as_of": "2026-11-30", "nav_as_of": "2026-11-27",
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "매수 검토")
        self.assertIn("NAV 기준일(2026-11-27)이 판단 대상 거래일(2026-11-30)과 다름", result["reason"])

    def test_stale_whole_history_is_reported_and_premium_is_not_used(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "close": 103.5, "nav": 100, "premium_discount_pct": 3.5,
            "close_as_of": "2026-11-20", "nav_as_of": "2026-11-20",
            "observation_date": "2026-11-20", "judgment_target_date": "2026-12-02",
            "market_data_freshness_status": "stale",
        })
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "매수 검토")
        self.assertIn("종목 이력 마지막 관측일(2026-11-20)이 판단 대상 거래일(2026-12-02)과 다름", result["reason"])
        output = build_investment_actions({"all_results": [item]}, {}, [], {"composite_score": 55})
        action = output["actions"][0]
        self.assertEqual(action["observation_date"], "2026-11-20")
        self.assertEqual(action["market_data_freshness_status"], "stale")
        self.assertIsNone(action["premium_discount_pct"])

    def test_unknown_target_is_not_replaced_with_observation_date(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "close": 105, "nav": 100, "premium_discount_pct": 5.0,
            "close_as_of": "2026-12-02", "nav_as_of": "2026-12-02",
            "observation_date": "2026-12-02", "judgment_target_date": None,
            "market_data_freshness_status": "unknown",
        })
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "매수 검토")
        self.assertIn("괴리율 규칙 제외: 판단 대상 거래일 확인 불가", result["reason"])

    def test_legacy_premium_without_dates_is_not_assumed_current(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "premium_discount_pct": 5.0, "close": 105, "nav": 100,
            "market_data_as_of": "2026-11-30", "fetched_at": "2026-11-30T12:00:00Z",
        })
        result = classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "매수 검토")
        self.assertIn("괴리율 규칙 제외: 판단 대상 거래일 확인 불가", result["reason"])

    def test_final_action_preserves_ticker_nav_dates_and_exclusion_reason(self):
        item = self.item(momentum=8, supply=100, momentum_score=95, band_score=90)
        item["components"].update({
            "premium_discount_pct": 5.0, "close": 105, "nav": 100,
            "close_as_of": "2026-11-30", "nav_as_of": "2026-11-27",
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        output = build_investment_actions(
            {"all_results": [item]}, {}, [], {"composite_score": 55}
        )
        action = output["actions"][0]
        self.assertEqual(action["action"], "매수 검토")
        self.assertEqual(action["nav_as_of"], "2026-11-27")
        self.assertEqual(action["close_as_of"], "2026-11-30")
        self.assertIn("괴리율 규칙 제외:", action["reason"])

    def test_stale_high_premium_does_not_mask_existing_sell_or_trim_rules(self):
        sell = self.item(momentum=-12, supply=-100, momentum_score=20, band_score=30)
        sell["components"].update({
            "close": 105, "nav": 100, "premium_discount_pct": 5.0,
            "close_as_of": "2026-11-30", "nav_as_of": "2026-11-27",
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        sell_result = classify_action(sell, True, 55)
        self.assertEqual(sell_result["action"], "매도 검토")
        self.assertIn("괴리율 규칙 제외:", sell_result["reason"])

        trim = self.item(momentum=-8, supply=-100, momentum_score=40, band_score=40)
        trim["components"].update({
            "close": 105, "nav": 100, "premium_discount_pct": 5.0,
            "close_as_of": "2026-11-30", "nav_as_of": "2026-11-27",
            "observation_date": "2026-11-30", "judgment_target_date": "2026-11-30",
        })
        trim_result = classify_action(trim, True, 55)
        self.assertEqual(trim_result["action"], "비중 축소 검토")
        self.assertIn("괴리율 규칙 제외:", trim_result["reason"])

    def test_holding_loss_alone_does_not_trigger_sell(self):
        item = self.item(momentum=-2, supply=100, momentum_score=40, band_score=40)
        result = classify_action(item, True, 55)
        self.assertEqual(result["action"], "보유 유지")

    def test_etf_own_weakness_can_trigger_sell_without_constituent_data(self):
        item = self.item(momentum=-12, supply=-100, momentum_score=20, band_score=30)
        item["components"]["constituent_signals"] = {"verified": False}
        item["components"]["dart_holdings_verified"] = False
        result = classify_action(item, True, 55)
        self.assertEqual(result["action"], "매도 검토")
        self.assertIn("ETF 자체", result["reason"])

    def test_constituent_signals_do_not_change_etf_holding_action(self):
        item = self.item(momentum=-12, supply=-100, momentum_score=20, band_score=30)
        without_constituents = classify_action(item, True, 55)
        item["components"]["constituent_signals"] = {
            "verified": True, "risk_weight_pct": 0, "opportunity_weight_pct": 100,
            "analyzed_weight_pct": 100, "status": "편입기업 실적 개선"
        }
        with_constituents = classify_action(item, True, 55)
        self.assertEqual(without_constituents["action"], "매도 검토")
        self.assertEqual(with_constituents["action"], without_constituents["action"])

    def test_market_risk_and_constituent_support_do_not_gate_etf_buy_signal(self):
        item = self.item(momentum=8, supply=100, momentum_score=85, band_score=80)
        item["components"]["constituent_signals"] = {"verified": False}
        result = classify_opportunity_action(item, 100)
        self.assertEqual(result["action"], "매수 검토")

    def test_no_arbitrary_target_weights(self):
        discovery = {"timestamp": "2026-11-30", "all_results": [self.item()]}
        portfolio = {"valuation_complete": True, "total_eval_amount": 100, "items": [
            {"ticker": "123456", "name": "ETF", "eval_amount": 100, "valuation_available": True}
        ]}
        output = build_investment_actions(discovery, portfolio, [{"ticker": "123456", "name": "ETF"}], {"composite_score": 50})
        self.assertIn("action_label", output["actions"][0])
        self.assertIsNone(output["portfolio"]["target_weights"])
        self.assertEqual(output["portfolio"]["target_weight_status"], "미설정")
        self.assertTrue(output["rules"]["portfolio_weight_is_context_only"])
        self.assertEqual(output["portfolio"]["items"][0]["status"], "평가 완료")
        self.assertIn("참고용", output["portfolio"]["rebalance_status"])
        self.assertIn("company_signals", output)
        self.assertEqual(output["company_signals"], [])

    def test_all_etfs_include_holding_view_decision_without_account_holdings(self):
        discovery = {"timestamp": "2026-11-30", "all_results": [self.item()]}
        output = build_investment_actions(discovery, {}, [], {"composite_score": 55})
        action = output["actions"][0]
        self.assertFalse(action["holding"])
        self.assertIn(action["holding_action"], ("보유 유지", "비중 확대 검토", "비중 축소 검토", "매도 검토", "판단보류"))
        self.assertTrue(action["holding_action_label"])
        self.assertTrue(action["holding_reason"])
        self.assertEqual(action["opportunity_action"], action["action"])

    def test_manual_holding_presence_does_not_change_etf_only_holding_decision(self):
        discovery = {"timestamp": "2026-11-30", "all_results": [self.item()]}
        without_holding = build_investment_actions(discovery, {}, [], {"composite_score": 55})
        with_holding = build_investment_actions(
            discovery, {}, [{"ticker": "123456", "quantity": 999999, "avg_price": 1}], {"composite_score": 55}
        )
        a = without_holding["actions"][0]
        b = with_holding["actions"][0]
        self.assertEqual(a["score"], b["score"])
        self.assertEqual(a["holding_action"], b["action"])
        self.assertEqual(a["holding_reason"], b["reason"])

    def test_dart_score_is_used_only_with_sufficient_coverage_and_freshness(self):
        item = self.item(dart=False)
        discovery = {"all_results": [item]}
        dart = {"timestamp": "2026-11-30T10:00:00+00:00", "results": [{
            "ticker": "123456", "smart_score": 90, "coverage_pct": 85,
            "scored_holdings_count": 4, "fresh_scored_holdings_count": 4,
            "freshness_coverage_pct": 80, "dart_applicable": True,
            "dart_applicable_weight_pct": 85, "holdings_composition_type": "FUND_HOLDINGS",
            "holdings_full_list": True, "holdings_source": "운용사 공식 보유내역 파일",
            "holdings_as_of": "2026-11-30", "holdings_weight_source": "ISSUER_WEIGHT",
            "holdings_weight_coverage_pct": 100,
            "holdings": [
                {"stock_code": "000001", "corp_name": "A", "weight": 0.25, "fresh_for_scoring": True,
                 "data_quality_status": "검증 통과", "metrics": {"revenue_growth_pct": 25, "operating_profit_growth_pct": 35, "net_income_growth_pct": 30}},
                {"stock_code": "000002", "corp_name": "B", "weight": 0.25, "fresh_for_scoring": True,
                 "data_quality_status": "검증 통과", "metrics": {"revenue_growth_pct": 20, "operating_profit_growth_pct": 30, "net_income_growth_pct": 25}},
                {"stock_code": "000003", "corp_name": "C", "weight": 0.25, "fresh_for_scoring": True,
                 "data_quality_status": "검증 통과", "metrics": {"revenue_growth_pct": 18, "operating_profit_growth_pct": 28, "net_income_growth_pct": 22}},
                {"stock_code": "000004", "corp_name": "D", "weight": 0.25, "fresh_for_scoring": True,
                 "data_quality_status": "검증 통과", "metrics": {"revenue_growth_pct": 22, "operating_profit_growth_pct": 33, "net_income_growth_pct": 24}}
            ]
        }]}
        enriched, _ = apply_dart_scores(discovery, dart, now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"))
        self.assertTrue(enriched[0]["components"]["smart_score_available"])
        result = calculate_opportunity(enriched[0])
        self.assertEqual(result["coverage_pct"], 100)
        self.assertEqual(result["score"], 86)
        self.assertTrue(enriched[0]["components"]["dart_holdings_verified"])
        self.assertEqual(enriched[0]["components"]["constituent_signals"]["opportunity_weight_pct"], 100)

    def test_legacy_or_cu_basket_holdings_cannot_contribute_dart_scores(self):
        item = self.item(dart=False)
        discovery = {"all_results": [item]}
        dart = {"timestamp": "2026-11-30T10:00:00+00:00", "results": [{
            "ticker": "123456", "smart_score": 99, "coverage_pct": 90,
            "scored_holdings_count": 5, "fresh_scored_holdings_count": 5,
            "freshness_coverage_pct": 90, "dart_applicable": True,
            "dart_applicable_weight_pct": 90, "holdings_composition_type": "CU_BASKET",
            "holdings_full_list": True, "holdings_source": "KRX PDF",
            "holdings_as_of": "2026-11-29", "holdings_weight_source": "COMPST_RTO",
            "holdings_weight_coverage_pct": 100
        }]}
        enriched, _ = apply_dart_scores(discovery, dart, now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"))
        self.assertFalse(enriched[0]["components"]["smart_score_available"])
        self.assertFalse(enriched[0]["components"]["dart_holdings_verified"])

    def test_constituent_signals_require_complete_verified_fund_holdings(self):
        summary = build_constituent_signal_summary({
            "holdings_composition_type": "FUND_HOLDINGS", "holdings_full_list": True,
            "holdings_source": "Issuer", "holdings_as_of": "2026-11-30",
            "holdings_weight_source": "ISSUER_WEIGHT", "holdings_weight_coverage_pct": 99.5,
            "holdings": [
                {"weight": .3, "fresh_for_scoring": True, "data_quality_status": "검증 통과",
                 "metrics": {"revenue_growth_pct": -10, "operating_profit_growth_pct": -35, "net_income_growth_pct": -40}},
                {"weight": .7, "fresh_for_scoring": True, "data_quality_status": "검증 통과",
                 "metrics": {"revenue_growth_pct": 20, "operating_profit_growth_pct": 30, "net_income_growth_pct": 25}}
            ]
        })
        self.assertTrue(summary["verified"])
        self.assertEqual(summary["risk_weight_pct"], 30)
        self.assertEqual(summary["opportunity_weight_pct"], 70)

    def test_company_financial_signal_list_keeps_more_than_five_and_ranks_by_severity_not_weight(self):
        holdings = []
        for i in range(6):
            holdings.append({
                "stock_code": f"{i + 1:06d}", "corp_name": f"기업{i + 1}",
                "weight": 0.01 if i == 0 else 0.2,
                "fresh_for_scoring": True, "data_quality_status": "검증 통과",
                "metrics": {
                    "revenue_growth_pct": -50 if i == 0 else -10,
                    "operating_profit_growth_pct": -60 if i == 0 else -10,
                    "net_income_growth_pct": -70 if i == 0 else -10,
                },
            })
        summary = build_constituent_signal_summary({
            "holdings_composition_type": "FUND_HOLDINGS", "holdings_full_list": True,
            "holdings_source": "운용사 공식 실제 보유내역", "holdings_as_of": "2026-11-30",
            "holdings_weight_source": "ISSUER_WEIGHT", "holdings_weight_coverage_pct": 100,
            "holdings": holdings,
        })
        self.assertEqual(len(summary["risk_companies"]), 6)
        self.assertEqual(summary["risk_companies"][0]["stock_code"], "000001")
        self.assertEqual(summary["risk_companies"][0]["weight_pct"], 1.0)
        self.assertTrue(summary["weight_is_context_only"])

    def test_stock_market_signals_attach_only_after_verified_holdings_gate(self):
        entry = {
            "holdings_composition_type": "FUND_HOLDINGS", "holdings_full_list": True,
            "holdings_source": "운용사 공식 실제 보유내역", "holdings_as_of": "2026-11-30",
            "holdings_weight_source": "ISSUER_WEIGHT", "holdings_weight_coverage_pct": 100,
            "holdings": []
        }
        market = {"status": "편입기업 하락·거래량 급증", "risk_weight_pct": 25,
                  "opportunity_weight_pct": 0, "coverage_pct": 100}
        summary = build_constituent_signal_summary(entry, market_signal=market)
        self.assertTrue(summary["verified"])
        self.assertEqual(summary["stock_market_signals"], market)

    def test_unverified_holdings_do_not_attach_stock_market_signals(self):
        summary = build_constituent_signal_summary(
            {"holdings_composition_type": "CU_BASKET", "holdings_full_list": True},
            market_signal={"status": "편입기업 하락·거래량 급증", "risk_weight_pct": 80}
        )
        self.assertFalse(summary["verified"])
        self.assertNotEqual(summary["stock_market_signals"].get("risk_weight_pct"), 80)

    def test_verified_constituent_disclosures_are_weighted_and_attached_to_companies(self):
        entry = {
            "holdings_composition_type": "FUND_HOLDINGS", "holdings_full_list": True,
            "holdings_source": "운용사 공식 보유내역", "holdings_as_of": "2026-11-30",
            "holdings_weight_source": "ISSUER_WEIGHT", "holdings_weight_coverage_pct": 100,
            "holdings": [{
                "corp_code": "00123456", "corp_name": "테스트기업", "stock_code": "123456",
                "weight": .25, "fresh_for_scoring": True, "data_quality_status": "검증 통과",
                "metrics": {"revenue_growth_pct": 10, "operating_profit_growth_pct": 12, "net_income_growth_pct": 8}
            }]
        }
        disclosure_data = {"status": "success", "companies": [{
            "corp_code": "00123456", "disclosures": [{
                "category": "위험 점검", "report_nm": "중요한 소송 등의 제기",
                "rcept_dt": "20261201", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261201000001"
            }]
        }]}
        summary = build_constituent_signal_summary(entry, disclosure_data)
        self.assertEqual(summary["disclosure_risk_weight_pct"], 25)
        self.assertEqual(summary["disclosure_items"][0]["corp_name"], "테스트기업")
        self.assertIn("원문 확인 필요", summary["disclosure_status"])

    def test_full_verified_holdings_cache_adds_unscored_companies_to_disclosure_signals(self):
        discovery = {"all_results": [self.item()]}
        holdings_cache = {"holdings": {"123456": {
            "composition_type": "FUND_HOLDINGS", "full_list": True,
            "source": "운용사 공식 보유내역", "as_of": "2026-11-30",
            "weight_source": "ISSUER_WEIGHT", "weight_coverage_pct": 100,
            "items": [["005930", 0.30]], "names": {"005930": "삼성전자"}
        }}}
        corp_map = {"mapping": {"005930": {"corp_code": "00123456", "corp_name": "삼성전자"}}}
        disclosure_data = {"status": "success", "companies": [{
            "corp_code": "00123456", "disclosures": [{
                "category": "위험 점검", "report_nm": "중요한 소송 등의 제기",
                "rcept_dt": "20261201", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261201000001"
            }]
        }]}
        enriched, _ = apply_dart_scores(
            discovery, {"timestamp": "2026-11-30T10:00:00+00:00", "results": []},
            now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"),
            disclosure_data=disclosure_data, holdings_cache=holdings_cache, corp_map=corp_map
        )
        signals = enriched[0]["components"]["constituent_signals"]
        self.assertTrue(signals["verified"])
        self.assertEqual(signals["disclosure_risk_weight_pct"], 30)
        self.assertEqual(signals["disclosure_items"][0]["corp_name"], "삼성전자")
        self.assertFalse(enriched[0]["components"]["smart_score_available"])

    def test_disclosure_title_alone_does_not_change_etf_level_holding_action(self):
        item = self.item(momentum=-2, supply=100, momentum_score=40, band_score=40)
        item["components"]["constituent_signals"] = {
            "verified": True, "risk_weight_pct": 0, "opportunity_weight_pct": 0,
            "disclosure_risk_weight_pct": 30, "financing_watch_weight_pct": 0,
            "disclosure_opportunity_weight_pct": 0, "status": "뚜렷한 실적 신호 없음"
        }
        result = classify_action(item, True, 55)
        self.assertEqual(result["action"], "보유 유지")
        self.assertEqual(result["score"], calculate_opportunity(item)["score"])

    def test_low_coverage_dart_is_not_used_as_neutral_or_zero(self):
        item = self.item(dart=False)
        discovery = {"all_results": [item]}
        dart = {"timestamp": "2026-11-30T10:00:00+00:00", "results": [{
            "ticker": "123456", "smart_score": 99, "coverage_pct": 35,
            "scored_holdings_count": 1
        }]}
        enriched, _ = apply_dart_scores(discovery, dart, now=datetime.fromisoformat("2026-11-30T11:00:00+00:00"))
        self.assertFalse(enriched[0]["components"]["smart_score_available"])
        self.assertEqual(calculate_opportunity(enriched[0])["coverage_pct"], 100)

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
        self.assertEqual(calculate_opportunity(enriched[0])["coverage_pct"], 100)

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
        self.assertEqual(calculate_opportunity(enriched[0])["coverage_pct"], 100)


if __name__ == "__main__":
    unittest.main()
