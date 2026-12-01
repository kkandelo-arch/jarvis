import unittest

from probe_issuer_holdings import (
    assess_table_completeness,
    extract_as_of,
    extract_reported_row_counts,
)


class IssuerHoldingsEvidenceTests(unittest.TestCase):
    def test_extracts_date_before_basis_label(self):
        self.assertEqual(extract_as_of("<div>2026.09.11 기준</div>"), "2026-09-11")

    def test_extracts_explicit_basis_date(self):
        self.assertEqual(extract_as_of("<span>기준일: 2026-11-30</span>"), "2026-11-30")

    def test_detects_partial_ten_of_sixteen_display(self):
        self.assertEqual(
            extract_reported_row_counts("<div>구성종목 10/16</div>"),
            (10, 16),
        )

    def test_partial_table_never_passes_full_list_candidate(self):
        result = assess_table_completeness(
            row_count=10,
            weight_coverage_pct=100,
            weight_sum_pct=100.0,
            reported_visible_count=10,
            reported_total_count=16,
        )
        self.assertFalse(result["full_list_candidate"])
        self.assertFalse(result["full_list"])
        self.assertFalse(result["is_actual_fund_holdings_verified"])

    def test_complete_count_and_weights_only_become_candidate_not_verified(self):
        result = assess_table_completeness(
            row_count=16,
            weight_coverage_pct=100,
            weight_sum_pct=100.0,
            reported_visible_count=16,
            reported_total_count=16,
        )
        self.assertTrue(result["full_list_candidate"])
        self.assertFalse(result["full_list"])
        self.assertFalse(result["is_actual_fund_holdings_verified"])

    def test_missing_total_count_does_not_prove_full_list(self):
        result = assess_table_completeness(
            row_count=10,
            weight_coverage_pct=100,
            weight_sum_pct=100.0,
        )
        self.assertFalse(result["full_list_candidate"])


if __name__ == "__main__":
    unittest.main()
