import json
import os
import tempfile
import unittest

from etf_discovery import load_universe, validate_universe_payload


def evidence():
    return {
        "legal_source_url": "https://law.go.kr/example",
        "product_structure_source_url": "https://issuer.example/fund",
        "checked_at": "2026-12-02T00:00:00Z",
    }


def record(ticker, *, is_reit=False, fund_type="securities", status="eligible",
           inclusion=None, ratio=10, threshold=40, multiplier=1,
           is_inverse=False, otc=False, derivative_type="none",
           derivative_underlying="none", real_estate=False,
           real_estate_method=None, real_estate_conflict=False, real_estate_provider_context=False):
    if real_estate:
        conflict_checks = {
            "issued_by_pension_provider_user_or_affiliated_group": None if real_estate_provider_context else bool(real_estate_conflict),
            "invested_by_pension_provider_user_or_affiliated_group": False,
            "invests_in_real_estate_invested_by_pension_provider_user_or_affiliated_group": False,
            "other_supervisory_conflict_of_interest": False,
        }
        conflict_status = "provider_context_required" if real_estate_provider_context else "conflict_found" if real_estate_conflict else "clear"
    else:
        conflict_checks = {
            "issued_by_pension_provider_user_or_affiliated_group": None,
            "invested_by_pension_provider_user_or_affiliated_group": None,
            "invests_in_real_estate_invested_by_pension_provider_user_or_affiliated_group": None,
            "other_supervisory_conflict_of_interest": None,
        }
        conflict_status = "not_applicable"
    if inclusion is None:
        inclusion = (
            "review_required" if status == "review_required"
            else "excluded_legal" if status == "ineligible"
            else "excluded_reit_policy" if is_reit
            else "included"
        )
    return {
        "ticker": ticker,
        "name": f"ETF {ticker}",
        "eligibility_status": status,
        "eligibility_reason": "공식 자료 및 법령 요건 확인",
        "universe_inclusion_status": inclusion,
        "product_fund_type": fund_type,
        "legal_security_type": "beneficiary_certificate",
        "is_reit_etf": is_reit,
        "listing_status": "listed",
        "listing_date": "2020-01-02",
        "legal_sources": ["https://law.go.kr/example"],
        "issuer_documents": ["https://issuer.example/prospectus.pdf"],
        "as_of": "2026-12-02",
        "checked_at": "2026-12-02T00:00:00Z",
        "risk_assessment_ratio": ratio,
        "risk_assessment_threshold": threshold,
        "index_leverage_multiple": multiplier,
        "is_inverse": is_inverse,
        "otc_derivative_important": otc,
        "derivative_exposure_type": derivative_type,
        "derivative_underlying_type": derivative_underlying,
        "real_estate_fund_status": real_estate,
        "real_estate_investment_method": real_estate_method,
        "real_estate_conflict_checks": conflict_checks,
        "real_estate_conflict_status": conflict_status,
        "eligibility_evidence": evidence(),
    }


def valid_payload():
    ordinary = record("069500")
    reit = record("0182R0", is_reit=True)
    return {
        "scope": "market_wide_dc_eligible",
        "account_type": "DC",
        "status": "confirmed",
        "as_of": "2026-12-02",
        "source": "verified KRX current ETF master",
        "audit": {
            "krx_master_as_of": "2026-12-02",
            "krx_master_count": 2,
            "classified_count": 2,
            "eligible_count": 2,
            "ineligible_count": 0,
            "review_required_count": 0,
            "excluded_reit_etf_count": 1,
            "included_count": 1,
        },
        "classification_records": [ordinary, reit],
        "etfs": [{
            "ticker": "069500",
            "name": "일반 ETF",
            "tradable": True,
            "eligibility_status": "eligible",
            "universe_inclusion_status": "included",
            "is_reit_etf": False,
            "eligibility_evidence": evidence(),
        }],
        "eligibility_policy": {
            "inclusion_only": True,
            "affects_investment_score": False,
            "provider_specific_universes": False,
            "exclude_reit_etfs": True,
            "required_classification_fields": [
                "ticker", "eligibility_status", "universe_inclusion_status",
                "product_fund_type", "legal_security_type", "is_reit_etf",
                "listing_status", "listing_date", "legal_sources", "issuer_documents",
                "as_of", "checked_at", "risk_assessment_ratio",
                "risk_assessment_threshold", "index_leverage_multiple", "is_inverse",
                "otc_derivative_important", "derivative_exposure_type",
                "derivative_underlying_type", "real_estate_fund_status",
                "real_estate_investment_method", "real_estate_conflict_checks", "real_estate_conflict_status",
                "eligibility_reason", "eligibility_evidence",
            ],
        },
    }


