import unittest
from unittest.mock import patch

import krx_etf_holdings as k


def fake_records(listing=(), daily=()):
    def load(path):
        if path == k.LISTING_MASTER_PATH:
            return [dict(x) for x in listing]
        if path == k.DAILY_MASTER_PATH:
            return [dict(x) for x in daily]
        return []
    return load


class ResolveEtfIsinTest(unittest.TestCase):
    def test_check_digit_matches_saved_isins(self):
        self.assertEqual(k._isin_check_digit("KR706950000"), "7")
        self.assertEqual(k._isin_check_digit("KR713369000"), "8")

    def test_listing_master_first(self):
        with patch("krx_etf_holdings._load_ticker_records", side_effect=fake_records(listing=[{"ticker": "069500", "isin": "KR7069500007"}])):
            with patch("krx_etf_holdings.get_etx_isin") as lookup:
                self.assertEqual(k._resolve_etf_isin("069500"), ("KR7069500007", "listing_master"))
        lookup.assert_not_called()

    def test_pykrx_when_listing_missing(self):
        with patch("krx_etf_holdings._load_ticker_records", side_effect=fake_records()):
            with patch("krx_etf_holdings.get_etx_isin", return_value="KR7069500007"):
                self.assertEqual(k._resolve_etf_isin("069500"), ("KR7069500007", "pykrx"))

    def test_computed_only_when_in_daily_list(self):
        with patch("krx_etf_holdings._load_ticker_records", side_effect=fake_records(daily=[{"ticker": "069500"}])):
            with patch("krx_etf_holdings.get_etx_isin", side_effect=KeyError("069500")):
                self.assertEqual(k._resolve_etf_isin("069500"), ("KR7069500007", "computed"))

    def test_unknown_ticker_keeps_original_error(self):
        with patch("krx_etf_holdings._load_ticker_records", side_effect=fake_records()):
            with patch("krx_etf_holdings.get_etx_isin", side_effect=KeyError("0183J0")):
                with self.assertRaises(KeyError):
                    k._resolve_etf_isin("0183J0")

    def test_fetch_keeps_mapping_failure_message(self):
        with patch("krx_etf_holdings._ensure_krx_login", return_value=None):
            with patch("krx_etf_holdings._load_ticker_records", side_effect=fake_records()):
                with patch("krx_etf_holdings.get_etx_isin", side_effect=KeyError("0183J0")):
                    with self.assertRaisesRegex(RuntimeError, "종목코드 매핑 실패"):
                        k.fetch_krx_etf_holdings("0183J0", trade_date="20261130")


if __name__ == "__main__":
    unittest.main()
