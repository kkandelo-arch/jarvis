"""Mobile full-page checks using the real dashboard with local, in-memory JSON fixtures."""
import asyncio
import base64
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import urllib.request
import tempfile
import unittest

import websockets

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "docs" / "index.html"
CAPTURE_DIR = Path(r"C:\Users\YNA\Documents\Codex\jarvis-ui-captures")


def find_chrome():
    candidates = [os.environ.get("CHROME_PATH"), shutil.which("chrome"), shutil.which("chrome.exe")] + [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")]
    if os.name == "nt":
        candidates += [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                      r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    return next((Path(x) for x in candidates if x and Path(x).is_file()), None)


def saved_data(name):
    path = ROOT / "data" / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def fixture_set(state):
    holdings = saved_data("holdings.json") or []
    if not holdings:
        holdings = [{"ticker": "069500", "name": "KODEX 200", "quantity": 1, "avg_price": 10000}]
    holdings = [dict(x) for x in holdings]
    first = holdings[0]
    first["name"] = "TIGER \ubbf8\uad6d\ub098\uc2a4\ub2e5100"
    ticker = str(first.get("ticker", "069500"))
    actions = {
        "timestamp": "2026-12-02T00:08:00Z",
        "actions": [{
            "ticker": ticker, "name": first["name"], "holding": True,
            "action": "\ub9e4\ub3c4 \uac80\ud1a0", "action_label": "\ub9e4\ub3c4 \uac80\ud1a0",
            "holding_action": "\ub9e4\ub3c4 \uac80\ud1a0", "holding_action_label": "\ub9e4\ub3c4 \uac80\ud1a0",
            "reason": "\ucd5c\uadfc \ud558\ub77d\uacfc \uc790\uae08 \uc720\ucd9c\uc744 \ud655\uc778\ud558\uc138\uc694.",
            "holding_reason": "\ucd5c\uadfc \ud558\ub77d\uacfc \uc790\uae08 \uc720\ucd9c\uc744 \ud655\uc778\ud558\uc138\uc694.",
            "score": 24, "coverage_pct": 92,
            "fund_flow_net_eok": -18.4,
            "nav": 12290, "nav_as_of": "2026-12-02", "premium_discount_pct": 0.45,
            "nav_price_status": "verified",
            "market_data_freshness_status": "current",
            "observation_date": "2026-12-02", "judgment_target_date": "2026-12-02",
            "close_as_of": "2026-12-02", "nav": None, "nav_as_of": None,
            "premium_discount_pct": None, "nav_price_status": "unavailable",
            "nav_price_notice": "NAV \ub300\ube44 \ub9e4\ub9e4 \uac00\uaca9 \ubbf8\uac80\uc99d",
        }],
    }
    pipeline = {"status": "success", "target_market_date": "2026-12-02",
                "timestamp": "2026-12-02T00:00:00Z", "completed_at": "2026-12-02T00:10:00Z"}
    if state == "failed":
        pipeline.update(status="failed", target_market_date=None, completed_at=None,
                        failed_at="2026-12-03T00:00:00Z", error="mock collection failure")
    elif state == "missing_date":
        actions["actions"][0].update(judgment_target_date=None, observation_date=None,
                                     close_as_of=None, market_data_freshness_status="unknown")
    elif state == "empty":
        actions["actions"] = []
        pipeline.update(status="failed", target_market_date=None, completed_at=None)
    health = saved_data("system_health.json") or {"checks": []}
    portfolio = saved_data("portfolio_snapshot.json") or {}
    portfolio = dict(portfolio)
    portfolio["market_data_as_of"] = "2026-12-02"
    portfolio["items"] = [{"ticker": ticker, "current_price": 12345}]
    data = {
        "holdings.json": holdings,
        "portfolio_snapshot.json": portfolio,
        "investment_actions.json": actions,
        "daily_data_pipeline.json": pipeline,
        "system_health.json": health,
        "priority_holdings_refresh.json": saved_data("priority_holdings_refresh.json"),
        "etf_discovery.json": saved_data("etf_discovery.json"),
        "risk_score.json": saved_data("risk_score.json"),
        "risk_alerts.json": saved_data("risk_alerts.json"),
        "backtest_result.json": saved_data("backtest_result.json"),
        "custom_universe.json": saved_data("custom_universe.json"),
        "etf_top30.json": saved_data("etf_top30.json"),
        "etf_ranking.json": saved_data("etf_ranking.json"),
        "krx_etf_listing_master.json": saved_data("krx_etf_listing_master.json"),
        "krx_etf_product_details.json": saved_data("krx_etf_product_details.json"),
        "dc_etf_pre_screen.json": saved_data("dc_etf_pre_screen.json"),
        "etf_holdings_coverage.json": saved_data("etf_holdings_coverage.json"),
        "constituent_market_signals.json": saved_data("constituent_market_signals.json"),
    }
    data["risk_alerts.json"] = {"alerts": [
        {"ticker": ticker, "message": "이 종목 전용 경보: 거래량 급증"},
        {"ticker": "OTHER-ETF", "message": "다른 종목 경보 누출 확인용"},
    ]}
    if state == "empty":
        for key in list(data):
            if key != "holdings.json":
                data[key] = None
    return data


def replace_function(source, start_marker, end_marker, replacement):
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    return source[:start] + replacement + source[end:]


def mocked_page(state, mode="inspect"):
    source = HTML_PATH.read_text(encoding="utf-8")
    fixtures = json.dumps(fixture_set(state), ensure_ascii=False).replace("</", "<\\/")
    source = source.replace('const REPO_RAW = "https://raw.githubusercontent.com/kkandelo-arch/jarvis/main/data/";',
                            "const MOCK_DATA = " + fixtures + ";\nconst REPO_RAW = \"http://127.0.0.1/mock/\";")
    source = replace_function(source, "async function fetchJson(name) {", "function fmtNum",
                              "async function fetchJson(name) { return MOCK_DATA[name] ?? null;\n}\n\n")
    source = replace_function(source, "async function fetchLiveQuotes(tickers) {", "function showToast",
                              "async function fetchLiveQuotes(tickers) { return null;\n}\n\n")
    source = replace_function(source, "async function loadHoldings() {", "async function postAction",
                              "async function loadHoldings() { return MOCK_DATA[\"holdings.json\"] || [];\n}\n\n")
    source=source.replace("width=device-width, initial-scale=1.0, viewport-fit=cover", "width=390, initial-scale=1.0, viewport-fit=cover")
    if mode == "detail":
        test_script = "<script>window.__captureDetail=true;</script>"
    else:
        test_script = "<script>window.__captureDetail=false;</script>"
    source=source.rsplit("loadDashboard();",1)[0]+"window.__dashboardReady = loadDashboard();"+source.rsplit("loadDashboard();",1)[1]
    return source.replace("</body>", test_script + "</body>")


def remove_chrome_profile(path, timeout=5.0):
    """Remove a Chrome profile; helper processes such as crashpad may still be writing to it."""
    deadline = time.time() + timeout
    while True:
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.time() >= deadline:
                shutil.rmtree(path, ignore_errors=True)
                return
            time.sleep(0.1)


class MobileDashboardUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if not cls.chrome:
            raise RuntimeError("Chrome executable not found; set CHROME_PATH")

    def run_page(self, html, screenshot=None):
        with tempfile.TemporaryDirectory(prefix="jarvis-mobile-ui-") as temp:
            page = Path(temp) / "index.html"
            profile = Path(tempfile.mkdtemp(prefix="jarvis-mobile-chrome-"))
            page.write_text(html, encoding="utf-8")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            process = subprocess.Popen(
                [str(self.chrome), "--headless=new", "--disable-gpu", "--no-sandbox",
                 "--remote-allow-origins=*", f"--remote-debugging-port={port}",
                 "--force-device-scale-factor=1", "--window-size=390,844",
                 f"--user-data-dir={profile}", "about:blank"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            try:
                target = None
                deadline = time.time() + 15
                while time.time() < deadline and target is None:
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as response:
                            targets = json.loads(response.read().decode("utf-8"))
                        target = next((item for item in targets if item.get("type") == "page"), None)
                    except Exception:
                        time.sleep(0.1)
                if target is None:
                    raise RuntimeError("Chrome DevTools page target did not start")
                ws_url = target["webSocketDebuggerUrl"]

                async def cdp_session():
                    async with websockets.connect(ws_url, origin=f"http://127.0.0.1:{port}", max_size=64_000_000) as ws:
                        next_id = 0
                        async def command(method, params=None):
                            nonlocal next_id
                            next_id += 1
                            cmd_id = next_id
                            await ws.send(json.dumps({"id": cmd_id, "method": method, "params": params or {}}))
                            while True:
                                message = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                                if message.get("id") == cmd_id:
                                    if "error" in message:
                                        raise RuntimeError(message["error"])
                                    return message.get("result", {})
                        await command("Page.enable")
                        await command("Runtime.enable")
                        await command("Emulation.setDeviceMetricsOverride", {
                            "width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True,
                        })
                        await command("Page.navigate", {"url": page.as_uri()})
                        expression = """(() => ({ ready: !!document.querySelector('.holding-row') && !!document.querySelector('#portfolioSection'), width: innerWidth, error: document.querySelector('#main .empty')?.innerText || '' }))()"""
                        state = {}
                        until = time.time() + 15
                        while time.time() < until:
                            result = await command("Runtime.evaluate", {"expression": expression, "returnByValue": True})
                            state = result.get("result", {}).get("value", {})
                            if state.get("ready"):
                                break
                            await asyncio.sleep(0.05)
                        if not state.get("ready"):
                            raise AssertionError(f"Dashboard did not finish loading: {state}")
                        if state.get("width") != 390:
                            raise AssertionError(f"CSS viewport is {state.get('width')}px, expected 390px")
                        inspect_expression = """(() => {
 const root=document.documentElement, mode=window.__captureDetail;
 const row=document.querySelector('.holding-row'), portfolio=document.querySelector('#portfolioSection');
 const homeOverflow=root.scrollWidth>innerWidth || [...document.querySelectorAll('#screen-holdings .decision-name,#screen-holdings .item-name,#screen-holdings .decision-row .badge')].some(e=>{const r=e.getBoundingClientRect();return r.right>innerWidth+1 || e.scrollWidth>e.clientWidth+1;});
 const savedText=portfolio?.textContent||'';
 root.dataset.viewport=String(innerWidth);
 root.dataset.homeOverflow=String(homeOverflow);
 root.dataset.savedPriceBasis=String(savedText.includes(String.fromCharCode(0xCD5C,0xADFC,32,0xC800,0xC7A5,32,0xAC00,0xACA9,32,0xAE30,0xC900)));
 root.dataset.savedPriceRealtime=String(savedText.includes(String.fromCharCode(0xC2E4,0xC2DC,0xAC04)));
 if(mode || document.documentElement.dataset.mobileResult!=='done'){
   row.click();
   const overlay=document.getElementById('stockDetailOverlay');
   const details=document.querySelector('#stockDetailContent details'); if(details)details.open=true;
   const title=document.getElementById('stockDetailTitle'), close=document.getElementById('closeStockDetailBtn');
   const rows=[...document.querySelectorAll('#stockDetailContent .component-row')];
   const detailOverflow=root.scrollWidth>innerWidth || [title,close,...rows].some(e=>{const r=e.getBoundingClientRect();return r.left < -1 || r.right>innerWidth+1 || e.scrollWidth>e.clientWidth+1;});
   root.dataset.opened=String(overlay.getAttribute('aria-hidden')==='false');
   root.dataset.hasEvidence=String(!!document.querySelector('#stockDetailContent details summary'));
   root.dataset.evidenceOpen=String(!!details?.open);
   root.dataset.detailOverflow=String(detailOverflow);
   const detailText=document.getElementById('stockDetailContent')?.textContent||'';
   root.dataset.otherTickerAlertMixed=String(detailText.includes('다른 종목 경보 누출 확인용'));
   root.dataset.ownTickerAlertShown=String(detailText.includes('이 종목 전용 경보: 거래량 급증'));
   root.dataset.keyEvidenceVisible=String(!!document.querySelector('#stockDetailContent .stock-detail-key-evidence'));
   if(!mode){close.click();root.dataset.returned=String(overlay.getAttribute('aria-hidden')==='true');}
 }
 root.dataset.mobileResult='done';
 return root.outerHTML;
})()"""
                        metric_result = await command("Runtime.evaluate", {"expression": inspect_expression, "returnByValue": True})
                        if screenshot:
                            capture = await command("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
                            Path(screenshot).write_bytes(base64.b64decode(capture["data"]))
                        dom_result = await command("Runtime.evaluate", {
                            "expression": "document.documentElement.outerHTML", "returnByValue": True,
                        })
                        return dom_result.get("result", {}).get("value", "")

                return asyncio.run(cdp_session())
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                remove_chrome_profile(profile)

    def test_mobile_states_and_detail_interaction(self):
        for state in ("normal", "failed", "missing_date", "empty"):
            with self.subTest(state=state):
                dom = self.run_page(mocked_page(state))
                self.assertIn('data-mobile-result="done"', dom)
                self.assertIn('data-viewport="390"', dom)
                self.assertIn('data-opened="true"', dom)
                self.assertIn('data-returned="true"', dom)
                if state != "empty":
                    self.assertIn('data-has-evidence="true"', dom)
                if state != "empty":
                    self.assertIn('data-evidence-open="true"', dom)
                self.assertIn('data-home-overflow="false"', dom)
                self.assertIn('data-detail-overflow="false"', dom)
                self.assertIn('data-other-ticker-alert-mixed="false"', dom)
                if state != "empty":
                    self.assertIn('data-own-ticker-alert-shown="true"', dom)
                    self.assertIn('data-key-evidence-visible="true"', dom)
                if state == "normal":
                    self.assertIn('data-saved-price-basis="true"', dom)
                    self.assertIn('data-saved-price-realtime="false"', dom)
                if state == "empty":
                    self.assertIn("class=\"decision-empty\"", dom)
                if state in ("failed", "missing_date"):
                    self.assertIn("decision-freshness unknown", dom)
        dom = self.run_page(mocked_page("normal"))
        self.assertIn('id="screen-holdings"', dom)
        self.assertIn('id="dataStatus"', dom)
        self.assertIn('id="todayDecision"', dom)
        self.assertIn('id="portfolioSection"', dom)
        self.assertIn('data-tab-screen="holdings"', dom)
        self.assertIn("먼저 확인할 보유 ETF", dom)
        self.assertIn("실제 판단 기준일: 2026-12-02", dom)
        self.assertLess(dom.index("id=\"dataStatus\""), dom.index("id=\"todayDecision\""))
        self.assertLess(dom.index("id=\"todayDecision\""), dom.index("id=\"portfolioSection\""))
        self.assertIn('data-tab-screen="data"', dom)

    def test_three_tabs_decision_board_and_quick_jump_without_overflow(self):
        dom = self.run_page(mocked_page("normal"))
        self.assertIn('data-tab-screen="holdings"', dom)
        self.assertIn('data-tab-screen="discovery"', dom)
        self.assertIn('data-tab-screen="data"', dom)
        self.assertNotIn('data-tab-screen="decisions"', dom)
        self.assertNotIn('data-tab-screen="watch"', dom)
        self.assertIn('id="decisionBoardSection"', dom)
        self.assertIn('id="decisionFilterChips"', dom)
        self.assertIn('data-jump-tab="discovery"', dom)
        self.assertIn('data-jump-tab="data"', dom)
        self.assertIn('id="watchTabBadge"', dom)
        self.assertIn('id="copySubJsonBtn"', dom)

    def test_save_home_and_detail_mobile_captures(self):
        CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        home = CAPTURE_DIR / "jarvis-home-mobile.png"
        detail = CAPTURE_DIR / "jarvis-etf-detail-mobile.png"
        self.run_page(mocked_page("normal", "home"), str(home))
        self.run_page(mocked_page("normal", "detail"), str(detail))
        self.assertTrue(home.is_file() and home.stat().st_size > 10_000)
        self.assertTrue(detail.is_file() and detail.stat().st_size > 10_000)


if __name__ == "__main__":
    unittest.main()
