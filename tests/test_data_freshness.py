import unittest
from datetime import datetime, timezone

from data_freshness import build_freshness_metadata


class DataFreshnessMetadataTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)

    def test_separates_source_date_from_fetch_time(self):
        result = build_freshness_metadata({
            "market_data_as_of": "2026-12-02",
            "fetched_at": "2026-12-03T00:00:00Z",
        }, now=self.now, max_age_hours=24)
        self.assertEqual(result["source_as_of"], "2026-12-02")
        self.assertEqual(result["fetched_at"], "2026-12-03T00:00:00+00:00")
        self.assertEqual(result["freshness_status"], "정상")

    def test_old_fetch_time_is_stale_even_when_file_is_recently_written(self):
        result = build_freshness_metadata({
            "source_as_of": "2026-12-02",
            "fetched_at": "2026-12-01T00:00:00Z",
            "updated_at": "2026-12-03T00:00:00Z",
        }, now=self.now, max_age_hours=24)
        self.assertEqual(result["fetched_at"], "2026-12-01T00:00:00+00:00")
        self.assertEqual(result["freshness_status"], "오래됨")

    def test_missing_fetch_timestamp_is_unknown_not_fresh(self):
        result = build_freshness_metadata({"market_data_as_of": "2026-12-02", "timestamp": "2026-12-03T00:00:00Z", "updated_at": "2026-12-03T00:00:00Z"}, now=self.now)
        self.assertEqual(result["freshness_status"], "확인불가(수집시각 없음)")
        self.assertIsNone(result["data_age_hours"])

    def test_naive_timestamp_is_not_assumed_to_be_utc(self):
        result = build_freshness_metadata({"timestamp": "2026-12-03T00:00:00"}, now=self.now)
        self.assertEqual(result["freshness_status"], "확인불가(수집시각 없음)")

    def test_future_fetch_timestamp_is_unknown(self):
        result = build_freshness_metadata({
            "fetched_at": "2026-12-04T00:00:00Z",
        }, now=self.now)
        self.assertEqual(result["freshness_status"], "확인불가(미래 수집시각)")


if __name__ == "__main__":
    unittest.main()
