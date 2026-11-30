"""Import a user-downloaded official KRX ETF PDF export; no web scraping."""
import argparse, hashlib, json, re
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

ALIASES = {
 "ticker": ("티커","종목코드","구성종목코드","단축코드","compst_itm_no","isu_srt_cd","short_code","code"),
 "name": ("구성종목명","종목명","compst_itm_nm","itm_han_nm","name"),
 "quantity": ("계약수","수량","구성수량","cu1_shrs","quantity","qty"),
 "value": ("금액","평가금액","구성금액","compst_amt","valu_amt","value","amount"),
 "weight": ("비중","구성비중","보유비중","compst_rto","weight"),
}
def norm(v): return re.sub(r"[\\s_()%]", "", str(v or "")).lower()
def find_col(cols, aliases):
 m={norm(c):c for c in cols}
 return next((m[norm(a)] for a in aliases if norm(a) in m),None)
def read_export(path):
 p=Path(path); s=p.suffix.lower()
 if s in (".xlsx",".xls"): return pd.read_excel(p,dtype=str)
 if s==".csv":
  try: return pd.read_csv(p,dtype=str,encoding="utf-8-sig")
  except UnicodeDecodeError: return pd.read_csv(p,dtype=str,encoding="cp949")
 if s==".json":
  x=json.loads(p.read_text(encoding="utf-8-sig"))
  if isinstance(x,dict): x=x.get("OutBlock_1",x.get("rows",x))
  return pd.DataFrame(x)
 raise ValueError("지원 파일 형식은 xlsx, xls, csv, json 입니다.")
def normalize_pdf(frame):
 if frame is None or frame.empty: raise ValueError("KRX PDF 파일에 구성종목 데이터가 없습니다.")
 c={k:find_col(frame.columns,v) for k,v in ALIASES.items()}
 if not c["ticker"] or not c["value"]: raise ValueError(f"필수 컬럼(구성종목 코드, 평가금액)을 찾지 못했습니다: {list(frame.columns)}")
 rows=[]
 for _,r in frame.iterrows():
  code=str(r[c["ticker"]] or "").strip()
  if not code or code.lower() in ("nan","none","-"): continue
  name=str(r[c["name"]]).strip() if c["name"] else code
  if name.lower()=="nan": name=code
  def num(k):
   if not c[k]: return None
   v=str(r[c[k]] or "").replace(",","").replace("%","").strip()
   if v.lower() in ("","nan","none","-"): return None
   try: return float(v)
   except ValueError: return None
  value,qty,w=num("value"),num("quantity"),num("weight")
  if value is None or value<0: continue
  rows.append({"code":code.zfill(6) if code.isdigit() else code,"name":name,"quantity":qty,"value":value,"weight":w})
 if not rows: raise ValueError("유효한 구성종목 행을 찾지 못했습니다.")
 total=sum(x["value"] for x in rows)
 for x in rows:
  if x["weight"] is not None:
   x["weight"]=x["weight"]/100 if x["weight"]>1 else x["weight"]; x["weight_source"]="KRX 원본"
  elif total>0: x["weight"]=x["value"]/total; x["weight_source"]="평가금액 기준 계산"
  else: x["weight_source"]="미확인"
 return rows
def import_pdf_file(input_path,ticker,name,as_of,cache_path):
 src=Path(input_path); raw=src.read_bytes(); rows=normalize_pdf(read_export(src))
 if not re.fullmatch(r"\\d{6}",str(ticker).strip()): raise ValueError("ETF 단축코드는 숫자 6자리여야 합니다.")
 if not re.fullmatch(r"\\d{8}",str(as_of).strip()): raise ValueError("기준일은 YYYYMMDD 형식이어야 합니다.")
 p=Path(cache_path); p.parent.mkdir(parents=True,exist_ok=True)
 payload=json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"holdings":{}}
 h=payload.setdefault("holdings",{})
 h[str(ticker)]={"checked_at":datetime.now(timezone.utc).isoformat(),"source":"KRX PDF 사용자 다운로드","source_type":"KRX_PDF","as_of":f"{as_of[:4]}-{as_of[4:6]}-{as_of[6:]}","full_list":True,"row_count":len(rows),"raw_sha256":hashlib.sha256(raw).hexdigest(),"items":[[x["code"],round(float(x["weight"]),10)] for x in rows if x["weight"] is not None],"names":{x["code"]:x["name"] for x in rows},"quantities":{x["code"]:x["quantity"] for x in rows if x["quantity"] is not None},"values":{x["code"]:x["value"] for x in rows},"weight_sources":{x["code"]:x["weight_source"] for x in rows},"etf_name":str(name).strip()}
 payload["updated_at"]=datetime.now(timezone.utc).isoformat()
 tmp=p.with_suffix(p.suffix+".tmp"); tmp.write_text(json.dumps(payload,ensure_ascii=False,separators=(",",":")),encoding="utf-8"); tmp.replace(p)
 return h[str(ticker)]
def main():
 a=argparse.ArgumentParser(description="KRX ETF PDF 파일을 자비스 구성종목 캐시에 반영")
 a.add_argument("--input",required=True); a.add_argument("--ticker",required=True); a.add_argument("--name",required=True); a.add_argument("--as-of",required=True); a.add_argument("--cache",default="data/etf_holdings_cache.json")
 x=a.parse_args(); r=import_pdf_file(x.input,x.ticker,x.name,x.as_of,x.cache)
 print(json.dumps({"ticker":x.ticker,"name":x.name,"as_of":r["as_of"],"row_count":r["row_count"],"full_list":r["full_list"],"source":r["source"],"raw_sha256":r["raw_sha256"]},ensure_ascii=False))
if __name__=="__main__": main()
