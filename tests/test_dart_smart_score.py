import os
import unittest
from unittest.mock import patch
import pandas as pd

os.environ.setdefault("DART_API_KEY", "test")
from dart_smart_score import find_account, score_company, get_top_holdings, select_fundamental_candidates, load_universe, discover_latest_filing, preload_bulk_company_quality, get_company_quality


class DartUniverseSelectionTests(unittest.TestCase):
    def test_selects_all_buy_candidates_and_only_high_score_watchlist(self):
        discovery = {"all_results": [
            {"ticker": "100001", "name": "Buy A", "decision": "매수후보", "adjusted_score": 52},
            {"ticker": "100002", "name": "Watch A", "decision": "관심종목", "adjusted_score": 60},
            {"ticker": "100003", "name": "Watch B", "decision": "관심종목", "adjusted_score": 59},
            {"ticker": "100004", "name": "Wait", "decision": "관망", "adjusted_score": 80},
        ]}
        self.assertEqual(
            [x["ticker"] for x in select_fundamental_candidates(discovery)],
            ["100001", "100002"],
        )

    def test_load_universe_merges_top30_candidates_and_holdings_without_duplicates(self):
        import json
        import os
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            payloads = {
                "etf_top30.json": {"top30": [{"ticker": "100001", "name": "Top"}]},
                "holdings.json": [{"ticker": "200001", "name": "Held"}],
                "etf_discovery.json": {"all_results": [
                    {"ticker": "100001", "name": "Duplicate", "decision": "매수후보"},
                    {"ticker": "300001", "name": "Candidate", "decision": "매수후보"},
                ]},
            }
            for filename, payload in payloads.items():
                (root / "data" / filename).write_text(json.dumps(payload), encoding="utf-8")
            old = os.getcwd()
            try:
                os.chdir(root)
                self.assertEqual(load_universe(), [
                    ("100001", "Top"), ("200001", "Held"), ("300001", "Candidate")
                ])
            finally:
                os.chdir(old)

