import unittest
from datetime import datetime

import pandas as pd
import requests

from build_etf_master_list import build_etf_master_payload, find_recent_trading_date


class TestRecentKrxEtfTradingDate(unittest.TestCase):
    def test_two_consecutive_timeouts_trip_circuit_breaker(self):
        calls = []

        def fetcher(date, session=None, timeout=None):
            calls.append((date, session, timeout))
            raise requests.exceptions.ReadTimeout("read timed out")

        date_used, frame = find_recent_trading_date(
            api_fetcher=fetcher,
            now=datetime(2026, 12, 3),
        )

        self.assertIsNone(date_used)
        self.assertIsNone(frame)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], "20261203")
        self.assertEqual(calls[1][0], "20261202")
        self.assertEqual(calls[0][1], calls[1][1])
        self.assertEqual(calls[0][2], (10, 45))

    def test_single_timeout_then_valid_market_response_recovers(self):
        calls = []

        def fetcher(date, session=None, timeout=None):
            calls.append((date, session, timeout))
            if len(calls) == 1:
                raise requests.exceptions.ReadTimeout("temporary read timeout")
            return pd.DataFrame([{"name": "KODEX 200", "기준일": date}], index=["069500"])

        date_used, frame = find_recent_trading_date(
            api_fetcher=fetcher,
            now=datetime(2026, 12, 3),
        )

        self.assertEqual(date_used, "20261202")
        self.assertEqual(len(frame), 1)
        self.assertEqual(len(calls), 2)
        self.assertIs(calls[0][1], calls[1][1])
        self.assertEqual(calls[1][2], (10, 45))

    def test_matching_response_date_is_used_and_marked_verified(self):
        frame = pd.DataFrame([{"name": "KODEX 200", "기준일": "20261202"}], index=["069500"])
        date_used, result = find_recent_trading_date(
            api_fetcher=lambda date, **kwargs: frame,
            now=datetime(2026, 12, 2),
        )
        payload = build_etf_master_payload(date_used, [{"ticker": "069500", "name": "KODEX 200"}], date_used)
        self.assertEqual(date_used, "20261202")
        self.assertIs(result, frame)
        self.assertEqual(payload["response_source_date"], "20261202")
        self.assertEqual(payload["date_verification_status"], "verified")

    def test_previous_day_response_is_a_mismatch_not_a_holiday(self):
        calls = []

        def fetcher(date, **kwargs):
            calls.append(date)
            return pd.DataFrame([{"기준일": "20261201"}], index=["069500"])

        with self.assertRaisesRegex(ValueError, "requested 20261202, received 20261201"):
            find_recent_trading_date(api_fetcher=fetcher, now=datetime(2026, 12, 2))
        self.assertEqual(calls, ["20261202"])

    def test_nonempty_response_with_missing_unreadable_or_mixed_dates_fails_closed(self):
        invalid_frames = [
            pd.DataFrame([{"name": "KODEX 200"}], index=["069500"]),
            pd.DataFrame([{"기준일": "not-a-date"}], index=["069500"]),
            pd.DataFrame([{"기준일": "20261202"}, {"기준일": "20261201"}], index=["069500", "102110"]),
        ]
        for frame in invalid_frames:
            with self.subTest(frame=frame):
                with self.assertRaises(ValueError):
                    find_recent_trading_date(
                        api_fetcher=lambda date, **kwargs: frame,
                        now=datetime(2026, 12, 2),
                    )

    def test_empty_holiday_candidate_can_fall_back_to_verified_prior_trading_day(self):
        calls = []
        prior = pd.DataFrame([{"기준일": "20261204"}], index=["069500"])

        def fetcher(date, **kwargs):
            calls.append(date)
            return pd.DataFrame() if date == "20261205" else prior

        date_used, frame = find_recent_trading_date(
            api_fetcher=fetcher,
            now=datetime(2026, 12, 5),
        )
        self.assertEqual(date_used, "20261204")
        self.assertIs(frame, prior)
        self.assertEqual(calls, ["20261205", "20261204"])

    def test_payload_cannot_mark_a_different_response_date_as_verified(self):
        with self.assertRaisesRegex(ValueError, "matching verified response date"):
            build_etf_master_payload("20261202", [], response_source_date="20261201")



    def test_unfinalized_zero_aum_day_is_skipped_for_verified_prior_day(self):
        import pandas as pd
        from datetime import datetime
        from build_etf_master_list import find_recent_trading_date

        unfinalized = pd.DataFrame(
            [{"기준일": "20261230", "종목명": "TEST A", "NAV": 10000.0, "순자산총액": 0}],
            index=["0000A0"],
        )
        finalized = pd.DataFrame(
            [{"기준일": "20261229", "종목명": "TEST A", "NAV": 10000.0, "순자산총액": 50000000000}],
            index=["0000A0"],
        )
        calls = []

        def fake_fetcher(candidate, session=None, timeout=None):
            calls.append(candidate)
            if candidate == "20261231":
                return pd.DataFrame()
            if candidate == "20261230":
                return unfinalized
            if candidate == "20261229":
                return finalized
            return pd.DataFrame()

        date_used, frame = find_recent_trading_date(
            api_fetcher=fake_fetcher,
            now=datetime(2026, 12, 31, 11, 0, 0),
        )
        self.assertEqual(date_used, "20261229")
        self.assertEqual(len(frame), 1)
        self.assertEqual(calls[:3], ["20261231", "20261230", "20261229"])


if __name__ == "__main__":
    unittest.main()


def test_find_recent_trading_date_skips_unfinalized_zero_aum():
    """KRX가 순자산총액 0인 미확정 일별 응답을 주면 건너뛰고 직전 확정 거래일을 선택한다."""
    import pandas as pd
    from datetime import datetime
    from build_etf_master_list import find_recent_trading_date

    def fake_fetcher(candidate, session=None, timeout=None):
        if candidate == "20261231":
            return pd.DataFrame()
        if candidate == "20261230":
            return pd.DataFrame(
                [
                    {"기준일": "20261230", "종목명": "KODEX 200", "NAV": 40000.0, "순자산총액": 0.0},
                    {"기준일": "20261230", "종목명": "TIGER 200", "NAV": 39000.0, "순자산총액": 0.0},
                ],
                index=["069500", "102110"],
            )
        if candidate == "20261229":
            return pd.DataFrame(
                [
                    {"기준일": "20261229", "종목명": "KODEX 200", "NAV": 39800.0, "순자산총액": 5_000_000_000_000.0},
                    {"기준일": "20261229", "종목명": "TIGER 200", "NAV": 38800.0, "순자산총액": 2_000_000_000_000.0},
                ],
                index=["069500", "102110"],
            )
        return pd.DataFrame()

    date_used, frame = find_recent_trading_date(
        api_fetcher=fake_fetcher,
        now=datetime(2026, 12, 31, 11, 0),
    )
    assert date_used == "20261229"
    assert len(frame) == 2
