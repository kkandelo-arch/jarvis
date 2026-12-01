import json
import os
import tempfile
import unittest

from etf_discovery import load_universe, validate_universe_payload


def valid_payload():
    def evidence():
        return {
            "legal_source_url": "https://law.go.kr/example",
            "product_structure_source_url": "https://issuer.example/fund",
            "checked_at": "2026-12-02T00:00:00Z",
        }

    return {
        "scope": "market_wide_dc_eligible",
        "account_type": "DC",
        "status": "confirmed",
        "as_of": "2026-12-02",
        "source": "verified common DC ETF universe",
        "audit": {
            "krx_master_as_of": "2026-12-02",
            "krx_master_count": 2,
            "classified_count": 2,
            "eligible_count": 1,
            "ineligible_count": 1,
            "review_required_count": 0,
            "excluded_reit_etf_count": 1,
        },
        "classification_records": [
            {
                "ticker": "123456",
                "eligibility_status": "eligible",
                "is_reit_etf": False,
                "eligibility_evidence": evidence(),
            },
            {
                "ticker": "654321",
                "eligibility_status": "ineligible",
                "is_reit_etf": True,
                "eligibility_evidence": evidence(),
            },
        ],
        "etfs": [
            {
                "ticker": "123456",
                "name": "일반 ETF",
                "tradable": True,
                "eligibility_status": "eligible",
                "is_reit_etf": False,
                "eligibility_evidence": evidence(),
            }
        ],
        "eligibility_policy": {
            "inclusion_only": True,
            "affects_investment_score": False,
            "provider_specific_universes": False,
            "exclude_reit_etfs": True,
        },
    }


class DcEtfUniverseTests(unittest.TestCase):
    def test_accepts_fully_audited_universe_and_excludes_reit_etfs(self):
        self.assertEqual(
            validate_universe_payload(valid_payload()),
            [("123456", "일반 ETF", "DC 공통 거래가능 ETF")],
        )

    def test_rejects_reit_classified_as_eligible(self):
        payload = valid_payload()
        payload["classification_records"][1]["eligibility_status"] = "eligible"
        payload["audit"]["eligible_count"] = 2
        payload["audit"]["ineligible_count"] = 0
        payload["etfs"].append({
            "ticker": "654321",
            "name": "리츠 ETF",
            "tradable": True,
            "eligibility_status": "eligible",
            "is_reit_etf": True,
            "eligibility_evidence": payload["classification_records"][1]["eligibility_evidence"],
        })
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_mismatched_reit_exclusion_audit_count(self):
        payload = valid_payload()
        payload["audit"]["excluded_reit_etf_count"] = 0
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_missing_reit_classification(self):
        payload = valid_payload()
        payload["classification_records"][0].pop("is_reit_etf")
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_universe_that_uses_eligibility_as_a_score(self):
        payload = valid_payload()
        payload["eligibility_policy"]["affects_investment_score"] = True
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_provider_specific_universe(self):
        payload = valid_payload()
        payload["eligibility_policy"]["provider_specific_universes"] = True
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_universe_without_reit_exclusion_policy(self):
        payload = valid_payload()
        payload["eligibility_policy"]["exclude_reit_etfs"] = False
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_unconfirmed(self):
        payload = valid_payload()
        payload["status"] = "unconfirmed"
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_any_review_required_classification(self):
        payload = valid_payload()
        payload["audit"]["krx_master_count"] = 3
        payload["audit"]["classified_count"] = 3
        payload["audit"]["eligible_count"] = 1
        payload["audit"]["ineligible_count"] = 1
        payload["audit"]["review_required_count"] = 1
        payload["classification_records"].append({
            "ticker": "111111",
            "eligibility_status": "review_required",
            "is_reit_etf": False,
            "eligibility_evidence": valid_payload()["classification_records"][0]["eligibility_evidence"],
        })
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_mismatched_audit_counts(self):
        payload = valid_payload()
        payload["audit"]["eligible_count"] = 2
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_missing_per_etf_official_evidence(self):
        payload = valid_payload()
        payload["etfs"][0]["eligibility_evidence"].pop("product_structure_source_url")
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_mismatch_between_classification_and_eligible_list(self):
        payload = valid_payload()
        payload["etfs"] = []
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_duplicate_tickers(self):
        payload = valid_payload()
        payload["classification_records"].append(payload["classification_records"][0])
        payload["audit"]["krx_master_count"] = 3
        payload["audit"]["classified_count"] = 3
        self.assertEqual(validate_universe_payload(payload), [])

    def test_loader_returns_only_eligible_non_reit_etfs(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
            with open(os.path.join(tmp, "data", "dc_etf_universe.json"), "w", encoding="utf-8") as f:
                json.dump(valid_payload(), f)
            old = os.getcwd()
            try:
                os.chdir(tmp)
                loaded = load_universe()
            finally:
                os.chdir(old)
        self.assertEqual([row[0] for row in loaded], ["123456"])


if __name__ == "__main__":
    unittest.main()