class DcEtfUniverseTests(unittest.TestCase):
    def test_accepts_fully_audited_universe_and_separates_reit_policy(self):
        self.assertEqual(
            validate_universe_payload(valid_payload()),
            [("069500", "일반 ETF", "DC 공통 거래가능 ETF")],
        )

    def test_legal_eligibility_of_reit_etf_is_not_forced_to_ineligible(self):
        payload = valid_payload()
        reit = payload["classification_records"][1]
        self.assertEqual(reit["eligibility_status"], "eligible")
        self.assertEqual(reit["universe_inclusion_status"], "excluded_reit_policy")
        self.assertEqual(validate_universe_payload(payload), [("069500", "일반 ETF", "DC 공통 거래가능 ETF")])

    def test_accepts_alphanumeric_krx_ticker(self):
        payload = valid_payload()
        payload["classification_records"][0]["ticker"] = "18A2R0"
        payload["etfs"][0]["ticker"] = "18A2R0"
        self.assertEqual(validate_universe_payload(payload)[0][0], "18A2R0")

    def test_rejects_reit_etf_in_analysis_list(self):
        payload = valid_payload()
        reit = payload["classification_records"][1]
        reit["universe_inclusion_status"] = "included"
        payload["audit"]["included_count"] = 2
        payload["etfs"].append({
            "ticker": "0182R0", "name": "리츠 ETF", "tradable": True,
            "eligibility_status": "eligible", "universe_inclusion_status": "included",
            "is_reit_etf": True, "eligibility_evidence": evidence(),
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

    def test_accepts_synthetic_one_x_securities_index_at_100_percent_threshold(self):
        payload = valid_payload()
        synthetic = record(
            "18A2R0", ratio=85, threshold=100, otc=True,
            derivative_type="otc", derivative_underlying="securities",
        )
        payload["classification_records"][0] = synthetic
        payload["etfs"][0]["ticker"] = "18A2R0"
        payload["audit"]["excluded_reit_etf_count"] = 1
        self.assertEqual(validate_universe_payload(payload)[0][0], "18A2R0")

    def test_rejects_synthetic_exception_with_wrong_threshold_or_underlying(self):
        payload = valid_payload()
        payload["classification_records"][0] = record(
            "069500", ratio=85, threshold=40, otc=True,
            derivative_type="otc", derivative_underlying="securities",
        )
        self.assertEqual(validate_universe_payload(payload), [])

        payload = valid_payload()
        payload["classification_records"][0] = record(
            "069500", ratio=85, threshold=100, otc=True,
            derivative_type="otc", derivative_underlying="non_securities",
        )
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_leverage_and_inverse_even_if_risk_ratio_is_low(self):
        payload = valid_payload()
        payload["classification_records"][0] = record("069500", multiplier=2)
        self.assertEqual(validate_universe_payload(payload), [])

        payload = valid_payload()
        payload["classification_records"][0] = record("069500", multiplier=-1, is_inverse=True)
        self.assertEqual(validate_universe_payload(payload), [])

    def test_accepts_legal_real_estate_fund_only_under_allowed_method_without_conflict(self):
        payload = valid_payload()
        payload["classification_records"][0] = record(
            "069500", fund_type="real_estate", real_estate=True,
            real_estate_method="leasing_and_operation", real_estate_conflict=False,
        )
        self.assertEqual(validate_universe_payload(payload)[0][0], "069500")

    def test_rejects_real_estate_fund_with_conflict_or_non_exception_method(self):
        payload = valid_payload()
        payload["classification_records"][0] = record(
            "069500", fund_type="real_estate", real_estate=True,
            real_estate_method="leasing_and_operation", real_estate_conflict=True,
        )
        self.assertEqual(validate_universe_payload(payload), [])

        payload = valid_payload()
        payload["classification_records"][0] = record(
            "069500", fund_type="real_estate", real_estate=True,
            real_estate_method="development", real_estate_conflict=False,
        )
        self.assertEqual(validate_universe_payload(payload), [])

    def test_real_estate_exception_requires_provider_context_to_clear_all_four_conflicts(self):
        payload = valid_payload()
        payload["classification_records"][0] = record(
            "069500", fund_type="real_estate", real_estate=True,
            real_estate_method="leasing_and_operation", real_estate_provider_context=True,
            status="review_required", inclusion="review_required",
        )
        payload["audit"]["review_required_count"] = 1
        payload["audit"]["eligible_count"] = 1
        payload["audit"]["ineligible_count"] = 0
        payload["status"] = "unconfirmed"
        self.assertEqual(validate_universe_payload(payload), [])

    def test_broad_real_estate_and_infrastructure_securities_fund_is_not_auto_excluded(self):
        payload = valid_payload()
        payload["classification_records"][0]["name"] = "글로벌 부동산·인프라 ETF"
        payload["etfs"][0]["name"] = "글로벌 부동산·인프라 ETF"
        self.assertEqual(validate_universe_payload(payload)[0][0], "069500")

    def test_special_asset_fund_is_not_blanket_excluded_by_real_estate_rule(self):
        payload = valid_payload()
        payload["classification_records"][0] = record("069500", fund_type="special_asset")
        self.assertEqual(validate_universe_payload(payload)[0][0], "069500")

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
        payload["audit"]["review_required_count"] = 1
        payload["classification_records"].append(record("111111", status="review_required"))
        self.assertEqual(validate_universe_payload(payload), [])

    def test_rejects_mismatched_audit_counts(self):
        payload = valid_payload()
        payload["audit"]["eligible_count"] = 1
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

    def test_loader_returns_only_included_eligible_etfs(self):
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
        self.assertEqual([row[0] for row in loaded], ["069500"])


if __name__ == "__main__":
    unittest.main()
