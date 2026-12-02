import json
import unittest
from pathlib import Path

from etf_discovery import validate_universe_payload


class TestDCEtfUniversePolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = json.loads(Path('data/dc_etf_universe.json').read_text(encoding='utf-8'))
        cls.prescreen = json.loads(Path('data/dc_etf_pre_screen.json').read_text(encoding='utf-8'))
        cls.master = json.loads(Path('data/krx_etf_listing_master.json').read_text(encoding='utf-8'))

    def test_simplified_universe_covers_verified_current_population(self):
        self.assertEqual(self.policy['status'], 'simplified_screen_ready')
        self.assertEqual(self.policy['audit']['krx_master_count'], 1194)
        self.assertEqual(self.policy['audit']['classified_count'], 1194)
        self.assertEqual(len(self.policy['classification_records']), 1194)
        self.assertEqual(self.policy['audit']['included_count'], len(self.policy['etfs']))

    def test_excluded_categories_and_synthetic_default_inclusion(self):
        categories = {x['ticker']: x['analysis_universe_status'] for x in self.policy['classification_records']}
        self.assertEqual(categories['114800'], 'excluded_inverse')
        self.assertEqual(categories['130680'], 'excluded_futures')
        self.assertEqual(categories['329200'], 'excluded_reit')
        self.assertEqual(categories['0000D0'], 'included')

    def test_legal_and_broker_validation_are_not_claimed(self):
        rules = self.policy['eligibility_policy']
        self.assertFalse(rules['legal_eligibility_certification'])
        self.assertFalse(rules['broker_execution_validation'])
        self.assertFalse(rules['provider_specific_universes'])
        self.assertFalse(rules['account_level_limits_in_scope'])

    def test_pre_screen_counts_all_classified_records(self):
        self.assertEqual(self.prescreen['status'], 'simplified_screen_ready')
        self.assertEqual(self.prescreen['master_count'], 1194)
        self.assertEqual(self.prescreen['classified_count'], 1194)
        self.assertEqual(self.prescreen['included_count'] + self.prescreen['excluded_count'] + self.prescreen['needs_review_count'], 1194)

    def test_current_etf_master_is_full_listing_snapshot(self):
        self.assertEqual(self.master['coverage_scope'], 'current_krx_etf_basic_information')
        self.assertEqual(self.master['count'], 1194)
        self.assertFalse(self.master['delisted_history_included'])


    def test_discovery_accepts_the_current_simplified_universe(self):
        master_as_of = self.master["collected_at"][:10]
        result = validate_universe_payload(self.policy, expected_master_as_of=master_as_of)
        self.assertEqual(len(result), 1045)
        self.assertEqual(result[0][2], "Jarvis ETF 분석 유니버스")


if __name__ == '__main__':
    unittest.main()
