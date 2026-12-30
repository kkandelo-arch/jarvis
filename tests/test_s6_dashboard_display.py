"""S6-3 대시보드 쉬운 표시 개편·백테스트 노이즈 배지 제거 검증."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "docs" / "index.html"


class S6DashboardDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = HTML_PATH.read_text(encoding="utf-8")

    def test_freshness_ui_helper_markers_intact(self):
        self.assertIn("// BEGIN DECISION FRESHNESS UI HELPERS", self.html)
        self.assertIn("// END DECISION FRESHNESS UI HELPERS", self.html)

    def test_w14_plain_korean_indicators_present(self):
        self.assertIn("급락 안전장치 발동", self.html)
        self.assertIn("위험조정 모멘텀", self.html)
        self.assertIn("저변동·안정성", self.html)
        self.assertIn("3개월 고점 대비", self.html)
        self.assertIn("1년 고점 대비", self.html)
        self.assertIn("후보 제외 사유", self.html)

    def test_backtest_unverified_noise_badge_removed(self):
        self.assertNotIn("백테스트 ${detail} · 참고용", self.html)
        self.assertIn("과거 성과 부진 · 주의", self.html)
        self.assertIn("7년 실측 모델 기준", self.html)

    def test_modal_displays_w14_fields(self):
        self.assertIn('addLine("급락 안전장치"', self.html)
        self.assertIn('addLine("최근 1개월 수익률"', self.html)
        self.assertIn('addLine("3개월 고점 대비"', self.html)
        self.assertIn('addLine("1년 고점 대비"', self.html)
        self.assertIn('addLine("신규 투자 가능성"', self.html)

    def test_work_state_version_65(self):
        ws = (ROOT / "docs" / "JARVIS_WORK_STATE.md").read_text(encoding="utf-8")
        m_ver = re.search(r"기록 버전:\s*(\d+)", ws)
        self.assertIsNotNone(m_ver)
        self.assertGreaterEqual(int(m_ver.group(1)), 65)
        self.assertIn("- v65 2026-12-29", ws)

    def test_added_ui_strings_have_no_emojis(self):
        pat = re.compile("[\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u27BF]+")
        for line in self.html.splitlines():
            if any(k in line for k in ("급락 안전장치", "위험조정 모멘텀", "후보 제외 사유", "과거 성과 부진")):
                self.assertEqual(pat.findall(line), [], f"이모지 발견: {line}")

    def test_real_json_keys_bound_and_stale_keys_absent(self):
        expected = [
            "w14.msci_momentum_score",
            "w14.tsmom_score",
            "w14.stability_score",
            "w14.drawdown_60d_pct",
            "w14.drawdown_252d_pct",
            "a.investable === false",
            "a.investability_failed_reasons",
            "c.w14_msci_momentum_score",
            "c.w14_tsmom_score",
            "c.w14_stability_score",
            "c.drawdown_60d_pct",
            "c.drawdown_252d_pct",
            "w14Modal.drawdown_60d_pct",
            "w14Modal.drawdown_252d_pct",
            "actionRecord.investable === false",
            "actionRecord.investability_failed_reasons",
        ]
        for key in expected:
            self.assertIn(key, self.html, f"필수 실제 키 누락: {key}")

        stale_patterns = [
            r"\b(?:a|actionRecord)\.investability\b",
            r"\bw14\.(?:mom_risk_adj_score|trend_score|low_vol_dd_score|dd_60d_pct|dd_252d_pct)\b",
            r"\bc\.(?:mom_risk_adj_score|trend_score|low_vol_dd_score|dd_60d_pct|dd_252d_pct)\b",
            r"\bw14Modal\.(?:dd_60d_pct|dd_252d_pct)\b",
        ]
        for pat in stale_patterns:
            self.assertIsNone(re.search(pat, self.html), f"구 키 잔존 패턴: {pat}")

    def test_crisis_bypass_scoped_to_holdings(self):
        self.assertIn("a.holding && a.crisis_bypass_triggered", self.html)
        self.assertIn("(heldDecision || actionRecord.holding) && actionRecord.crisis_bypass_triggered", self.html)


if __name__ == "__main__":
    unittest.main()
