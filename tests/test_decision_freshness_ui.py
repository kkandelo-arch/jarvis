"""Headless Chrome checks for current-versus-recorded decision UI states."""
import json
import os
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from investment_decisions import action_display_label, classify_action


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "docs" / "index.html"
BEGIN = "// BEGIN DECISION FRESHNESS UI HELPERS"
END = "// END DECISION FRESHNESS UI HELPERS"


def find_chrome():
    configured = os.environ.get("CHROME_PATH")
    candidates = [configured, shutil.which("chrome"), shutil.which("chrome.exe")] + [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")]
    if os.name == "nt":
        candidates.extend([
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ])
    return next((Path(path) for path in candidates if path and Path(path).is_file()), None)


def helper_source():
    source = HTML_PATH.read_text(encoding="utf-8")
    start = source.index(BEGIN) + len(BEGIN)
    end = source.index(END, start)
    return source[start:end]


class InlineScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.current = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            self.active = True
            self.current = []

    def handle_data(self, data):
        if self.active:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.active:
            self.scripts.append("".join(self.current))
            self.active = False


class DecisionFreshnessUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if not cls.chrome:
            raise RuntimeError("Chrome executable not found; set CHROME_PATH to run UI rendering tests")
        cls.helpers = helper_source()

    def render_cases(self, cases):
        encoded_cases = json.dumps(cases, ensure_ascii=False)
        harness = f"""<!doctype html><meta charset="utf-8"><body><script>
const escapeHtml = value => String(value ?? "").replace(/[&<>]/g, ch => ({{"&":"&amp;","<":"&lt;",">":"&gt;"}}[ch]));
{self.helpers}
const cases = {encoded_cases};
document.body.innerHTML = cases.map(testCase => {{
  const held = testCase.action.holding ? new Set([String(testCase.action.ticker)]) : new Set();
  const group = splitCurrentNewOpportunities(
    [testCase.action], held, testCase.pipeline, testCase.actionsTimestamp
  );
  const view = getDecisionFreshnessView(testCase.action, testCase.pipeline, testCase.actionsTimestamp);
  const rowLocation = testCase.action.holding ? "held-actions" : group.current.length ? "current-opportunities" : "recorded-opportunities";
  const checkedPremium = hasVerifiedNavPrice(testCase.action) ? testCase.action.premium_discount_pct : "unverified";
  const row = `<div class="decision-row">${{renderDecisionActionLine(testCase.action, testCase.pipeline, testCase.actionsTimestamp, "risk")}}<div class="decision-reason">${{escapeHtml(testCase.action.reason)}}</div><div class="decision-price-evidence" data-verified-premium="${{checkedPremium}}"></div></div>`;
  return `<section id="${{testCase.id}}" data-current-count="${{group.current.length}}" data-recorded-count="${{group.recorded.length}}" data-current-buy-count="${{group.currentBuyReviewCount}}" data-current-held-count="${{testCase.action.holding && view.isCurrent ? 1 : 0}}" data-freshness-state="${{view.state}}" data-observation-date="${{testCase.action.observation_date || "unknown"}}" data-target-date="${{testCase.action.judgment_target_date || "unknown"}}">
    <div class="${{rowLocation}}">${{row}}</div>
  </section>`;
}}).join("");
</script></body>"""
        with tempfile.TemporaryDirectory(prefix="jarvis-decision-ui-") as temp_dir:
            html_path = Path(temp_dir) / "render.html"
            profile_path = Path(temp_dir) / "chrome-profile"
            html_path.write_text(harness, encoding="utf-8")
            result = subprocess.run(
                [
                    str(self.chrome), "--headless=new", "--disable-gpu", "--no-sandbox",
                    "--allow-file-access-from-files", f"--user-data-dir={profile_path}",
                    "--dump-dom", html_path.as_uri(),
                ],
                capture_output=True, timeout=30, check=False,
            )
        stderr = result.stderr.decode("utf-8", errors="replace")
        self.assertEqual(result.returncode, 0, stderr)
        return result.stdout.decode("utf-8", errors="replace")

    @staticmethod
    def decision_record(components, holding, ticker="069500"):
        item = {"ticker": ticker, "name": "KODEX 200", "components": components}
        result = classify_action(item, holding, 55)
        action = {
            **result,
            "ticker": ticker,
            "name": "KODEX 200",
            "holding": holding,
            "action_label": action_display_label(result["action"]),
            "market_data_freshness_status": components.get("market_data_freshness_status"),
            "observation_date": components.get("observation_date"),
            "judgment_target_date": components.get("judgment_target_date"),
            "close_as_of": components.get("close_as_of"),
            "nav": components.get("nav"),
            "nav_as_of": components.get("nav_as_of"),
        }
        return action

    def test_five_scenarios_render_separate_risk_freshness_and_nav_price_states(self):
        base = {
            "momentum_score": 20, "band_score": 30, "supply_score": 10,
            "supply_net_eok": -100, "momentum_20d_pct": -12,
            "band_position_pct": 50, "close": 105,
            "close_as_of": "2026-12-02", "observation_date": "2026-12-02",
            "judgment_target_date": "2026-12-02", "market_data_freshness_status": "current",
        }
        success = {
            "status": "success", "target_market_date": "2026-12-02",
            "timestamp": "2026-12-02T00:00:00Z", "completed_at": "2026-12-02T00:10:00Z",
        }
        make_case = lambda case_id, action, pipeline=success: {
            "id": case_id, "action": action, "pipeline": pipeline,
            "actionsTimestamp": "2026-12-02T00:08:00Z",
        }
        missing_nav = self.decision_record({
            **base, "nav": None, "nav_as_of": None, "premium_discount_pct": None,
            "premium_discount_status": "nav_unavailable",
        }, True)
        strong_opportunity = self.decision_record({
            **base, "momentum_score": 95, "band_score": 90, "supply_score": 90,
            "supply_net_eok": 100, "momentum_20d_pct": 8, "nav": 100,
            "nav_as_of": "2026-11-27", "premium_discount_pct": 5.0,
            "premium_discount_status": "nav_source_date_mismatch",
        }, False)
        sell_with_premium = self.decision_record({
            **base, "nav": 100, "nav_as_of": "2026-12-02", "premium_discount_pct": 5.0,
            "premium_discount_status": "normal",
        }, True)
        stale_history = self.decision_record({
            **base, "close_as_of": "2026-11-20", "observation_date": "2026-11-20",
            "market_data_freshness_status": "stale", "nav": None, "nav_as_of": None,
            "premium_discount_pct": None,
        }, True)
        failed_previous = {
            "ticker": "069500", "name": "KODEX 200", "holding": False,
            "action": "\ub9e4\uc218 \ub300\uae30", "action_label": "\ub9e4\uc218 \ub300\uae30",
            "reason": "\uc774\uc804 \uc800\uc7a5 \ud310\ub2e8 \uadfc\uac70", "nav": 5425.33,
            "premium_discount_pct": 2.76,
        }
        failed_pipeline = {
            "status": "failed", "target_market_date": None,
            "timestamp": "2026-12-03T00:00:00Z", "completed_at": None,
        }
        dom = self.render_cases([
            make_case("nav_missing_sell", missing_nav),
            make_case("stale_nav_opportunity", strong_opportunity),
            make_case("sell_plus_premium", sell_with_premium),
            make_case("stale_history", stale_history),
            make_case("failed_previous_json", failed_previous, failed_pipeline),
        ])
        self.assertIn('id="nav_missing_sell" data-current-count="0" data-recorded-count="0" data-current-buy-count="0" data-current-held-count="1"', dom)
        self.assertIn("\ub9e4\ub3c4 \uc5ec\ubd80 \uc810\uac80", dom)
        self.assertIn("NAV 대비 매매 가격 미검증", dom)
        self.assertIn('id="stale_nav_opportunity" data-current-count="1" data-recorded-count="0" data-current-buy-count="1"', dom)
        self.assertIn("NAV 기준일(2026-11-27)", dom)
        self.assertIn('data-current-held-count="1"', dom.split('id="sell_plus_premium"', 1)[1].split('</section>', 1)[0])
        self.assertIn("NAV 프리미엄 5.00%", dom)
        self.assertIn('data-current-held-count="0"', dom.split('id="stale_history"', 1)[1].split('</section>', 1)[0])
        self.assertIn("다시 확인할 데이터", dom)
        failed_section = dom.split('id="failed_previous_json"', 1)[1].split('</section>', 1)[0]
        self.assertIn('data-recorded-count="1"', failed_section)
        self.assertIn('data-verified-premium="unverified"', failed_section)
        self.assertNotIn("2.76%", failed_section)

    def test_latest_stale_unknown_and_failed_pipeline_are_rendered_distinctly(self):
        success = {
            "status": "success", "target_market_date": "2026-12-02",
            "timestamp": "2026-12-02T00:00:00Z", "completed_at": "2026-12-02T00:10:00Z",
        }
        current_action = {
            "ticker": "123456", "action": "매수 검토", "market_data_freshness_status": "current",
            "observation_date": "2026-12-02", "judgment_target_date": "2026-12-02",
            "close_as_of": "2026-12-02", "nav": 100, "nav_as_of": "2026-12-02",
        }
        cases = [
            {"id": "latest", "action": current_action, "pipeline": success,
             "actionsTimestamp": "2026-12-02T00:08:00Z"},
            {"id": "stale", "action": {
                **current_action, "market_data_freshness_status": "stale",
                "observation_date": "2026-11-20", "close_as_of": "2026-11-20", "nav_as_of": "2026-11-20",
            }, "pipeline": success, "actionsTimestamp": "2026-12-02T00:08:00Z"},
            {"id": "unknown", "action": {
                **current_action, "market_data_freshness_status": "unknown",
                "judgment_target_date": None,
            }, "pipeline": success, "actionsTimestamp": "2026-12-02T00:08:00Z"},
            {"id": "failed_previous", "action": current_action, "pipeline": {
                **success, "status": "failed", "timestamp": "2026-12-03T00:00:00Z",
                "completed_at": None, "target_market_date": None,
            }, "actionsTimestamp": "2026-12-02T00:08:00Z"},
        ]
        dom = self.render_cases(cases)
        self.assertIn('id="latest" data-current-count="1" data-recorded-count="0" data-current-buy-count="1"', dom)
        self.assertIn("data-freshness-state=\"current\"", dom)
        self.assertIn("data-observation-date=\"2026-12-02\"", dom)
        self.assertIn("data-target-date=\"2026-12-02\"", dom)
        self.assertIn('id="stale" data-current-count="0" data-recorded-count="1" data-current-buy-count="0"', dom)
        self.assertIn("data-freshness-state=\"current\"", dom)
        self.assertIn("data-observation-date=\"2026-12-02\"", dom)
        self.assertIn("data-target-date=\"2026-12-02\"", dom)
        self.assertIn('id="unknown" data-current-count="0" data-recorded-count="1" data-current-buy-count="0"', dom)
        self.assertIn('id="failed_previous" data-current-count="0" data-recorded-count="1" data-current-buy-count="0"', dom)

    def test_dashboard_inline_scripts_parse_in_chrome_without_running_the_dashboard(self):
        parser = InlineScripts()
        parser.feed(HTML_PATH.read_text(encoding="utf-8"))
        self.assertTrue(parser.scripts, "No inline scripts found")
        scripts_literal = json.dumps(parser.scripts, ensure_ascii=False).replace("</", "<\\/")
        harness = f"""<!doctype html><meta charset="utf-8"><body><script>
const sources = {scripts_literal};
sources.forEach(source => new Function(source));
document.body.textContent = `Parsed ${{sources.length}} dashboard scripts`;
</script></body>"""
        with tempfile.TemporaryDirectory(prefix="jarvis-dashboard-parse-") as temp_dir:
            html_path = Path(temp_dir) / "parse.html"
            profile_path = Path(temp_dir) / "chrome-profile"
            html_path.write_text(harness, encoding="utf-8")
            result = subprocess.run(
                [
                    str(self.chrome), "--headless=new", "--disable-gpu", "--no-sandbox",
                    f"--user-data-dir={profile_path}", "--dump-dom", html_path.as_uri(),
                ],
                capture_output=True, timeout=30, check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertIn("Parsed", result.stdout.decode("utf-8", errors="replace"))


if __name__ == "__main__":
    unittest.main()
