import re
import unittest

import etf_discovery as ed
import holding_alerts as ha
import investment_decisions as idc

EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def w14_item(
    ticker="360750",
    name="TIGER 미국S&P500",
    msci=84,
    tsmom=80,
    stab=70,
    ret_120d=12.0,
    mom_20d=4.5,
    flow_eok=35.0,
    dd_60=-2.0,
    dd_252=-4.0,
    investable=True,
    failed_reasons=None,
    target_date="2026-12-23",
):
    return {
        "ticker": ticker,
        "name": name,
        "components": {
            "w14_model_version": "CAND_COMP_A/1",
            "w14_msci_momentum_score": msci,
            "w14_tsmom_score": tsmom,
            "w14_stability_score": stab,
            "tsmom_basis": "120d",
            "ret_120d_pct": ret_120d,
            "momentum_20d_pct": mom_20d,
            "fund_flow_net_eok": flow_eok,
            "drawdown_60d_pct": dd_60,
            "drawdown_252d_pct": dd_252,
            "mdd_252d_pct": dd_252,
            "investable": investable,
            "investability_failed_reasons": failed_reasons or [],
            "observation_date": target_date,
            "judgment_target_date": target_date,
            "close": 20000,
            "nav": 20000,
            "close_as_of": target_date,
            "nav_as_of": target_date,
            "premium_discount_pct": 0.0,
            "market_data_freshness_status": "current",
        },
    }


