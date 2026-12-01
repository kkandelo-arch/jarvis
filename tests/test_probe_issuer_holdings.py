import unittest

from probe_issuer_holdings import Tables, TARGETS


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

    def test_each_issuer_source_keeps_its_reviewed_composition_type(self):
        # A cash row alone is not a universal classifier. The known SOL
        # sample was manually reviewed as a CU basket; RISE/PLUS remain
        # unverified official composition until source semantics are proven.
        self.assertEqual(TARGETS["0183J0"]["composition_type"], "ISSUER_OFFICIAL_COMPOSITION_PDF_UNVERIFIED")
        self.assertEqual(TARGETS["0207G0"]["composition_type"], "CU_BASKET")
        self.assertEqual(TARGETS["0218J0"]["composition_type"], "ISSUER_OFFICIAL_COMPOSITION_PDF_UNVERIFIED")
        self.assertEqual(TARGETS["421320"]["composition_type"], "ISSUER_OFFICIAL_COMPOSITION_PDF_UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
