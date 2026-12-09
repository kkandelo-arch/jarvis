"""Browser-rendering tests for the system health panel in docs/index.html."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "docs" / "index.html"
BEGIN = "// BEGIN KRX HEALTH UI RENDERER"
END = "// END KRX HEALTH UI RENDERER"


def find_chrome():
    configured = os.environ.get("CHROME_PATH")
    candidates = [configured, shutil.which("chrome"), shutil.which("chrome.exe")] + [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")]
    if os.name == "nt":
        candidates.extend([
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ])
    return next((Path(path) for path in candidates if path and Path(path).is_file()), None)


def renderer_source():
    source = HTML_PATH.read_text(encoding="utf-8")
    start = source.index(BEGIN) + len(BEGIN)
    end = source.index(END, start)
    return source[start:end]


class SystemHealthUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if not cls.chrome:
            raise RuntimeError("Chrome executable not found; set CHROME_PATH to run UI rendering tests")
        cls.renderer = renderer_source()

    def render(self, checks, attempt):
        payload = json.dumps({"checks": checks, "attempt": attempt}, ensure_ascii=False)
        harness = f"""<!doctype html><meta charset="utf-8"><body><script>
{self.renderer}
const fixture = {payload};
document.body.innerHTML = renderKrxHealthSection(fixture.checks, fixture.attempt);
document.body.dataset.latestAttemptFailed = String(hasFailedKrxAttempt(fixture.attempt));
</script></body>"""
        with tempfile.TemporaryDirectory(prefix="jarvis-health-ui-") as temp_dir:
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

    def test_close_3_of_3_and_nav_2_of_3_render_separately(self):
        checks = [
            {
                "data_type": "KRX 가격(종가)", "source_as_of": "2026-12-02",
                "fetched_at": "2026-12-03T00:00:00Z", "valid_ticker_count": 3,
                "total_ticker_count": 3, "quality_status": "normal",
            },
            {
                "data_type": "KRX NAV", "source_as_of": "2026-12-02",
                "fetched_at": "2026-12-03T00:00:00Z", "valid_ticker_count": 2,
                "total_ticker_count": 3, "quality_status": "partial",
            },
        ]
        dom = self.render(checks, {"status": "success", "at": "2026-12-03T00:01:00Z"})
        self.assertIn("KRX 가격(종가)", dom)
        self.assertIn("KRX NAV", dom)
        self.assertIn("2026-12-02", dom)
        self.assertIn(">3/3<", dom)
        self.assertIn(">2/3<", dom)
        self.assertIn(">정상<", dom)
        self.assertIn(">부분<", dom)
        self.assertIn("마지막 성공 수집 시각", dom)
        self.assertIn('title="2026-12-03T00:00:00Z"', dom)

    def test_legacy_health_without_new_fields_renders_unknown_values(self):
        dom = self.render([], None)
        self.assertIn("KRX 가격(종가)", dom)
        self.assertIn("KRX NAV", dom)
        self.assertGreaterEqual(dom.count("확인 불가"), 8)
        self.assertIn("최근 KRX 갱신 시도: 확인 불가", dom)

    def test_failed_latest_attempt_keeps_last_success_and_marks_failure(self):
        checks = [
            {
                "data_type": "KRX 가격(종가)", "source_as_of": "2026-12-01",
                "fetched_at": "2026-12-02T00:00:00Z", "valid_ticker_count": 3,
                "total_ticker_count": 3, "quality_status": "normal",
            },
            {
                "data_type": "KRX NAV", "source_as_of": "2026-12-01",
                "fetched_at": "2026-12-02T00:00:00Z", "valid_ticker_count": 3,
                "total_ticker_count": 3, "quality_status": "normal",
            },
        ]
        attempt = {"status": "failed", "at": "2026-12-03T01:15:00Z", "error": "KRX request timed out"}
        dom = self.render(checks, attempt)
        self.assertIn("2026-12-01", dom)
        self.assertIn("KRX request timed out", dom)
        self.assertIn("최근 KRX 갱신 시도: 실패", dom)
        self.assertIn('class="krx-latest-attempt failed"', dom)
        self.assertIn('data-latest-attempt-failed="true"', dom)


if __name__ == "__main__":
    unittest.main()
