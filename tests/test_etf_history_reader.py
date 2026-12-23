import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import pandas as pd
except ImportError:  # pragma: no cover
    pd = None

COLUMNS = ["request_bas_dd", "ticker", "기준일", "종가", "NAV", "거래대금"]


@unittest.skipIf(pd is None, "pandas 없음")
class EtfHistoryReaderTests(unittest.TestCase):
    def frame(self, rows):
        return pd.DataFrame(rows, columns=COLUMNS)

    def two_days(self):
        return self.frame([
            ["20240102", "069500", "20240102", "100", "100", "500"],
            ["20240102", "0183J0", "20240102", "50", "50", "0"],
            ["20240103", "069500", "20240103", "100", "100", "0"],
            ["20240103", "0183J0", "20240103", "50", "50", "0"],
        ])

    def test_closed_day_is_dropped(self):
        from etf_history_reader import split_closed_days
        rows, closed, no_value = split_closed_days(self.two_days())
        self.assertEqual(closed, ["20240103"])
        self.assertEqual(no_value, [])
        self.assertEqual(sorted(set(rows["기준일"])), ["20240102"])

    def test_zero_value_etf_on_trading_day_is_kept(self):
        from etf_history_reader import split_closed_days
        rows, _, _ = split_closed_days(self.two_days())
        self.assertEqual(sorted(rows["ticker"]), ["0183J0", "069500"])

    def test_number_text(self):
        from etf_history_reader import to_number
        out = to_number(pd.Series(["1,234", "-", "", "5"])).tolist()
        self.assertEqual(out[0], 1234)
        self.assertTrue(math.isnan(out[1]))
        self.assertTrue(math.isnan(out[2]))
        self.assertEqual(out[3], 5)

    def test_date_formats(self):
        from etf_history_reader import normalize_date
        out = normalize_date(pd.Series(["2024/01/02", "2024-01-02", "20240102"])).tolist()
        self.assertEqual(out, ["20240102"] * 3)

    def test_day_without_values_is_reported(self):
        from etf_history_reader import split_closed_days
        df = self.frame([
            ["20240102", "069500", "20240102", "100", "100", "500"],
            ["20240104", "069500", "20240104", "100", "100", ""],
        ])
        rows, closed, no_value = split_closed_days(df)
        self.assertEqual(closed, ["20240104"])
        self.assertEqual(no_value, ["20240104"])
        self.assertEqual(list(rows["기준일"]), ["20240102"])

    def write_year(self, directory, year, rows):
        path = os.path.join(directory, f"etf_daily_{year}.csv.gz")
        self.frame(rows).to_csv(path, index=False, compression="gzip")

    def test_load_files_with_year_filter_and_columns(self):
        from etf_history_reader import load_trading_rows
        with tempfile.TemporaryDirectory() as d:
            self.write_year(d, 2023, [["20231228", "069500", "20231228", "90", "90", "300"]])
            self.write_year(d, 2024, [
                ["20240101", "069500", "20240101", "90", "90", "0"],
                ["20240102", "069500", "20240102", "1,100", "1,100", "700"],
            ])
            with open(os.path.join(d, "etf_daily_2024_days.json"), "w", encoding="utf-8") as f:
                f.write("{}")
            rows, closed, no_value = load_trading_rows(d, years=[2024], columns=["종가"])
            self.assertEqual(closed, ["20240101"])
            self.assertEqual(no_value, [])
            self.assertEqual(list(rows["기준일"]), ["20240102"])
            self.assertEqual(list(rows["ticker"]), ["069500"])
            self.assertEqual(float(rows["종가"].iloc[0]), 1100.0)
            self.assertNotIn("NAV", rows.columns)

    def test_missing_files_raise(self):
        from etf_history_reader import load_trading_rows
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError):
                load_trading_rows(d)


if __name__ == "__main__":
    unittest.main()
