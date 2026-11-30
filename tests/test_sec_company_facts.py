import unittest
from unittest.mock import patch
from sec_company_facts import ticker_map

class SecTickerMappingTests(unittest.TestCase):
    def test_spacex_ticker_is_public_company(self):
        with patch("sec_company_facts.requests.get") as get:
            get.return_value.json.return_value = {}
            get.return_value.raise_for_status.return_value = None
            self.assertEqual(ticker_map()["SPCX"], "0001181412")

if __name__ == "__main__":
    unittest.main()
