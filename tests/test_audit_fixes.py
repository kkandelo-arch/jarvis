"""Regression tests for full-repository audit Wave A & Wave B fixes."""
import datetime as dt
import importlib
import json
import math
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import data_freshness
import json_io

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestJsonSafetyAndDataIntegrity(unittest.TestCase):
    def test_sanitize_and_atomic_write_replaces_nan_and_inf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sample.json"
            payload = {
                "nan": float("nan"),
                "inf": float("inf"),
                "ninf": float("-inf"),
                "nested": [1, float("nan"), {"ok": 3.5}],
            }
            json_io.atomic_write_json(path, payload)
            raw = path.read_text(encoding="utf-8")
            parsed = json.loads(
                raw,
                parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)),
            )
            self.assertIsNone(parsed["nan"])
            self.assertIsNone(parsed["inf"])
            self.assertIsNone(parsed["ninf"])
            self.assertEqual(parsed["nested"], [1, None, {"ok": 3.5}])

    def test_all_committed_data_json_files_are_strict_standard_json(self):
        data_dir = ROOT / "data"
        invalid = []
        for path in sorted(data_dir.glob("*.json")):
            try:
                json.loads(
                    path.read_text(encoding="utf-8"),
                    parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"non-standard {c}")),
                )
            except Exception as exc:
                invalid.append(f"{path.name}: {exc}")
        self.assertEqual(invalid, [])


class TestFreshnessAndSafeImports(unittest.TestCase):
    def test_build_etf_master_payload_includes_fetched_at(self):
        import build_etf_master_list as bem

        payload = bem.build_etf_master_payload(
            "20261229",
            [{"ticker": "069500", "name": "KODEX 200"}],
            response_source_date="20261229",
        )
        self.assertIn("fetched_at", payload)
        meta = data_freshness.build_freshness_metadata(payload)
        self.assertEqual(meta["freshness_status"], "정상")

    def test_risk_score_payload_includes_fetched_at(self):
        import risk_score as rs

        now = dt.datetime(2026, 12, 31, 4, 0, tzinfo=dt.timezone.utc)
        comps = {
            "vix": {"raw": 15.0, "score": 20, "as_of": "2026-12-29", "status": "정상", "error": None},
            "high_yield_spread": {"raw": 3.0, "score": 20, "as_of": "2026-12-29", "status": "정상", "error": None},
            "yield_curve_10y2y": {"raw": 0.5, "score": 20, "as_of": "2026-12-29", "status": "정상", "error": None},
            "kospi_drawdown_pct": {"raw": -2.0, "score": 15, "as_of": "2026-12-29", "status": "정상", "error": None},
        }
        payload = rs.build_risk_result(comps, {}, now=now)
        self.assertIn("fetched_at", payload)
        meta = data_freshness.build_freshness_metadata(payload, now=now)
        self.assertEqual(meta["freshness_status"], "정상")

    def test_dart_modules_import_without_api_key_in_env(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DART_API_KEY", None)
            import build_dart_corp_map
            import dart_smart_score

            importlib.reload(build_dart_corp_map)
            importlib.reload(dart_smart_score)
            self.assertEqual(build_dart_corp_map.DART_API_KEY, "")
            self.assertEqual(dart_smart_score.DART_API_KEY, "")


class TestHolidayAndPortfolioModernization(unittest.TestCase):
    def test_risk_monitor_market_session_treats_krx_holiday_as_closed(self):
        import risk_monitor

        # 2026-12-31 is KRX year-end market holiday; 04:00 UTC == 13:00 KST
        holiday_utc = dt.datetime(2026, 12, 31, 4, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(risk_monitor._market_session(holiday_utc), "regular_close")

        # 2026-12-29 is a regular trading Tuesday; 04:00 UTC == 13:00 KST
        trading_utc = dt.datetime(2026, 12, 29, 4, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(risk_monitor._market_session(trading_utc), "intraday_provisional")

    def test_portfolio_analysis_uses_discovery_cache_before_remote(self):
        import portfolio_analysis as pa

        fake_discovery = {
            "market_data_as_of": "2026-12-29",
            "all_scored": [{"ticker": "069500", "price": 41250}],
        }
        with mock.patch.object(pa, "_load_discovery_price_index", return_value=({"069500": (41250.0, "2026-12-29")}, "2026-12-29")):
            price, as_of = pa.get_current_price("069500")
            self.assertEqual(price, 41250.0)
            self.assertEqual(as_of, "2026-12-29")
            

class TestWorkflowSafetyGuards(unittest.TestCase):
    def test_write_workflows_have_concurrency_timeout_and_no_bare_no_rebase_pull(self):
        wf_dir = ROOT / ".github" / "workflows"
        missing_concurrency = []
        missing_timeout = []
        bare_pull = []
        for wf in sorted(wf_dir.glob("*.yml")):
            text = wf.read_text(encoding="utf-8")
            if "contents: write" not in text:
                continue
            if "concurrency:" not in text:
                missing_concurrency.append(wf.name)
            if "timeout-minutes:" not in text:
                missing_timeout.append(wf.name)
            if "git pull --no-rebase -X ours" in text:
                bare_pull.append(wf.name)
        self.assertEqual(missing_concurrency, [])
        self.assertEqual(missing_timeout, [])
        self.assertEqual(bare_pull, [])


if __name__ == "__main__":
    unittest.main()
