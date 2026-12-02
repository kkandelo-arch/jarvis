import unittest

from build_krx_etf_finder import (
    KRX_FINDER_BLD,
    KRX_FINDER_PAGE,
    KRX_FINDER_URL,
    build_payload,
    fetch_krx_etf_finder,
    parse_krx_etf_finder_payload,
)


class TestKrxEtfFinder(unittest.TestCase):
    def sample(self):
        return {
            "block1": [
                {"full_code": "KR7069500007", "short_code": "069500", "codeName": "KODEX 200", "dellistDd": ""},
                {"full_code": "KR70182R0003", "short_code": "0182R0", "codeName": "1Q K반도체TOP2+", "dellistDd": ""},
                {"full_code": "KR7000000000", "short_code": "000000", "codeName": "상장폐지 ETF", "dellistDd": "2026/01/01"},
            ]
        }

    def test_parses_current_etfs_and_preserves_alphanumeric_tickers(self):
        rows = parse_krx_etf_finder_payload(self.sample())
        self.assertEqual([row["ticker"] for row in rows], ["0182R0", "069500"])
        self.assertEqual(rows[0]["isin"], "KR70182R0003")
        self.assertEqual(rows[1]["listing_status"], "listed")

    def test_rejects_empty_or_unexpected_finder_payload(self):
        with self.assertRaises(RuntimeError):
            parse_krx_etf_finder_payload({"block1": []})
        with self.assertRaises(RuntimeError):
            parse_krx_etf_finder_payload({"output": []})

    def test_rejects_conflicting_isin_for_same_ticker(self):
        payload = self.sample()
        payload["block1"].append({
            "full_code": "KR7999990000", "short_code": "069500",
            "codeName": "다른 ETF", "dellistDd": "",
        })
        with self.assertRaisesRegex(RuntimeError, "conflicting ISINs"):
            parse_krx_etf_finder_payload(payload)

    def test_fetch_bootstraps_finder_page_before_post(self):
        self_payload = self.sample()

        class Response:
            status_code = 200
            text = "{}"

            def raise_for_status(self):
                return None

            def json(self):
                return self_payload

        class Session:
            def __init__(self):
                self.calls = []

            def get(self, url, **kwargs):
                self.calls.append(("GET", url, kwargs))
                return Response()

            def post(self, url, **kwargs):
                self.calls.append(("POST", url, kwargs))
                return Response()

        session = Session()
        rows = fetch_krx_etf_finder(session=session)
        self.assertEqual(len(rows), 2)
        self.assertEqual(session.calls[0][0], "GET")
        self.assertEqual(session.calls[0][1], KRX_FINDER_PAGE)
        self.assertEqual(session.calls[1][0], "POST")
        self.assertEqual(session.calls[1][1], KRX_FINDER_URL)
        self.assertEqual(session.calls[1][2]["data"]["bld"], KRX_FINDER_BLD)
        self.assertEqual(session.calls[1][2]["data"]["delListIn"], "")

    def test_payload_does_not_claim_delisted_history_or_dc_eligibility(self):
        payload = build_payload(parse_krx_etf_finder_payload(self.sample()), "2026-12-02T00:00:00+00:00")
        self.assertEqual(payload["coverage_scope"], "current_krx_etf_finder_listed_only")
        self.assertFalse(payload["delisted_history_included"])
        self.assertIn("not the legal DC-eligible count", payload["count_semantics"])


if __name__ == "__main__":
    unittest.main()
