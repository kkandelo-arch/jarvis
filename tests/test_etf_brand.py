import unittest

from etf_brand import classify_etf_brand, enrich_etf_master, summarize_brands


class ETFBrandTests(unittest.TestCase):
    def test_classifies_brands_observed_in_krx_master(self):
        cases = {
            "TIGER 미국S&P500": "TIGER",
            "KODEX 200": "KODEX",
            "RISE 미국AI클라우드인프라": "RISE",
            "SOL 미국배당다우존스": "SOL",
            "PLUS 한화그룹주": "PLUS",
            "ACE 미국나스닥100": "ACE",
            "TIME 글로벌탑픽액티브": "TIME",
            "1Q 미국나스닥100": "1Q",
            "KoAct 미국바이오헬스케어액티브": "KoAct",
            "HANARO 유럽방산": "HANARO",
            "마이티 200TR": "마이티",
            "MIDAS 일본테크액티브": "MIDAS",
            "파워 K-주주가치액티브": "파워",
            "UNICORN 생성형AI강소기업액티브": "UNICORN",
            "DAISHIN AI반도체&인프라액티브": "DAISHIN",
            "TRUSTON 주주가치액티브": "TRUSTON",
            "KCGI 미국S&P500 TOP10": "KCGI",
            "TREX": "TREX",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(classify_etf_brand(name), expected)

    def test_unknown_name_is_not_guessed(self):
        self.assertEqual(classify_etf_brand("신규 브랜드 ETF"), "기타/미분류")
        self.assertEqual(classify_etf_brand(""), "기타/미분류")

    def test_enrichment_preserves_krx_identity_and_counts(self):
        source = [
            {"ticker": "000001", "name": "TIGER 미국S&P500"},
            {"ticker": "000002", "name": "KODEX 200"},
            {"ticker": "000003", "name": "RISE 미국AI"},
        ]
        result = enrich_etf_master(source)
        self.assertEqual([x["ticker"] for x in result], ["000001", "000002", "000003"])
        self.assertEqual(summarize_brands(result), {"KODEX": 1, "RISE": 1, "TIGER": 1})


if __name__ == "__main__":
    unittest.main()
