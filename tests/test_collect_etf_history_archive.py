import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import shutil
import tempfile
import unittest

import collect_etf_history_archive as m

try:
    import pandas as pd
except Exception:  # 로컬에 pandas가 없을 때만 해당 시험을 건너뜀
    pd = None


class RangeIndex:
    names = [None]


class FakeFrame:
    def __init__(self, tickers):
        self.tickers = list(tickers)
        self.index = RangeIndex()
        self.columns = ["ticker", "name", "종가"]

    def __len__(self):
        return len(self.tickers)

    def to_dict(self, orient="records"):
        return [{"ticker": t, "name": f"N{t}", "종가": 100.0} for t in self.tickers]


def run(directory, start, end, fetch, **kw):
    return m.collect(m.parse_date(start), m.parse_date(end), directory, fetch,
                     pause=0, log=lambda *_: None, **kw)


class HistoryArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def read_rows(self, year, directory=None):
        with gzip.open(m.data_path(directory or self.tmp, year), "rt", encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))

    def read_days(self, year):
        with open(m.days_path(self.tmp, year), encoding="utf-8") as fh:
            return json.load(fh)

    def test_requests_weekdays_only(self):
        calls = []
        run(self.tmp, "20200103", "20200106", lambda d: calls.append(d) or FakeFrame(["A"]))
        self.assertEqual(calls, ["20200103", "20200106"])

    def test_keeps_every_row_of_the_day(self):
        run(self.tmp, "20200102", "20200102", lambda d: FakeFrame(["C", "A", "B"]))
        rows = self.read_rows(2020)
        self.assertEqual([r["ticker"] for r in rows], ["A", "B", "C"])
        self.assertTrue(all(r[m.DATE_COL] == "20200102" for r in rows))
        self.assertEqual(rows[0]["종가"], "100.0")

    def test_zero_row_day_is_done_not_failed(self):
        run(self.tmp, "20200101", "20200101", lambda d: FakeFrame([]))
        days = self.read_days(2020)
        self.assertEqual(days["done"], {"20200101": 0})
        self.assertEqual(days["failed"], {})
        manifest = m.build_manifest(self.tmp, m.parse_date("20200101"), m.parse_date("20200101"))
        self.assertEqual(manifest["files"][0]["zero_dates"], ["20200101"])

    def test_failed_day_is_retried_next_run(self):
        def bad(d):
            if d == "20200103":
                raise RuntimeError("boom")
            return FakeFrame(["A"])
        run(self.tmp, "20200102", "20200103", bad)
        days = self.read_days(2020)
        self.assertIn("20200103", days["failed"])
        self.assertNotIn("20200103", days["done"])
        calls = []
        run(self.tmp, "20200102", "20200103", lambda d: calls.append(d) or FakeFrame(["A"]))
        self.assertEqual(calls, ["20200103"])
        days = self.read_days(2020)
        self.assertEqual(days["failed"], {})
        self.assertEqual(sorted(days["done"]), ["20200102", "20200103"])
        self.assertEqual(len(self.read_rows(2020)), 2)

    def test_budget_stop_leaves_pending(self):
        clock = [0]

        def fetch(d):
            clock[0] += 100
            return FakeFrame(["A"])
        summary = run(self.tmp, "20200106", "20200109", fetch, max_seconds=150, clock=lambda: clock[0])
        self.assertTrue(summary["stopped_by_budget"])
        self.assertEqual(summary["pending"], ["20200108", "20200109"])
        self.assertEqual(sorted(self.read_days(2020)["done"]), ["20200106", "20200107"])

    def test_year_split_and_manifest_hash(self):
        run(self.tmp, "20201231", "20210104", lambda d: FakeFrame(["A", "B"]))
        manifest = m.build_manifest(self.tmp, m.parse_date("20201231"), m.parse_date("20210104"), None, "etf-history-v1")
        self.assertEqual([f["year"] for f in manifest["files"]], [2020, 2021])
        for f in manifest["files"]:
            with open(os.path.join(self.tmp, f["file"]), "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), f["sha256"])
        self.assertEqual(manifest["totals"]["rows"], 6)
        self.assertEqual(manifest["totals"]["failed_dates"], 0)

    def test_same_input_gives_same_file(self):
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, True)
        for d in (self.tmp, other):
            run(d, "20200102", "20200103", lambda x: FakeFrame(["B", "A"]))
        with open(m.data_path(self.tmp, 2020), "rb") as a, open(m.data_path(other, 2020), "rb") as b:
            self.assertEqual(a.read(), b.read())

    @unittest.skipIf(pd is None, "pandas 없음")
    def test_named_index_becomes_column(self):
        frame = pd.DataFrame({"name": ["x", "y"], "NAV": [1.5, float("nan")]},
                             index=pd.Index(["A", "B"], name="ticker"))
        columns, rows = m.frame_rows(frame, "20200102")
        self.assertEqual(columns[:2], [m.DATE_COL, "ticker"])
        self.assertEqual(rows[0]["ticker"], "A")
        self.assertEqual(rows[1]["NAV"], "")


if __name__ == "__main__":
    unittest.main()