class DartAccountExtractionTests(unittest.TestCase):
    def test_all_constituents_are_returned_with_original_full_portfolio_weights(self):
        frame = pd.DataFrame(
            {"금액": [400, 250, 150, 100, 50, 25, 15, 10]},
            index=["000001", "000002", "000003", "000004", "000005", "000006", "000007", "000008"],
        )
        frame.attrs.update({"composition_type": "FUND_HOLDINGS", "source": "운용사 공식 보유내역", "source_type": "ISSUER_OFFICIAL"})
        with patch("dart_smart_score.find_holdings_date", return_value=frame):
            holdings = get_top_holdings("123456")
        self.assertEqual(len(holdings), 8)
        self.assertAlmostEqual(sum(weight for _, weight in holdings), 1.0, places=6)
        self.assertEqual(holdings[0][0], "000001")
        self.assertAlmostEqual(holdings[0][1], 0.4, places=6)
        self.assertAlmostEqual(holdings[-1][1], 0.01, places=6)

    def test_krx_cu_basket_is_not_used_as_actual_fund_holdings(self):
        import dart_smart_score as engine
        frame = pd.DataFrame(
            {"정규화비중": [0.4, 0.3], "금액": [None, None], "구성종목명": ["A", "B"]},
            index=["000001", "000002"],
        )
        frame.attrs.update({
            "source": "KRX PDF", "source_type": "KRX_PDF",
            "composition_type": "CU_BASKET", "weight_source": "COMPST_RTO",
            "weight_sum": 0.7, "weight_coverage_pct": 70.0,
            "as_of": "2026-11-30", "full_list": True, "row_count": 2,
        })
        old_cache, old_names, old_meta = engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META
        try:
            engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META = {}, {}, {}
            with patch("dart_smart_score.find_holdings_date", return_value=frame):
                holdings = get_top_holdings("654321")
            self.assertEqual(holdings, [])
            self.assertFalse(engine.ETF_HOLDINGS_META["654321"]["analysis_eligible"])
            self.assertTrue(engine.ETF_HOLDINGS_META["654321"]["issuer_supplement_required"])
            self.assertEqual(engine.ETF_HOLDINGS_META["654321"]["composition_type"], "CU_BASKET")
        finally:
            engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META = old_cache, old_names, old_meta

    def test_cached_krx_cu_basket_is_not_used_for_fundamental_weights(self):
        import dart_smart_score as engine
        old_cache, old_names, old_meta = engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META
        try:
            engine.ETF_HOLDINGS_CACHE = {"654322": {
                "items": [["000001", 1.0]], "names": {"000001": "A"},
                "composition_type": "CU_BASKET", "source_type": "KRX_PDF",
                "as_of": "2026-12-01", "full_list": True, "weight_coverage_pct": 100,
            }}
            engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META = {}, {}
            self.assertEqual(get_top_holdings("654322"), [])
            self.assertFalse(engine.ETF_HOLDINGS_META["654322"]["analysis_eligible"])
        finally:
            engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META = old_cache, old_names, old_meta

    def test_q3_uses_ytd_values_not_single_quarter_values(self):
        rows = [
            {"account_nm":"매출액","account_id":"ifrs-full_Revenue","thstrm_amount":"300","thstrm_add_amount":"900","frmtrm_amount":"250","frmtrm_add_amount":"750","ord":"1"},
            {"account_nm":"영업이익","account_id":"ifrs-full_ProfitLossFromOperatingActivities","thstrm_amount":"30","thstrm_add_amount":"120","frmtrm_amount":"25","frmtrm_add_amount":"90","ord":"2"},
        ]
        _, current, prior = find_account(rows, ["매출액"], "11014")
        self.assertEqual(current, 900)
        self.assertEqual(prior, 750)

    def test_q3_does_not_fallback_to_quarter_amount_when_ytd_missing(self):
        rows = [{"account_nm":"매출액","thstrm_amount":"300","frmtrm_amount":"250"}]
        self.assertEqual(find_account(rows, ["매출액"], "11014"), (None, None, None))

    def test_exact_account_match_avoids_substring_false_positive(self):
        rows = [
            {"account_nm":"영업이익(손실) 외 기타수익","thstrm_amount":"999"},
            {"account_nm":"영업이익","thstrm_amount":"100","frmtrm_amount":"80"},
        ]
        _, current, prior = find_account(rows, ["영업이익"], "11011")
        self.assertEqual((current, prior), (100, 80))

    def test_balance_sheet_uses_point_in_time_amounts(self):
        rows = [{"account_nm":"자산총계","thstrm_amount":"1000","thstrm_add_amount":"9000","frmtrm_amount":"800"}]
        _, current, prior = find_account(rows, ["자산총계"], "11014", balance=True)
        self.assertEqual((current, prior), (1000, 800))

    def test_invalid_debt_ratio_blocks_financial_score(self):
        rows = [
            {"account_nm":"매출액","thstrm_add_amount":"1000","frmtrm_add_amount":"900"},
            {"account_nm":"영업이익","thstrm_add_amount":"200","frmtrm_add_amount":"150"},
            {"account_nm":"당기순이익","thstrm_add_amount":"150","frmtrm_add_amount":"100"},
            {"account_nm":"자산총계","thstrm_amount":"10000","frmtrm_amount":"9000"},
            {"account_nm":"부채총계","thstrm_amount":"9000","frmtrm_amount":"8000"},
            {"account_nm":"자본총계","thstrm_amount":"1","frmtrm_amount":"1000"},
            {"account_nm":"유동자산","thstrm_amount":"5000","frmtrm_amount":"4000"},
            {"account_nm":"유동부채","thstrm_amount":"2000","frmtrm_amount":"1800"},
        ]
        result = score_company(rows, "00000000", 2026, "11014", "3분기 누적", "CFS", "20261115")
        self.assertIsNone(result["financial_quality_score"])
        self.assertIn("debt_ratio_out_of_range", result["data_quality_flags"])

    def test_implausible_margin_blocks_financial_score(self):
        rows = [
            {"account_nm":"매출액","thstrm_add_amount":"100","frmtrm_add_amount":"90"},
            {"account_nm":"영업이익","thstrm_add_amount":"2605","frmtrm_add_amount":"100"},
            {"account_nm":"당기순이익","thstrm_add_amount":"20","frmtrm_add_amount":"10"},
            {"account_nm":"영업활동현금흐름","thstrm_add_amount":"20","frmtrm_add_amount":"10"},
            {"account_nm":"자산총계","thstrm_amount":"1000","frmtrm_amount":"900"},
            {"account_nm":"부채총계","thstrm_amount":"300","frmtrm_amount":"300"},
            {"account_nm":"자본총계","thstrm_amount":"700","frmtrm_amount":"600"},
            {"account_nm":"유동자산","thstrm_amount":"500","frmtrm_amount":"400"},
            {"account_nm":"유동부채","thstrm_amount":"200","frmtrm_amount":"200"},
        ]
        result = score_company(rows, "00000000", 2026, "11014", "3분기 누적", "CFS", "20261115")
        self.assertIsNone(result["financial_quality_score"])
        self.assertIn("operating_margin_out_of_range", result["data_quality_flags"])


