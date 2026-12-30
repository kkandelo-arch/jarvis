"""T-1 설정환매 정산 지연 최신성 인정 및 TOP5 적격 우선·UI 개선 회귀 테스트."""
import unittest
from pathlib import Path

import investment_decisions as idc

ROOT = Path(__file__).resolve().parents[1]


class FlowFreshnessAndUiTests(unittest.TestCase):
    def test_fund_flow_t_minus_1_holiday_gap_is_current(self):
        # 2026-12-25 성탄절 + 주말로 인해 2026-12-28 기준 fund_flow_period.end=2026-12-24 인 정상 사례
        item = {
            "ticker": "418670",
            "name": "테스트 ETF",
            "adjusted_score": 79,
            "coverage_pct": 100,
            "decision": "매수후보",
            "components": {
                "judgment_target_date": "2026-12-28",
                "observation_date": "2026-12-28",
                "close_as_of": "2026-12-28",
                "nav_as_of": "2026-12-28",
                "close": 24770.0,
                "nav": 24676.74,
                "market_data_freshness_status": "current",
                "momentum_20d_pct": 24.94,
                "momentum_score": 100,
                "momentum_20d_period": {"start": "2026-11-27", "end": "2026-12-28", "observations": 21},
                "band_position_pct": 100.0,
                "band_score": 40,
                "band_252d_period": {"start": "2025-12-18", "end": "2026-12-28", "observations": 252},
                "fund_flow_net_eok": 964.27,
                "fund_flow_pct_20d": 64.61,
                "fund_flow_score": 99.0,
                "fund_flow_period": {"start": "2026-11-26", "end": "2026-12-24", "observations": 20, "window": 20},
                "investable": True,
                "investability_failed_reasons": [],
            },
        }
        disc = {
            "universe_status": "simplified_screen_ready",
            "judgment_target_date": "2026-12-28",
            "judgment_target_date_source": "daily_data_pipeline.target_market_date",
            "market_data_as_of": "2026-12-28",
            "source_as_of": "2026-12-28",
            "market_data_source_date_status": "normal",
            "fetched_at": "2026-12-28T23:15:07+00:00",
            "all_results": [item],
        }
        res = idc.build_investment_actions(disc, {}, [], {})
        act = res["actions"][0]
        ev = act["judgment_evidence"]
        self.assertTrue(act["eligible_as_current_signal"])
        self.assertEqual(ev["judgment_status"], "current")
        self.assertEqual(ev["metrics"]["fund_flow_20d"]["availability_status"], "충족")

    def test_fund_flow_stale_beyond_5_days_remains_not_current(self):
        self.assertFalse(idc._date_within_lag("2026-12-15", "2026-12-28", max_lag_days=5))
        self.assertTrue(idc._date_within_lag("2026-12-24", "2026-12-28", max_lag_days=5))
        self.assertFalse(idc._date_within_lag("2026-12-24", "2026-12-28", max_lag_days=0))

    def test_ui_has_quick_search_and_friendly_copy(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="discoveryQuickSearch"', html)
        self.assertIn("오늘 매수 후보", html)
        self.assertNotIn("과거 또는 최신성 확인 불가", html)



    def test_etf_check_features_present_and_emoji_free(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        for marker in (
            'id="themeFlowSection"',
            'id="discoveryRankBar"',
            'id="discoveryInvestableOnly"',
            'id="discoveryRankedList"',
            'data-rank-sort="flow"',
            'data-rank-sort="momentum"',
            'data-rank-sort="discount"',
            'data-rank-sort="aum"',
            'id="compareTray"',
            'id="compareModalOverlay"',
            "function openCompareModal()",
            "유동성 미달 등 제외",
        ):
            self.assertIn(marker, html, f"누락 마커: {marker}")
        import re
        pat = re.compile("[\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u27BF]+")
        for line in html.splitlines():
            if any(k in line for k in ("테마별 자금흐름 요약", "지표별 랭킹 TOP", "ETF 나란히 비교", "투자적격만 보기")):
                self.assertEqual(pat.findall(line), [], f"신규 UI 이모지 발견: {line}")


if __name__ == "__main__":
    unittest.main()
