import unittest
import krx_investor_flow as kif
import investment_decisions as idc
import constituent_disclosure_monitor as cdm


class TestKrxInvestorFlowAndRecovery(unittest.TestCase):
    def test_etfro_constituent_flow_summary_maps_domestic_stocks(self):
        etfro = {
            "records": {
                "069500": {
                    "status": "OK",
                    "full_list": True,
                    "as_of": "20261229",
                    "rows": [
                        {"code": "005930", "name": "삼성전자", "weight_pct": 30.0},
                        {"code": "SPCX", "name": "SpaceX", "weight_pct": 10.0},
                    ],
                },
                "999999": {
                    "status": "PARTIAL",
                    "full_list": False,
                    "rows": [{"code": "005930", "name": "삼성전자", "weight_pct": 50.0}],
                },
            }
        }
        stocks = {
            "005930": {
                "name": "삼성전자",
                "institution_net_eok": 200.0,
                "foreign_net_eok": -100.0,
                "combined_net_eok": 100.0,
            }
        }
        res = kif.build_etf_constituent_flow_summaries(etfro, stocks)
        self.assertIn("069500", res)
        self.assertNotIn("999999", res)
        self.assertEqual(res["069500"]["matched_domestic_count"], 1)
        self.assertEqual(res["069500"]["sum_institution_net_eok"], 200.0)
        self.assertEqual(res["069500"]["weighted_institution_net_eok"], 60.0)

    def test_uninvestable_short_history_etf_is_excluded_not_pending(self):
        item = {
            "ticker": "0183J0",
            "components": {
                "investable": False,
                "investability_failed_reasons": ["상장기간 부족(15거래일)"],
                "momentum_score": None,
                "band_score": None,
                "supply_score": None,
                "smart_score_available": False,
            },
        }
        result = idc.classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "신규 투자 제외")
        self.assertIn("상장기간 부족", result["reason"])

    def test_investable_but_missing_data_remains_pending(self):
        item = {
            "ticker": "123456",
            "components": {
                "investable": True,
                "momentum_score": None,
                "band_score": None,
                "supply_score": None,
                "smart_score_available": False,
            },
        }
        result = idc.classify_opportunity_action(item, 20)
        self.assertEqual(result["action"], "판단보류")

    def test_etfro_disclosure_fallback_queue_maps_domestic_companies(self):
        etfro = {
            "records": {
                "069500": {
                    "status": "OK",
                    "full_list": True,
                    "rows": [
                        {"code": "005930", "name": "삼성전자", "weight_pct": 31.5},
                        {"code": "SPCX", "name": "SpaceX", "weight_pct": 25.0},
                    ],
                }
            }
        }
        corp_map = {"mapping": {"005930": {"corp_code": "00126380", "corp_name": "삼성전자"}}}
        queue, stats = cdm.build_etfro_fallback_company_queue(etfro, corp_map, portfolio_tickers=["069500"])
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["corp_code"], "00126380")
        self.assertTrue(queue[0]["priority_holding"])
        self.assertEqual(stats["etfro_etf_count"], 1)


if __name__ == "__main__":
    unittest.main()
