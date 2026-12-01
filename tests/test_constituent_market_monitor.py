import unittest
from datetime import date, timedelta

from constituent_market_monitor import (
    build_company_market_signals, build_constituent_queue, build_etf_market_signals, calculate_stock_signal,
)


class ConstituentMarketMonitorTests(unittest.TestCase):
    def valid_entry(self):
        return {
            "composition_type": "FUND_HOLDINGS",
            "full_list": True,
            "source": "운용사 공식 실제 보유내역",
            "as_of": "2026-11-30",
            "weight_source": "ISSUER_WEIGHT",
            "weight_coverage_pct": 100,
            "items": [["005930", 0.25], ["000660", 0.75]],
            "names": {"005930": "삼성전자", "000660": "SK하이닉스"},
        }

    def test_cu_basket_is_excluded_from_stock_monitor(self):
        entry = self.valid_entry()
        entry["composition_type"] = "CU_BASKET"
        queue, etf_weights = build_constituent_queue(
            {"holdings": {"0183J0": entry}},
            {"stocks": [{"ticker": "005930", "isin": "KR7005930003", "market": "KOSPI"}]},
        )
        self.assertEqual(queue, [])
        self.assertEqual(etf_weights, {})

    def test_verified_holdings_map_only_domestic_constituents(self):
        queue, etf_weights = build_constituent_queue(
            {"holdings": {"0183J0": self.valid_entry()}},
            {"stocks": [
                {"ticker": "005930", "isin": "KR7005930003", "market": "KOSPI", "name": "삼성전자"},
                {"ticker": "000660", "isin": "KR7000660001", "market": "KOSPI", "name": "SK하이닉스"},
            ]},
        )
        self.assertEqual({x["ticker"] for x in queue}, {"005930", "000660"})
        self.assertEqual(etf_weights["0183J0"]["005930"], 25)
        self.assertEqual(etf_weights["0183J0"]["000660"], 75)

    def test_price_volume_signal_requires_21_observations(self):
        rows = [{"date": str(i), "close": 100, "volume": 100, "turnover_krw": 1000} for i in range(20)]
        self.assertEqual(calculate_stock_signal(rows)["status"], "20거래일 자료 축적 중")

    def test_global_company_list_prioritizes_observed_signals_not_etf_weight(self):
        start = date(2026, 11, 2)
        risk_history, opportunity_history = [], []
        for i in range(21):
            day = (start + timedelta(days=i)).isoformat()
            risk_close = 100 if i < 16 else 90 if i < 20 else 80
            opp_close = 100 if i < 16 else 115 if i < 20 else 120
            risk_history.append({"date": day, "close": risk_close, "volume": 100 if i < 20 else 200,
                                 "turnover_krw": 10000 if i < 20 else 20000})
            opportunity_history.append({"date": day, "close": opp_close, "volume": 100 if i < 20 else 200,
                                        "turnover_krw": 10000 if i < 20 else 20000})
        entry = self.valid_entry()
        entry["items"] = [["005930", 0.05], ["000660", 0.95]]
        entry["names"] = {"000660": "SK하이닉스", "005930": "삼성전자"}
        queue, _ = build_constituent_queue(
            {"holdings": {"0183J0": entry}},
            {"stocks": [
                {"ticker": "005930", "isin": "KR7005930003", "market": "KOSPI", "name": "삼성전자"},
                {"ticker": "000660", "isin": "KR7000660001", "market": "KOSPI", "name": "SK하이닉스"},
            ]},
        )
        rows = build_company_market_signals(
            queue, {"005930": risk_history, "000660": opportunity_history}
        )
        self.assertEqual([x["ticker"] for x in rows], ["005930", "000660"])
        self.assertEqual(rows[0]["investigation_priority"], "위기 우선확인")
        self.assertTrue(rows[0]["etf_exposure_is_context_only"])
        self.assertEqual(rows[0]["etf_exposures"][0]["weight_pct"], 5.0)
        self.assertEqual(rows[1]["etf_exposures"][0]["weight_pct"], 95.0)

    def test_price_volume_risk_and_opportunity_are_separate_from_investor_flows(self):
        start = date(2026, 11, 2)
        risk_history, opportunity_history = [], []
        for i in range(21):
            day = (start + timedelta(days=i)).isoformat()
            risk_close = 100 if i < 16 else 90 if i < 20 else 80
            opp_close = 100 if i < 16 else 115 if i < 20 else 120
            risk_history.append({"date": day, "close": risk_close, "volume": 100 if i < 20 else 200,
                                 "turnover_krw": 10000 if i < 20 else 20000})
            opportunity_history.append({"date": day, "close": opp_close, "volume": 100 if i < 20 else 200,
                                       "turnover_krw": 10000 if i < 20 else 20000})
        self.assertEqual(calculate_stock_signal(risk_history)["signal"], "하락·거래량 급증 점검")
        self.assertEqual(calculate_stock_signal(opportunity_history)["signal"], "상승·거래량 급증 관찰")

        entry = self.valid_entry()
        history = {"005930": risk_history, "000660": opportunity_history}
        result = build_etf_market_signals(
            {"holdings": {"0183J0": entry}},
            {"stocks": [
                {"ticker": "005930", "isin": "KR7005930003", "market": "KOSPI", "name": "삼성전자"},
                {"ticker": "000660", "isin": "KR7000660001", "market": "KOSPI", "name": "SK하이닉스"},
            ]},
            history,
        )["0183J0"]
        self.assertEqual(result["risk_weight_pct"], 25)
        self.assertEqual(result["opportunity_weight_pct"], 75)
        self.assertIn("외국인·기관 순매수", result["investor_net_buy_status"])


if __name__ == "__main__":
    unittest.main()
