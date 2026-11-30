import unittest
import pandas as pd
from issuer_etf_holdings import get_issuer_holdings

class IssuerHoldingsTests(unittest.TestCase):
    def test_unknown_fund_returns_no_issuer_override(self):
        date, frame = get_issuer_holdings("000000")
        self.assertIsNone(date)
        self.assertIsNone(frame)

if __name__ == "__main__":
    unittest.main()
