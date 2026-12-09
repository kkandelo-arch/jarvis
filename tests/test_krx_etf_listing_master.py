import json
import tempfile
import unittest
from pathlib import Path

from build_krx_etf_listing_master import (
    KRX_BLD,
    KRX_DATA_URL,
    build_payload,
    fetch_krx_etf_basic_info,
    parse_krx_etf_basic_payload,
    write_payload,
)


class TestKrxEtfListingMaster(unittest.TestCase):
    def sample(self):
        return {
            "output": [{
                "ISU_CD": "KR7000000001",
                "ISU_SRT_CD": "000001",
                "ISU_NM": "테스트 ETF",
                "ISU_ABBRV": "테스트",
                "ISU_ENG_NM": "Test ETF",
                "LIST_DD": "2026/01/02",
                "ETF_OBJ_IDX_NM": "테스트지수",
                "ETF_REPLICA_METHD_TP_CD": "실물",
                "IDX_MKT_CLSS_NM": "국내",
                "IDX_ASST_CLSS_NM": "주식",
                "LIST_SHRS": "100,000",
                "COM_ABBRV": "테스트자산운용",
                "CU_QTY": "10,000",
                "ETF_TOT_FEE": "0.100",
                "TAX_TP_CD": "비과세",
            }]
        }

    def test_parses_official_basic_info_fields(self):
        rows = parse_krx_etf_basic_payload(self.sample())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ticker"], "000001")
        self.assertEqual(rows[0]["isin"], "KR7000000001")
        self.assertEqual(rows[0]["listing_date"], "2026/01/02")
        self.assertEqual(rows[0]["listing_status"], "listed")
        self.assertEqual(rows[0]["issuer"], "테스트자산운용")

    def test_rejects_empty_or_unexpected_response_without_creating_empty_master(self):
        with self.assertRaises(RuntimeError):
            parse_krx_etf_basic_payload({"output": []})
        with self.assertRaises(RuntimeError):
            parse_krx_etf_basic_payload({"output": [{"ISU_SRT_CD": "000001"}]})

    def test_rejects_duplicate_ticker_instead_of_silently_dropping_a_row(self):
        payload = self.sample()
        payload["output"].append(dict(payload["output"][0]))
        with self.assertRaisesRegex(RuntimeError, "duplicate ticker"):
            parse_krx_etf_basic_payload(payload)

    def test_rejects_invalid_ticker_isin_or_missing_listing_date(self):
        payload = self.sample()
        payload["output"][0]["ISU_SRT_CD"] = "123"
        with self.assertRaisesRegex(RuntimeError, "invalid 6-character ticker"):
            parse_krx_etf_basic_payload(payload)

        payload = self.sample()
        payload["output"][0]["ISU_CD"] = "NOT-ISIN"
        with self.assertRaisesRegex(RuntimeError, "invalid ISIN"):
            parse_krx_etf_basic_payload(payload)

        payload = self.sample()
        payload["output"][0]["LIST_DD"] = ""
        with self.assertRaisesRegex(RuntimeError, "missing name or listing date"):
            parse_krx_etf_basic_payload(payload)

    def test_rejects_incomplete_later_row_not_only_first_row(self):
        payload = self.sample()
        payload["output"].append({"ISU_CD": "KR7000000002", "ISU_SRT_CD": "000002"})
        with self.assertRaisesRegex(RuntimeError, "row 1 missing required fields"):
            parse_krx_etf_basic_payload(payload)


    def test_fetch_uses_supplied_authenticated_session(self):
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

        self_payload = self.sample()
        session = Session()
        rows = fetch_krx_etf_basic_info(session=session)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(session.calls[0][0], "POST")
        self.assertEqual(session.calls[0][1], KRX_DATA_URL)
        self.assertEqual(session.calls[0][2]["data"]["bld"], KRX_BLD)

    def test_fetch_reports_krx_logout_response_after_bootstrap(self):
        class Response:
            def __init__(self, status_code, text):
                self.status_code = status_code
                self.text = text

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise RuntimeError("HTTP error")

            def json(self):
                return {}

        class Session:
            def get(self, url, **kwargs):
                return Response(200, "OK")

            def post(self, url, **kwargs):
                return Response(400, "LOGOUT")

        with self.assertRaisesRegex(RuntimeError, "authenticated ETF basic-info request with LOGOUT"):
            fetch_krx_etf_basic_info(session=Session())

    def test_payload_does_not_claim_delisted_history_or_dc_eligibility(self):
        payload = build_payload(parse_krx_etf_basic_payload(self.sample()), "2026-12-02T00:00:00+00:00")
        self.assertEqual(payload["coverage_scope"], "current_krx_etf_basic_information")
        self.assertTrue(payload["listing_status_included"])
        self.assertFalse(payload["delisted_history_included"])
        self.assertNotIn("delisted_history_note", payload)
        self.assertEqual(payload["raw_row_count"], 1)
        self.assertTrue(payload["validation"]["all_rows_valid"])
        self.assertEqual(payload["validation"]["duplicate_rows_dropped"], 0)
        self.assertIn("not a DC-eligible count", payload["count_semantics"])

    def test_write_payload_creates_complete_atomic_json_snapshot(self):
        records = parse_krx_etf_basic_payload(self.sample())
        payload = build_payload(records, "2026-12-02T00:00:00+00:00")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "data" / "krx_etf_listing_master.json"
            write_payload(payload, target)
            saved = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(saved["count"], 1)
            self.assertEqual(saved["etfs"][0]["ticker"], "000001")
            self.assertFalse(target.with_suffix(".json.tmp").exists())


if __name__ == "__main__":
    unittest.main()
