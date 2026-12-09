import json
import unittest
from pathlib import Path

from etf_discovery import validate_universe_payload


def make_record(ticker, category, name, index_name, multiple=1, reit=False):
    return {
        "ticker": ticker,
        "isin": f"KR7{ticker}00000",
        "name": name,
        "issuer": "Example Asset Management",
        "fund_type": "수익증권형",
        "underlying_index": index_name,
        "tracking_multiple": multiple,
        "source_url": "https://kind.krx.co.kr/example",
        "source_checked_at": "2026-12-02T05:00:00Z",
        "source_status": "live_verified",
        "analysis_universe_status": category,
        "eligibility_status": "not_legally_assessed",
        "universe_inclusion_status": "included" if category == "included" else category,
        "is_reit_etf": reit,
        "decision_reason": "test fixture",
        "checked_at": "2026-12-02T12:00:00Z",
    }


def make_payload():
    records = [
        make_record("069500", "included", "KODEX 200", "KOSPI 200"),
        make_record("122630", "excluded_leverage", "KODEX 레버리지", "KOSPI 200 2X", 2),
        make_record("114800", "excluded_inverse", "KODEX 인버스", "KOSPI 200", -1),
        make_record("130680", "excluded_futures", "TIGER 원유선물", "WTI 선물", 1),
        make_record("140710", "excluded_reit", "KODEX 한국리츠", "한국 리츠 지수", 1, True),
    ]
    counts = {
        "included": 1,
        "excluded_leverage": 1,
        "excluded_inverse": 1,
        "excluded_futures": 1,
        "excluded_reit": 1,
    }
    return {
        "schema_version": 2,
        "status": "simplified_screen_ready",
        "account_type": "DC",
        "scope": "market_wide_current_krx_etf_population",
        "as_of": "2026-12-02T12:00:00Z",
        "source": "KRX current ETF master + KRX KIND product details",
        "eligibility_policy": {
            "classification_mode": "simplified_analysis_universe_screen",
            "legal_eligibility_certification": False,
            "broker_execution_validation": False,
            "provider_specific_universes": False,
            "account_level_limits_in_scope": False,
        },
        "audit": {
            "krx_master_count": 5,
            "krx_master_as_of": "2026-12-02",
            "classified_count": 5,
            "included_count": 1,
            "excluded_count": 4,
            "needs_review_count": 0,
            "category_counts": counts,
        },
        "classification_records": records,
        "etfs": [records[0].copy()],
    }


class DcEtfUniverseTests(unittest.TestCase):
    def test_accepts_simplified_policy_without_legal_document_fields(self):
        self.assertEqual(
            validate_universe_payload(make_payload()),
            [("069500", "KODEX 200", "Jarvis ETF 분석 유니버스")],
        )

    def test_excludes_leverage_inverse_futures_and_reit_from_analysis_list(self):
        result = validate_universe_payload(make_payload())
        self.assertEqual([item[0] for item in result], ["069500"])

    def test_accepts_synthetic_standard_one_x_etf(self):
        payload = make_payload()
        synthetic = make_record(
            "18A2R0", "included", "TIGER 합성 KOSPI 200", "KOSPI 200", 1
        )
        payload["classification_records"].append(synthetic)
        payload["etfs"].append(synthetic.copy())
        payload["audit"]["krx_master_count"] += 1
        payload["audit"]["classified_count"] += 1
        payload["audit"]["included_count"] += 1
        payload["audit"]["category_counts"]["included"] += 1
        self.assertEqual(len(validate_universe_payload(payload)), 2)

    def test_rejects_reit_if_included(self):
        payload = make_payload()
        reit = payload["classification_records"][-1].copy()
        reit["universe_inclusion_status"] = "included"
        reit["analysis_universe_status"] = "included"
        payload["etfs"].append(reit)
        payload["audit"]["included_count"] += 1
        payload["audit"]["excluded_count"] -= 1
        payload["audit"]["category_counts"]["included"] += 1
        payload["audit"]["category_counts"]["excluded_reit"] -= 1
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_non_one_x_standard_inclusion(self):
        payload = make_payload()
        payload["classification_records"][0]["tracking_multiple"] = 2
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_stale_or_unverified_product_details(self):
        payload = make_payload()
        payload["classification_records"][0]["source_status"] = "cached_unverified"
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_mismatched_category_audit(self):
        payload = make_payload()
        payload["audit"]["category_counts"]["included"] = 2
        self.assertEqual(validate_universe_payload(payload), [])

    def test_accepts_alphanumeric_ticker(self):
        payload = make_payload()
        payload["classification_records"][0]["ticker"] = "18A2R0"
        payload["etfs"][0]["ticker"] = "18A2R0"
        self.assertEqual(validate_universe_payload(payload)[0][0], "18A2R0")

    def test_current_repository_snapshot_loads_all_included_etfs(self):
        snapshot = json.loads(
            Path("data/dc_etf_universe.json").read_text(encoding="utf-8")
        )
        result = validate_universe_payload(snapshot)
        snap_audit = snapshot["audit"]
        self.assertGreater(len(result), 0)
        self.assertEqual(len(result), snap_audit["included_count"])
        self.assertEqual(snap_audit["krx_master_count"], len(snapshot["classification_records"]))


    def test_needs_review_item_does_not_block_verified_included_etfs(self):
        payload = make_payload()
        review = make_record("200001", "needs_review", "미분류 ETF", "", 1)
        review["underlying_index"] = ""
        review["tracking_multiple"] = None
        payload["classification_records"].append(review)
        payload["audit"]["krx_master_count"] += 1
        payload["audit"]["classified_count"] += 1
        payload["audit"]["needs_review_count"] = 1
        payload["audit"]["category_counts"]["needs_review"] = 1
        self.assertEqual(len(validate_universe_payload(payload)), 1)


    def test_rejects_stale_universe_against_current_krx_master_date(self):
        payload = make_payload()
        self.assertEqual(
            validate_universe_payload(payload, expected_master_as_of="2026-12-03"),
            [],
        )
        self.assertEqual(
            len(validate_universe_payload(payload, expected_master_as_of="2026-12-02")),
            1,
        )


if __name__ == "__main__":
    unittest.main()
