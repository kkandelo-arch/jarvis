import unittest

from etf_discovery import validate_universe_payload


def valid_payload():
    record = {
        "ticker": "123456",
        "eligibility_status": "eligible",
        "eligibility_evidence": {
            "legal_source_url": "https://law.go.kr/example",
            "product_structure_source_url": "https://issuer.example/fund",
            "checked_at": "2026-12-02T00:00:00Z",
        },
    }
    etf = {
        "ticker": "123456",
        "name": "테스트 ETF",
        "tradable": True,
        "eligibility_status": "eligible",
        "eligibility_evidence": {
            "legal_source_url": "https://law.go.kr/example",
            "product_structure_source_url": "https://issuer.example/fund",
            "checked_at": "2026-12-02T00:00:00Z",
        },
    }
    return {
        "scope": "market_wide_dc_eligible",
        "account_type": "DC",
        "status": "confirmed",
        "as_of": "2026-12-02",
        "source": "verified common DC ETF universe",
        "audit": {
            "krx_master_as_of": "2026-12-02",
            "krx_master_count": 1,
            "classified_count": 1,
            "eligible_count": 1,
            "ineligible_count": 0,
            "review_required_count": 0,
        },
        "classification_records": [record],
        "etfs": [etf],
        "eligibility_policy": {
            "inclusion_only": True,
            "affects_investment_score": False,
            "provider_specific_universes": False,
        },
    }


class DcEtfUniverseTests(unittest.TestCase):
    def test_accepts_only_fully_audited_eligible_universe(self):
        self.assertEqual(
            validate_universe_payload(valid_payload()),
            [("123456", "테스트 ETF", "DC 공통 거래가능 ETF")],
        )

    def test_rejects_universe_that_uses_eligibility_as_a_score(self):
        payload = valid_payload()
        payload["eligibility_policy"]["affects_investment_score"] = True
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_provider_specific_universe(self):
        payload = valid_payload()
        payload["eligibility_policy"]["provider_specific_universes"] = True
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_unconfirmed_universe(self):
        payload = valid_payload()
        payload["status"] = "unconfirmed"
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_any_review_required_classification(self):
        payload = valid_payload()
        payload["audit"]["krx_master_count"] = 2
        payload["audit"]["classified_count"] = 2
        payload["audit"]["review_required_count"] = 1
        payload["classification_records"].append({
            "ticker": "654321", "eligibility_status": "review_required"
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
        payload["audit"]["krx_master_count"] = 2
        payload["audit"]["classified_count"] = 2
        self.assertEqual(validate_universe_payload(payload), [])


if __name__ == "__main__":
    unittest.main()
