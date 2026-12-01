"""Fetch official issuer constituent tables only for ETFs with identified data gaps.\n\nRevision: persist parsed official tables for the targeted-gap workflow.

The result preserves the issuer's original definition and does not relabel a
Portfolio Deposit File (PDF) as actual fund holdings.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests

TARGETS = {
    "0218J0": {
        "name": "RISE 미국우주&로봇TOP2미국채혼합50",
        "brand": "RISE",
        "url": "https://www.riseetf.co.kr/prod/finderDetail/44K7",
        "definition": "ISSUER_OFFICIAL_COMPOSITION_PDF",
    },
    "0207G0": {
        "name": "SOL 우주항공밸류체인",
        "brand": "SOL",
        "url": "https://www.soletf.co.kr/ko/fund/etf/211116",
        "definition": "ISSUER_OFFICIAL_COMPOSITION_PDF",
    },
    "421320": {
        "name": "PLUS 우주항공",
        "brand": "PLUS",
        "url": "https://www.plusetf.co.kr/product/detail?n=006344",
        "definition": "ISSUER_OFFICIAL_COMPOSITION_PDF",
    },
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}
OUT = Path("data/issuer_constituent_probe.json")


def clean(value):
    if pd.isna(value):
        return None
    return str(value).strip()


def main():
    session = requests.Session()
    session.headers.update(HEADERS)
    results = []
    for ticker, meta in TARGETS.items():
        item = {
            "ticker": ticker, **meta, "collected_at": datetime.now(timezone.utc).isoformat(),
            "status": "FAILED", "as_of": None, "row_count": 0, "full_list": False,
            "weight_coverage_pct": None, "rows": [], "download_links": [],
        }
        try:
            response = session.get(meta["url"], timeout=(8, 25))
            response.raise_for_status()
            html = response.text
            item["final_url"] = response.url
            item["http_status"] = response.status_code
            dates = re.findall(r"(?:기준일|기준일자|기준일\s*:)\s*[:：]?\s*(20\d{2}[.\-/]\d{1,2}[.\-/]\d{1,2})", html)
            if dates:
                item["as_of"] = dates[0].replace(".", "-").replace("/", "-")
            try:
                tables = pd.read_html(response.text)
            except ValueError:
                tables = []
            selected = []
            for table in tables:
                cols = [re.sub(r"\\s+", "", str(c)) for c in table.columns]
                joined = " ".join(cols)
                if ("종목명" in joined or "보유종목" in joined) and ("비중" in joined or "평가금액" in joined):
                    selected.append(table)
            if selected:
                table = max(selected, key=len)
                item["rows"] = [
                    {str(k): clean(v) for k, v in row.items()}
                    for row in table.to_dict(orient="records")
                ]
                item["row_count"] = len(item["rows"])
                item["status"] = "TABLE_FOUND"
                weight_cols = [c for c in table.columns if "비중" in str(c)]
                if weight_cols:
                    vals = pd.to_numeric(
                        table[weight_cols[0]].astype(str).str.replace("%", "", regex=False).str.replace(",", "", regex=False),
                        errors="coerce",
                    )
                    item["weight_coverage_pct"] = round(float(vals.notna().mean() * 100), 2) if len(vals) else 0
            else:
                item["status"] = "PAGE_OK_TABLE_NOT_FOUND"
            links = re.findall(r'''href=["']([^"']+)["'][^>]*>[^<]*(?:엑셀 다운로드|구성종목|PDF 다운로드)''', html, re.I)
            item["download_links"] = [urljoin(response.url, x) for x in links[:20]]
        except Exception as exc:
            item["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
        results.append(item)
        print(json.dumps({
            "ticker": ticker, "status": item["status"], "http_status": item.get("http_status"),
            "row_count": item["row_count"], "as_of": item["as_of"],
            "weight_coverage_pct": item["weight_coverage_pct"], "error": item.get("error"),
        }, ensure_ascii=False), flush=True)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_policy": "official issuer fallback only; no blanket issuer crawling",
        "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
