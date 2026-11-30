import json, tempfile, unittest
from pathlib import Path
import pandas as pd
from krx_pdf_import import normalize_pdf, import_pdf_file

class KRXPDFImportTests(unittest.TestCase):
 def test_normalizes_all_rows_and_original_weights(self):
  f=pd.DataFrame([{"티커":"005930","구성종목명":"삼성전자","계약수":"10","금액":"600,000","비중":"60"},{"티커":"000660","구성종목명":"SK하이닉스","계약수":"5","금액":"400,000","비중":"40"}])
  r=normalize_pdf(f)
  self.assertEqual(len(r),2); self.assertEqual(r[0]["code"],"005930")
  self.assertAlmostEqual(r[1]["weight"],.4); self.assertEqual(r[0]["weight_source"],"KRX 원본")
 def test_calculates_weight_when_source_weight_missing(self):
  f=pd.DataFrame([{"종목코드":"005930","종목명":"삼성전자","평가금액":"750"},{"종목코드":"000660","종목명":"SK하이닉스","평가금액":"250"}])
  r=normalize_pdf(f); self.assertAlmostEqual(r[0]["weight"],.75)
  self.assertEqual(r[0]["weight_source"],"평가금액 기준 계산")
 def test_import_provenance_and_preserves_other_etfs(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d); src=p/"pdf.csv"
   src.write_text("티커,구성종목명,계약수,금액,비중\n005930,삼성전자,10,600000,60\n000660,SK하이닉스,5,400000,40\n",encoding="utf-8-sig")
   cache=p/"cache.json"; cache.write_text(json.dumps({"holdings":{"000001":{"items":[]}}}),encoding="utf-8")
   x=import_pdf_file(src,"069500","KODEX 200","20261130",cache)
   saved=json.loads(cache.read_text(encoding="utf-8"))
   self.assertTrue(x["full_list"]); self.assertEqual(x["source_type"],"KRX_PDF")
   self.assertEqual(x["row_count"],2); self.assertEqual(x["as_of"],"2026-11-30")
   self.assertIn("000001",saved["holdings"]); self.assertEqual(len(x["raw_sha256"]),64)
 def test_rejects_unknown_schema(self):
  with self.assertRaises(ValueError): normalize_pdf(pd.DataFrame([{"foo":"bar"}]))
if __name__=="__main__": unittest.main()