class DartLatestFilingTests(unittest.TestCase):
    def test_selects_latest_accounting_period_not_latest_filing_date_only(self):
        class FakeResponse:
            def json(self):
                return {"status": "000", "list": [
                    {"report_nm": "사업보고서 (2025.12)", "rcept_dt": "20260320"},
                    {"report_nm": "반기보고서 (2026.06)", "rcept_dt": "20260814"},
                    {"report_nm": "분기보고서 (2026.09)", "rcept_dt": "20261114"},
                    {"report_nm": "주요사항보고서", "rcept_dt": "20261128"},
                ]}
        with patch("dart_smart_score.requests.get", return_value=FakeResponse()):
            result = discover_latest_filing("00123456", "테스트기업")
        self.assertEqual(result, {
            "year": 2026, "report_code": "11014",
            "period_label": "3분기 누적", "filing_date": "20261114"
        })


class DartBulkApiTests(unittest.TestCase):
    def test_bulk_query_scores_multiple_company_accounts_and_caches_result(self):
        import tempfile
        import dart_smart_score as engine
        rows = []
        values = {
            "매출액": ("1000", "900"), "영업이익": ("180", "150"),
            "당기순이익": ("120", "100"), "자산총계": ("2000", "1800"),
            "부채총계": ("900", "850"), "자본총계": ("1100", "950"),
            "유동자산": ("1000", "900"), "유동부채": ("500", "450"),
        }
        for name, (current, prior) in values.items():
            rows.append({
                "stock_code": "005930", "fs_div": "CFS", "rcept_no": "20261114001234",
                "account_nm": name, "thstrm_amount": current, "frmtrm_amount": prior,
                "thstrm_add_amount": current, "frmtrm_add_amount": prior,
            })
        class FakeResponse:
            def json(self):
                return {"status": "000", "list": rows}
        with tempfile.TemporaryDirectory() as tmp:
            old_cache, old_financial, old_path = engine.PERSISTENT_COMPANY_CACHE, engine.FINANCIAL_CACHE, engine.CACHE_PATH
            old_batches, old_companies = engine.BULK_API_BATCH_COUNT, engine.BULK_API_COMPANY_COUNT
            try:
                engine.PERSISTENT_COMPANY_CACHE, engine.FINANCIAL_CACHE = {}, {}
                engine.CACHE_PATH = os.path.join(tmp, "cache.json")
                engine.BULK_API_BATCH_COUNT = engine.BULK_API_COMPANY_COUNT = 0
                with patch("dart_smart_score.requests.get", return_value=FakeResponse()) as request:
                    preload_bulk_company_quality(
                        {"ETF1": [("005930", 1.0)]},
                        {"005930": {"corp_code": "00126380", "corp_name": "삼성전자"}},
                    )
                result = engine.FINANCIAL_CACHE["00126380"]
                self.assertEqual(result["source_depth"], "주요계정(BS/IS)")
                self.assertEqual(result["filing_date"], "20261114")
                self.assertIsNotNone(result["financial_quality_score"])
                self.assertEqual(request.call_count, 1)
                self.assertTrue(os.path.exists(engine.CACHE_PATH))
            finally:
                engine.PERSISTENT_COMPANY_CACHE, engine.FINANCIAL_CACHE = old_cache, old_financial
                engine.CACHE_PATH = old_path
                engine.BULK_API_BATCH_COUNT, engine.BULK_API_COMPANY_COUNT = old_batches, old_companies


class DartDeepUpgradeTests(unittest.TestCase):
    def test_full_statement_upgrade_reuses_bulk_period_without_extra_disclosure_lookup(self):
        import tempfile
        import dart_smart_score as engine
        bulk_result = {
            "source_depth": "주요계정(BS/IS)", "source_period": "2026 3분기 누적",
            "source_report_code": "11014", "filing_date": "20261114",
            "financial_quality_score": 75,
        }
        with tempfile.TemporaryDirectory() as tmp:
            old_cache, old_financial, old_path = engine.PERSISTENT_COMPANY_CACHE, engine.FINANCIAL_CACHE, engine.CACHE_PATH
            try:
                engine.PERSISTENT_COMPANY_CACHE = {
                    "00126380": {"checked_at": "2026-11-30T00:00:00+00:00", "result": bulk_result}
                }
                engine.FINANCIAL_CACHE = {"00126380": bulk_result}
                engine.CACHE_PATH = os.path.join(tmp, "cache.json")
                with patch("dart_smart_score.discover_latest_filing") as discover:
                    with patch("dart_smart_score.get_statement", return_value=([{"account_nm": "매출액"}], "CFS")) as statement:
                        with patch("dart_smart_score.score_company", return_value={"financial_quality_score": 82}):
                            result = get_company_quality("00126380", "삼성전자", force_full=True)
                discover.assert_not_called()
                statement.assert_called_once_with("00126380", "삼성전자", 2026, "11014")
                self.assertEqual(result["source_depth"], "전체 재무제표(BS/IS/CF)")
                self.assertEqual(result["financial_quality_score"], 82)
            finally:
                engine.PERSISTENT_COMPANY_CACHE, engine.FINANCIAL_CACHE = old_cache, old_financial
                engine.CACHE_PATH = old_path

