import unittest

import krx_openapi


class KrxStockEndpointPathTests(unittest.TestCase):
    def test_stock_endpoints_use_sto_category(self):
        for table in (krx_openapi.STOCK_DAILY_ENDPOINTS, krx_openapi.STOCK_BASIC_ENDPOINTS):
            for market, endpoint in table.items():
                with self.subTest(market=market, endpoint=endpoint):
                    self.assertTrue(endpoint.startswith("sto/"))


if __name__ == "__main__":
    unittest.main()
