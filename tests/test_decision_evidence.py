import json
from pathlib import Path
import tempfile
import unittest

from investment_decisions import (
    DECISION_RULE_VERSION,
    build_investment_actions,
    save_investment_actions,
)


TARGET = "2026-11-30"


def period(start="2026-11-03", end=TARGET, observations=21, window=None):
    result = {"start": start, "end": end, "observations": observations}
    if window is not None:
        result["window"] = window
    return result


def current_discovery(item):
    return {
        "universe_status": "simplified_screen_ready",
        "timestamp": "2026-12-01T10:00:00+00:00",
        "market_data_as_of": TARGET,
        "judgment_target_date": TARGET,
        "judgment_target_date_source": "daily_data_pipeline.target_market_date",
        "source_as_of": TARGET,
        "fetched_at": "2026-12-01T09:50:00+00:00",
        "market_data_source_date_status": "normal",
        "all_results": [item],
    }


def etf_item(momentum=-12, flow=-100, momentum_score=20, band_score=30, flow_score=10):
    return {
        "ticker": "123456",
        "name": "모의 ETF",
        "components": {
            "momentum_20d_pct": momentum,
            "momentum_score": momentum_score,
            "momentum_20d_period": period(),
            "band_position_pct": 20,
            "band_score": band_score,
            "band_252d_period": period(start="2025-12-01", observations=252),
            "fund_flow_net_eok": flow,
            "fund_flow_pct_20d": -2.5 if flow is not None and flow < 0 else (2.5 if flow is not None else None),
            "fund_flow_score": flow_score if flow is not None else None,
            "fund_flow_period": period(start="2026-11-03", observations=20, window=20) if flow is not None else None,
            "observation_date": TARGET,
            "judgment_target_date": TARGET,
            "close_as_of": TARGET,
            "market_data_freshness_status": "current",
        },
    }


def action_for(item, is_holding=True):
    holdings = [{"ticker": item["ticker"], "name": item["name"]}] if is_holding else []
    result = build_investment_actions(
        current_discovery(item), {}, holdings, {},
    )
    return next(row for row in result["actions"] if row["ticker"] == item["ticker"])


class DecisionEvidenceTests(unittest.TestCase):
    def test_price_drop_and_estimated_outflow_satisfy_sell_conditions(self):
        action = action_for(etf_item(momentum=-12, flow=-100, momentum_score=20, band_score=30, flow_score=10))
        evidence = action["judgment_evidence"]
        self.assertEqual(action["action"], "매도 검토")
        self.assertEqual(evidence["rule_version"], DECISION_RULE_VERSION)
        self.assertTrue(evidence["eligible_as_current_signal"])
        self.assertEqual(evidence["metrics"]["momentum_20d"]["period_start"], "2026-11-03")
        self.assertEqual(evidence["metrics"]["fund_flow_20d"]["window"], 20)
        self.assertEqual(evidence["holding_risk"]["sell_review"]["status"], "충족")
        self.assertTrue(all(x["status"] == "충족" for x in evidence["holding_risk"]["sell_review"]["conditions"]))

    def test_price_drop_and_inflow_leave_combined_risk_rule_unmet(self):
        action = action_for(etf_item(momentum=-12, flow=20, momentum_score=20, band_score=30, flow_score=50))
        evidence = action["judgment_evidence"]
        sell = evidence["holding_risk"]["sell_review"]
        self.assertEqual(action["action"], "보유 유지")
        self.assertEqual(sell["conditions"][1]["status"], "충족")
        self.assertEqual(sell["conditions"][2]["status"], "미충족")
        self.assertEqual(sell["status"], "미충족")

    def test_missing_momentum_or_flow_is_not_a_no_signal_or_current_judgement(self):
        missing_momentum = etf_item(momentum=None, momentum_score=None)
        action = action_for(missing_momentum)
        evidence = action["judgment_evidence"]
        self.assertEqual(action["action"], "판단보류")
        self.assertFalse(action["eligible_as_current_signal"])
        self.assertEqual(evidence["metrics"]["momentum_20d"]["availability_status"], "평가 불가")
        self.assertEqual(evidence["holding_risk"]["sell_review"]["status"], "평가 불가")

        missing_flow = etf_item(flow=None, flow_score=None)
        action = action_for(missing_flow, is_holding=False)
        evidence = action["judgment_evidence"]
        self.assertEqual(action["action"], "판단보류")
        self.assertFalse(action["eligible_as_current_signal"])
        self.assertEqual(evidence["metrics"]["fund_flow_20d"]["availability_status"], "평가 불가")
        self.assertEqual(evidence["opportunity"]["status"], "not_evaluable")

    def test_optional_trend_metric_can_be_absent_when_existing_coverage_still_passes(self):
        item = etf_item(momentum=-12, flow=-100, momentum_score=20, band_score=None, flow_score=10)
        item["components"].update({"band_position_pct": None, "band_252d_period": None,
                                   "momentum_60d_pct": None, "momentum_60d_score": None,
                                   "momentum_60d_period": None})
        action = action_for(item)
        evidence = action["judgment_evidence"]
        self.assertEqual(action["coverage_pct"], 80)
        self.assertEqual(action["action"], "매도 검토")
        self.assertTrue(action["eligible_as_current_signal"])
        self.assertEqual(evidence["metrics"]["trend_score_input"]["availability_status"], "평가 불가")

    def test_stale_and_unknown_target_inputs_cannot_be_current_signals(self):
        stale = etf_item()
        stale["components"].update({
            "observation_date": "2026-11-20", "close_as_of": "2026-11-20",
            "market_data_freshness_status": "stale",
        })
        action = action_for(stale)
        evidence = action["judgment_evidence"]
        self.assertFalse(action["eligible_as_current_signal"])
        self.assertEqual(evidence["judgment_status"], "stale")
        self.assertEqual(evidence["holding_risk"]["sell_review"]["status"], "평가 불가")
        self.assertEqual(evidence["metrics"]["momentum_20d"]["value"], -12)

        unknown = etf_item()
        unknown["components"]["judgment_target_date"] = None
        discovery = current_discovery(unknown)
        discovery["judgment_target_date"] = None
        discovery["judgment_target_date_source"] = None
        result = build_investment_actions(discovery, {}, [], {})
        evidence = result["actions"][0]["judgment_evidence"]
        self.assertEqual(evidence["judgment_status"], "unknown")
        self.assertFalse(evidence["eligible_as_current_signal"])
        self.assertEqual(evidence["opportunity"]["conditions"]["strong_buy_review"]["status"], "평가 불가")

    def test_failed_provenance_validation_preserves_last_saved_action_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "investment_actions.json"
            last_good = '{"rule_version":"legacy-unknown","actions":[{"action":"보유 유지"}]}\n'
            path.write_text(last_good, encoding="utf-8")
            invalid_discovery = {
                "universe_status": "unconfirmed",
                "judgment_target_date": None,
                "all_results": [],
            }
            with self.assertRaisesRegex(RuntimeError, "분석 유니버스가 검증되지 않았거나 결과가 없습니다"):
                save_investment_actions(invalid_discovery, {"actions": []}, str(path))
            self.assertEqual(path.read_text(encoding="utf-8"), last_good)
            self.assertFalse(Path(str(path) + ".tmp").exists())
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["rule_version"], "legacy-unknown")


if __name__ == "__main__":
    unittest.main()
