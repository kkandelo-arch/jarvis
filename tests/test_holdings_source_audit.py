import json
import tempfile
import unittest
from pathlib import Path
from holdings_source_audit import main


class HoldingsSourceAuditTests(unittest.TestCase):
    def test_audit_separates_actual_holdings_cu_basket_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            master = root / "master.json"
            cache = root / "cache.json"
            output = root / "coverage.json"
            master.write_text(json.dumps({"date_used": "20261201", "etfs": [
                {"ticker": "111111", "name": "Issuer ETF", "brand": "RISE"},
                {"ticker": "222222", "name": "CU ETF", "brand": "TIGER"},
                {"ticker": "333333", "name": "Missing ETF", "brand": "KODEX"},
            ]}), encoding="utf-8")
            cache.write_text(json.dumps({"holdings": {
                "111111": {"composition_type": "FUND_HOLDINGS", "full_list": True, "weight_coverage_pct": 100, "items": [["A", 1.0]]},
                "222222": {"composition_type": "CU_BASKET", "full_list": True, "weight_coverage_pct": 100, "items": [["B", 1.0]]},
            }}), encoding="utf-8")
            import holdings_source_audit as audit
            old = audit.MASTER, audit.CACHE, audit.OUTPUT
            try:
                audit.MASTER, audit.CACHE, audit.OUTPUT = master, cache, output
                audit.main()
                result = json.loads(output.read_text(encoding="utf-8"))
                self.assertEqual(result["counts"]["actual_fund_holdings"], 1)
                self.assertEqual(result["counts"]["cu_basket_only"], 1)
                self.assertEqual(result["counts"]["not_collected"], 1)
                self.assertEqual(result["issuer_supplement_queue_count"], 2)
            finally:
                audit.MASTER, audit.CACHE, audit.OUTPUT = old
