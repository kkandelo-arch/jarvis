"""risk_monitor 52주 밴드: 252거래일 미만이면 판정하지 않는다 (KRX 모듈을 불러오지 않음)."""
import ast
import pathlib
import unittest

import pandas as pd

SRC = pathlib.Path(__file__).resolve().parents[1] / "risk_monitor.py"


def _load():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    keep = [n for n in tree.body
            if (isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "BAND_DAYS" for t in n.targets))
            or (isinstance(n, ast.FunctionDef) and n.name == "band_position")]
    ns = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(SRC), "exec"), ns)
    return ns["BAND_DAYS"], ns["band_position"]


BAND_DAYS, band_position = _load()


class BandPositionTest(unittest.TestCase):
    def test_same_rule_as_discovery(self):
        self.assertEqual(BAND_DAYS, 252)
        self.assertIn("tail(252)", (SRC.parent / "etf_discovery.py").read_text(encoding="utf-8"))

    def test_short_history_is_not_52w(self):
        closes = pd.Series([float(100 + i) for i in range(165)])
        self.assertEqual(band_position(closes), (None, 165))

    def test_full_year_uses_last_252(self):
        closes = pd.Series([1000.0] + [float(100 + i) for i in range(300)])
        position, days = band_position(closes)
        self.assertEqual(days, 252)
        self.assertAlmostEqual(position, 100.0)

    def test_low_end(self):
        closes = pd.Series([float(300 - i) for i in range(252)])
        position, days = band_position(closes)
        self.assertEqual(days, 252)
        self.assertAlmostEqual(position, 0.0)

    def test_flat_and_nan(self):
        self.assertIsNone(band_position(pd.Series([100.0] * 260))[0])
        closes = pd.Series([float("nan")] * 10 + [float(100 + i) for i in range(251)])
        self.assertEqual(band_position(closes), (None, 251))


if __name__ == "__main__":
    unittest.main()