class KRXHoldingsSourceTests(unittest.TestCase):
    def test_find_holdings_date_uses_same_krx_source_for_any_brand(self):
        import dart_smart_score as engine
        sample = pd.DataFrame({"금액": [600, 400], "구성종목명": ["삼성전자", "SK하이닉스"]}, index=["005930", "000660"])
        sample.attrs.update({"source": "KRX PDF (pykrx)", "source_type": "KRX_PDF", "as_of": "2026-11-30", "full_list": True, "row_count": 2})
        with patch("dart_smart_score.fetch_krx_etf_holdings", return_value=sample) as fetch:
            result = engine.find_holdings_date("148020")
        fetch.assert_called_once_with("148020", lookback_days=10)
        self.assertEqual(result.attrs["source_type"], "KRX_PDF")
        self.assertTrue(result.attrs["full_list"])

    def test_saved_cache_marks_full_list_and_provenance(self):
        import tempfile, json
        import dart_smart_score as engine
        sample = pd.DataFrame({"금액": [600, 400], "구성종목명": ["삼성전자", "SK하이닉스"]}, index=["005930", "000660"])
        sample.attrs.update({"source": "운용사 공식 구성내역", "source_type": "ISSUER_OFFICIAL", "composition_type": "FUND_HOLDINGS", "as_of": "2026-11-30", "full_list": True, "row_count": 2})
        old = (engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META, engine.HOLDINGS_CACHE_PATH)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META = {}, {}, {}
                engine.HOLDINGS_CACHE_PATH = os.path.join(tmp, "holdings.json")
                with patch("dart_smart_score.find_holdings_date", return_value=sample):
                    result = engine.get_top_holdings("148020")
                with open(engine.HOLDINGS_CACHE_PATH, encoding="utf-8") as f: saved = json.load(f)
                entry = saved["holdings"]["148020"]
                self.assertEqual(len(result), 2)
                self.assertEqual(entry["source_type"], "ISSUER_OFFICIAL")
                self.assertEqual(entry["composition_type"], "FUND_HOLDINGS")
                self.assertTrue(entry["full_list"])
                self.assertEqual(entry["row_count"], 2)
                self.assertEqual(entry["as_of"], "2026-11-30")
        finally:
            engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META, engine.HOLDINGS_CACHE_PATH = old

class HoldingsFetchBudgetTests(unittest.TestCase):
    def test_full_universe_dart_run_does_not_fetch_uncached_etfs(self):
        import dart_smart_score as engine
        old = (engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META)
        try:
            engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META = {}, {}, {}
            with patch('dart_smart_score.find_holdings_date') as fetch:
                self.assertEqual(engine.get_top_holdings('999999', allow_fetch=False), [])
                fetch.assert_not_called()
            self.assertIn('우선순위 수집 대기', engine.ETF_HOLDINGS_META['999999']['source'])
        finally:
            engine.ETF_HOLDINGS_CACHE, engine.ETF_HOLDING_NAMES, engine.ETF_HOLDINGS_META = old

_HOLDINGS_CACHE_TMP = None
_ORIGINAL_HOLDINGS_CACHE_PATH = None


def setUpModule():
    """Keep tests from overwriting the real data/etf_holdings_cache.json."""
    global _HOLDINGS_CACHE_TMP, _ORIGINAL_HOLDINGS_CACHE_PATH
    import os as _os
    import tempfile as _tempfile
    import dart_smart_score as engine
    _HOLDINGS_CACHE_TMP = _tempfile.TemporaryDirectory()
    _ORIGINAL_HOLDINGS_CACHE_PATH = engine.HOLDINGS_CACHE_PATH
    engine.HOLDINGS_CACHE_PATH = _os.path.join(_HOLDINGS_CACHE_TMP.name, "etf_holdings_cache.json")


def tearDownModule():
    import dart_smart_score as engine
    engine.HOLDINGS_CACHE_PATH = _ORIGINAL_HOLDINGS_CACHE_PATH
    _HOLDINGS_CACHE_TMP.cleanup()


if __name__ == "__main__":
    unittest.main()
