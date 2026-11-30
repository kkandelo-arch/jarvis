import unittest
import pandas as pd

from build_stock_master_list import build_rows


class StockMasterListTests(unittest.TestCase):
    def test_maps_krx_standard_code_to_short_ticker_and_keeps_listing_metadata(self):
        frames = {
            "KOSPI": pd.DataFrame([{
                "표준코드": "KR7005930003",
                "종목명": "삼성전자",
                "영문종목명": "SAMSUNG ELECTRONICS",
                "시장구분": "KOSPI",
                "소속부": "유가증권",
                "증권구분": "주권",
                "주식종류": "보통주",
                "상장일": "19750611",
                "액면가": 100,
                "상장주식수": 6000000000,
            }], index=["005930"])
        }
        rows = build_rows(frames)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ticker"], "005930")
        self.assertEqual(rows[0]["isin"], "KR7005930003")
        self.assertEqual(rows[0]["name"], "삼성전자")
        self.assertEqual(rows[0]["listing_date"], "19750611")


if __name__ == "__main__":
    unittest.main()