class S6W14DecisionAndAlertFixTests(unittest.TestCase):
    def test_cand_comp_a_weighted_score_and_partial_renormalization(self):
        res = idc.calculate_opportunity(w14_item(msci=80, tsmom=70, stab=60))
        self.assertEqual(res["scoring_model"], "CAND_COMP_A/1")
        self.assertEqual(res["coverage_pct"], 100)
        self.assertEqual(res["score"], 73)

        partial = w14_item(msci=80, tsmom=70, stab=None)
        res_p = idc.calculate_opportunity(partial)
        self.assertEqual(res_p["coverage_pct"], 80)
        self.assertEqual(res_p["score"], 76)
        self.assertEqual(res_p["missing"], ["stability"])

    def test_legacy_item_falls_back_to_legacy_weights(self):
        legacy = {
            "ticker": "069500",
            "components": {
                "momentum_score": 80,
                "momentum_20d_pct": 5.0,
                "band_score": 60,
                "band_position_pct": 55.0,
                "supply_score": 70,
                "supply_net_eok": 10.0,
            },
        }
        res = idc.calculate_opportunity(legacy)
        self.assertEqual(res["scoring_model"], "legacy/1")
        self.assertEqual(res["score"], 72)

    def test_uninvestable_etf_is_blocked_from_new_buy(self):
        item = w14_item(msci=95, tsmom=90, stab=85, investable=False, failed_reasons=["규모 부족(순자산 40.0억, 기준 100억 이상)"])
        res = idc.classify_opportunity_action(item)
        self.assertEqual(res["action"], "후보 제외")
        self.assertIn("규모 부족", res["reason"])

    def test_crisis_bypass_triggers_sell_even_with_positive_inflow(self):
        item = w14_item(msci=25, tsmom=20, stab=30, ret_120d=-18.0, mom_20d=-8.0, flow_eok=120.0, dd_60=-16.0, dd_252=-24.0)
        opp = idc.classify_opportunity_action(item)
        res = idc.classify_holding_action(item, opp)
        self.assertEqual(res["action"], "매도 검토")
        self.assertTrue(res["crisis_bypass_triggered"])
        self.assertIn("ETF 자체", res["reason"])

    def test_crisis_bypass_triggers_trim_on_60d_drawdown_even_with_inflow(self):
        item = w14_item(msci=40, tsmom=35, stab=45, ret_120d=-5.0, mom_20d=-6.0, flow_eok=50.0, dd_60=-13.5, dd_252=-13.5)
        opp = idc.classify_opportunity_action(item)
        res = idc.classify_holding_action(item, opp)
        self.assertEqual(res["action"], "비중 축소 검토")
        self.assertTrue(res["crisis_bypass_triggered"])

    def test_normal_day_has_zero_crisis_false_alarms(self):
        item = w14_item(msci=48, tsmom=45, stab=50, ret_120d=-1.0, mom_20d=-3.0, flow_eok=20.0, dd_60=-5.0, dd_252=-8.0)
        opp = idc.classify_opportunity_action(item)
        res = idc.classify_holding_action(item, opp)
        self.assertEqual(res["action"], "보유 유지")
        self.assertFalse(res["crisis_bypass_triggered"])

    def test_hysteresis_buffer_keeps_buy_in_65_to_74_zone(self):
        item = w14_item(msci=70, tsmom=68, stab=65, ret_120d=6.0)
        without_prev = idc.classify_opportunity_action(item)
        self.assertEqual(without_prev["action"], "진입 보류")
        with_prev = idc.classify_opportunity_action(item, prev_action="매수 검토")
        self.assertEqual(with_prev["action"], "매수 검토")
        self.assertTrue(with_prev["hysteresis_applied"])

    def test_same_day_rerun_is_idempotent(self):
        item = w14_item(ticker="AAA", msci=70, tsmom=68, stab=65, ret_120d=6.0, target_date="2026-12-23")
        disc = {"all_results": [item], "judgment_target_date": "2026-12-23"}
        prev_same_day = {
            "judgment_target_date": "2026-12-23",
            "actions": [{"ticker": "AAA", "action": "매수 검토", "opportunity_action": "매수 검토", "judgment_target_date": "2026-12-23"}],
        }
        out = idc.build_investment_actions(disc, {}, [], {}, previous_actions=prev_same_day)
        self.assertEqual(out["actions"][0]["action"], "진입 보류")

        prev_next_day = {
            "judgment_target_date": "2026-12-22",
            "actions": [{"ticker": "AAA", "action": "매수 검토", "opportunity_action": "매수 검토", "judgment_target_date": "2026-12-22"}],
        }
        out2 = idc.build_investment_actions(disc, {}, [], {}, previous_actions=prev_next_day)
        self.assertEqual(out2["actions"][0]["action"], "매수 검토")

    def test_holding_alerts_reads_live_schema_without_missing_fields(self):
        live_item = {
            "ticker": "360750",
            "name": "TIGER 미국S&P500",
            "holding_action": "보유 유지",
            "holding_reason": "ETF 자체 지표가 안정적입니다.",
            "score": 68,
            "fund_flow_net_eok": 124.5,
            "judgment_target_date": "2026-12-23",
            "judgment_evidence": {
                "market_data": {"target_date": "2026-12-23"},
                "metrics": {
                    "momentum_20d": {"value": 3.8},
                    "fund_flow_20d": {"value": 124.5},
                },
            },
        }
        alerts, warnings = ha.build_alerts({"actions": [live_item]}, ["360750"], {})
        self.assertEqual(warnings, [])
        self.assertEqual(len(alerts), 1)
        body = alerts[0]["body"]
        self.assertIn("종합 68점", body)
        self.assertIn("최근 1개월 +3.8%", body)
        self.assertIn("자금 +124.5억", body)
        self.assertIn("기준일 2026-12-23", body)
        self.assertNotIn("확인 불가", body)
        self.assertNotIn("빠진 자료", body)
        self.assertIsNone(EMOJI_RE.search(alerts[0]["title"]))
        self.assertIsNone(EMOJI_RE.search(body))

    def test_holding_alerts_deduplicates_using_judgment_target_date(self):
        live_item = {
            "ticker": "360750",
            "name": "TIGER 미국S&P500",
            "holding_action": "보유 유지",
            "score": 68,
            "judgment_target_date": "2026-12-23",
        }
        state = {"by_ticker": {"360750": {"judgment_date": "2026-12-23", "holding_action": "보유 유지"}}}
        alerts, _ = ha.build_alerts({"actions": [live_item]}, ["360750"], state)
        self.assertEqual(alerts, [])

    def test_holding_alerts_accepts_staged_buy_and_excludes_uninvestable(self):
        actions = [
            {"ticker": "H1", "name": "KODEX 보유", "holding_action": "매도 검토", "action": "후보 제외", "score": 30, "judgment_target_date": "2026-12-23"},
            {"ticker": "C1", "name": "ACE 비적격", "action": "매수 검토", "score": 95, "investable": False},
            {"ticker": "C2", "name": "TIGER 가격주의후보", "action": "매수 검토(가격 주의)", "score": 84, "investable": True},
        ]
        picked = ha.replacement_candidates(actions, ["H1"])
        self.assertEqual([x["ticker"] for x in picked], ["C2"])

    def test_holding_alerts_shows_crisis_bypass_notice_plainly(self):
        item = w14_item(ticker="999999", name="KODEX 위기점검", msci=20, tsmom=20, stab=25, ret_120d=-22.0, mom_20d=-16.0, flow_eok=80.0, dd_60=-18.0, dd_252=-25.0)
        doc = idc.build_investment_actions({"all_results": [item], "judgment_target_date": "2026-12-23"}, {}, [], {})
        alerts, _ = ha.build_alerts(doc, ["999999"], {})
        self.assertEqual(len(alerts), 1)
        self.assertIn("[매도 검토]", alerts[0]["title"])
        self.assertIn("긴급 점검", alerts[0]["body"])
        self.assertIn("기준일 2026-12-23", alerts[0]["body"])
        self.assertNotIn("확인 불가", alerts[0]["body"])
        self.assertIsNone(EMOJI_RE.search(alerts[0]["title"]))
        self.assertIsNone(EMOJI_RE.search(alerts[0]["body"]))

    def test_discovery_build_reason_omits_unverified_backtest_label(self):
        r1 = ed.build_reason(6.0, 50.0, 80.0, None, False, "표본부족")
        r2 = ed.build_reason(6.0, 50.0, 80.0, None, False, "검증전")
        r3 = ed.build_reason(0.0, 50.0, 0.0, None, False, "낮음")
        self.assertNotIn("백테스트 미검증", r1)
        self.assertNotIn("백테스트 미검증", r2)
        self.assertIn("신호 신뢰도 낮음(주의)", r3)


if __name__ == "__main__":
    unittest.main()
