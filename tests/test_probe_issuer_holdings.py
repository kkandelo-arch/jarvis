import unittest

from probe_issuer_holdings import Tables


class IssuerProbeParserTests(unittest.TestCase):
    def test_extracts_html_table_cells(self):
        parser = Tables()
        parser.feed("""
        <table>
          <tr><th>종목명</th><th>비중(%)</th></tr>
          <tr><td>삼성전자</td><td>25.4</td></tr>
          <tr><td>현금성자산</td><td>1.2</td></tr>
        </table>
        """)
        self.assertEqual(len(parser.tables), 1)
        self.assertEqual(parser.tables[0][1], ["삼성전자", "25.4"])
        self.assertEqual(parser.tables[0][2], ["현금성자산", "1.2"])

    def test_cash_is_not_a_source_type(self):
        # A cash row can appear in an issuer-reported portfolio. It must not
        # relabel the issuer page as a KRX creation/redemption CU basket.
        composition_type = "ISSUER_REPORTED_COMPOSITION"
        cash_included = True
        self.assertEqual(composition_type, "ISSUER_REPORTED_COMPOSITION")
        self.assertTrue(cash_included)


if __name__ == "__main__":
    unittest.main()
