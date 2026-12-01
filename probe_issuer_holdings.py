"""Fetch only official issuer constituent tables for ETFs with known data gaps."""
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import requests

TARGETS = {
    "0183J0": {"name":"TIGER 미국우주테크","brand":"TIGER","url":"https://investments.miraeasset.com/tigeretf/ko/product/search/detail/index.do?ksdFund=KR70183J0002","definition":"ISSUER_OFFICIAL_COMPOSITION_PDF","composition_type":"ISSUER_OFFICIAL_COMPOSITION_PDF_UNVERIFIED"},
    "0218J0": {"name":"RISE 미국우주&로봇TOP2미국채혼합50","brand":"RISE","url":"https://www.riseetf.co.kr/prod/finderDetail/44K7","definition":"ISSUER_OFFICIAL_COMPOSITION_PDF","composition_type":"ISSUER_OFFICIAL_COMPOSITION_PDF_UNVERIFIED"},
    "0207G0": {"name":"SOL 우주항공밸류체인","brand":"SOL","url":"https://www.soletf.co.kr/ko/fund/etf/211116?tabIndex=3","definition":"ISSUER_OFFICIAL_COMPOSITION_PDF","composition_type":"CU_BASKET"},
    "421320": {"name":"PLUS 우주항공","brand":"PLUS","url":"https://www.plusetf.co.kr/product/detail?n=006344","definition":"ISSUER_OFFICIAL_COMPOSITION_PDF","composition_type":"ISSUER_OFFICIAL_COMPOSITION_PDF_UNVERIFIED"},
}
HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36","Accept-Language":"ko-KR,ko;q=0.9"}
OUT=Path("data/issuer_constituent_probe.json")
PROBE_VERSION="2"
SOURCE_POLICY="Official issuer product pages only. Reported composition is not automatically equivalent to legally verified actual fund holdings; KRX CU baskets remain a separate source type."


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables=[]; self.table=None; self.row=None; self.cell=None
    def handle_starttag(self, tag, attrs):
        if tag=="table": self.table=[]
        elif tag=="tr" and self.table is not None: self.row=[]
        elif tag in ("td","th") and self.row is not None: self.cell=[]
    def handle_data(self, data):
        if self.cell is not None: self.cell.append(data)
    def handle_endtag(self, tag):
        if tag in ("td","th") and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split())); self.cell=None
        elif tag=="tr" and self.row is not None:
            if self.row: self.table.append(self.row)
            self.row=None
        elif tag=="table" and self.table is not None:
            self.tables.append(self.table); self.table=None


def main():
    session=requests.Session(); session.headers.update(HEADERS); results=[]
    for ticker, meta in TARGETS.items():
        item={"ticker":ticker,**meta,"probe_version":PROBE_VERSION,
              "source_type":"ISSUER_OFFICIAL_PAGE",
              "is_actual_fund_holdings_verified":False,
              "collected_at":datetime.now(timezone.utc).isoformat(),
              "status":"FAILED","as_of":None,"row_count":0,"full_list":False,
              "weight_coverage_pct":None,"rows":[],"download_links":[]}
        try:
            response=session.get(meta["url"],timeout=(4,8)); response.raise_for_status()
            html=response.text; item["final_url"]=response.url; item["http_status"]=response.status_code
            dates=re.findall(r"(?:기준일|기준일자)\s*[:：]?\s*(20\d{2}[-./]\d{1,2}[-./]\d{1,2})",html)
            if dates: item["as_of"]=dates[0].replace(".","-").replace("/","-")
            parser=Tables(); parser.feed(html)
            selected=[]
            for rows in parser.tables:
                if not rows: continue
                header=rows[0]; joined=" ".join(header)
                if ("종목명" in joined or "보유종목" in joined) and ("비중" in joined or "평가금액" in joined):
                    selected.append(rows)
            if selected:
                table=max(selected,key=len); headers=table[0]
                item["rows"]=[dict(zip(headers,row)) for row in table[1:] if len(row)==len(headers)]
                item["row_count"]=len(item["rows"]); item["status"]="TABLE_FOUND"
                weight_index=next((i for i,h in enumerate(headers) if "비중" in h),None)
                if weight_index is not None and item["rows"]:
                    weight_values=[]
                    for row in item["rows"]:
                        match=re.search(r"-?\d+(?:\.\d+)?",row.get(headers[weight_index],""))
                        if match: weight_values.append(float(match.group()))
                    item["weight_coverage_pct"]=round(len(weight_values)/len(item["rows"])*100,2)
                    item["weight_sum_pct"]=round(sum(weight_values),2)
                    item["full_list"]=item["weight_coverage_pct"]==100 and 99.5 <= item["weight_sum_pct"] <= 100.5
                # Composition type is source-specific and manually reviewed;
                # a cash row alone is not a universal CU-basket classifier.
                item["source_type"]="ISSUER_OFFICIAL_PAGE"
                item["is_actual_fund_holdings_verified"]=False
                item["cash_included"]=any(
                    any(token in str(value) for token in ("현금", "예금", "예치금"))
                    for row in item["rows"] for value in row.values()
                )
                item["full_list_candidate"]=bool(
                    item["weight_coverage_pct"]==100
                    and item.get("weight_sum_pct") is not None
                    and 99.5 <= item["weight_sum_pct"] <= 100.5
                )
                # An HTML table's visible rows alone do not prove pagination
                # is complete. Keep full_list false until a source-specific
                # pagination/count rule is independently validated.
                item["full_list"]=False
                item["status"]="TABLE_FOUND_REVIEW_REQUIRED"
            else: item["status"]="PAGE_OK_TABLE_NOT_FOUND"
            item["download_links"]=[urljoin(response.url,x) for x in re.findall(r'''href=["']([^"']+)''',html,re.I) if any(k in x.lower() for k in ("xls","xlsx","pdf","download"))][:30]
        except Exception as exc: item["error"]=f"{type(exc).__name__}: {str(exc)[:300]}"
        results.append(item); print(json.dumps(item,ensure_ascii=False),flush=True)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "probe_version":PROBE_VERSION,
        "source_policy":SOURCE_POLICY,
        "actual_fund_holdings_verified_count":0,
        "results":results
    },ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__": main()
