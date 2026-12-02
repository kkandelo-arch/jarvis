"""Collect official KRX KIND ETF product detail pages keyed by ISIN.

This first stage connects each ETF to its official product-structure record.
It does not infer DC eligibility and does not replace issuer prospectuses.
"""
import argparse
import json
import re
import time
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import requests

MASTER_PATH = Path("data/krx_etf_listing_master.json")
OUTPUT_PATH = Path("data/krx_etf_product_details.json")
KIND_DETAIL_URL = "https://kind.krx.co.kr/disclosure/etfisudetail.do"
USER_AGENT = "Mozilla/5.0 (compatible; JarvisETFResearch/1.0)"


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "tr":
            self.row = []
        elif tag in {"td", "th"} and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"td", "th"} and self.cell is not None:
            value = " ".join(" ".join(self.cell).split())
            self.row.append(unescape(value))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None


def parse_product_detail(html):
    parser = TableParser()
    parser.feed(html or "")
    fields = {}
    for row in parser.rows:
        # KIND's product overview uses alternating label/value cells.
        for index in range(0, len(row) - 1, 2):
            key = row[index].strip()
            value = row[index + 1].strip()
            if key and value:
                fields[key] = value

    description_match = re.search(
        r"기본 정보\s*[:：]?\s*(.*?)\s*투자유의사항",
        html or "",
        flags=re.IGNORECASE | re.DOTALL,
    )
    description = ""
    if description_match:
        description = re.sub(r"<[^>]+>", " ", description_match.group(1))
        description = " ".join(unescape(description).split())

    multiple_text = fields.get("추적배수", "")
    multiple_match = re.search(r"\(\s*(-?\d+(?:\.\d+)?)\s*\)", multiple_text)
    multiple = float(multiple_match.group(1)) if multiple_match else None
    return {
        "name": fields.get("한글명"),
        "english_name": fields.get("영문명"),
        "isin": fields.get("표준코드"),
        "ticker": fields.get("종목코드"),
        "listing_date": fields.get("상장일"),
        "fund_type": fields.get("펀드형태"),
        "underlying_index": fields.get("기초지수명"),
        "tracking_multiple_text": multiple_text or None,
        "tracking_multiple": multiple,
        "issuer": fields.get("자산운용사"),
        "total_fee_pct": fields.get("총보수(%)"),
        "tax_type": fields.get("과세유형"),
        "issuer_homepage": fields.get("홈페이지"),
        "product_description": description or None,
    }


def fetch_product_detail(session, etf, timeout=20):
    isin = str(etf.get("isin") or "").strip().upper()
    ticker = str(etf.get("ticker") or "").strip().upper()
    if not isin or not ticker:
        raise RuntimeError("KRX ETF master record is missing ISIN or ticker")
    url = f"{KIND_DETAIL_URL}?isuCd={isin}&menuIndex=0&method=searchEftIsuDetail"
    response = session.get(
        url,
        headers={"User-Agent": USER_AGENT, "Referer": "https://kind.krx.co.kr/"},
        timeout=timeout,
    )
    response.raise_for_status()
    detail = parse_product_detail(response.text)
    if detail["isin"] != isin or detail["ticker"] != ticker:
        raise RuntimeError(
            f"KRX KIND identity mismatch for {ticker}/{isin}: "
            f"returned {detail['ticker']}/{detail['isin']}"
        )
    if not detail["name"] or not detail["fund_type"] or not detail["underlying_index"]:
        raise RuntimeError(f"KRX KIND product detail is incomplete for {ticker}")
    detail["source"] = "KRX KIND ETF 상품 상세"
    detail["source_url"] = url
    detail["source_checked_at"] = datetime.now(timezone.utc).isoformat()
    detail["source_status"] = "live_verified"
    return detail


def load_master(path=MASTER_PATH):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    records = payload.get("etfs")
    if not isinstance(records, list) or not records:
        raise RuntimeError("KRX ETF listing master has no ETF records")
    return records


def build_payload(records, master_count, collected_at=None):
    verified = [item for item in records if item.get("source_status") == "live_verified"]
    return {
        "schema_version": 1,
        "collected_at": collected_at or datetime.now(timezone.utc).isoformat(),
        "source": "KRX KIND ETF 상품 상세",
        "scope": "verified_subset" if len(verified) < master_count else "full_current_krx_etf_population",
        "master_count": master_count,
        "verified_count": len(verified),
        "unverified_count": master_count - len(verified),
        "records": records,
        "note": "상품 상세 연결·구조자료이며 DC 적격성 판정이나 운용사 투자설명서 연결을 의미하지 않음.",
    }


def write_payload(payload, path=OUTPUT_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers", default="", help="Comma-separated tickers for a bounded verification run")
    parser.add_argument("--limit", type=int, default=0, help="Maximum records to collect; 0 means all")
    parser.add_argument("--delay", type=float, default=0.15, help="Delay between KRX KIND requests")
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()

    master = load_master()
    selected = {x.strip().upper() for x in args.tickers.split(",") if x.strip()}
    targets = [item for item in master if not selected or str(item.get("ticker") or "").upper() in selected]
    if selected and {str(item.get("ticker") or "").upper() for item in targets} != selected:
        raise RuntimeError("Requested ticker not found in KRX ETF listing master")
    if args.limit > 0:
        targets = targets[:args.limit]

    session = requests.Session()
    results = []
    errors = []
    for index, item in enumerate(targets):
        ticker = str(item.get("ticker") or "")
        try:
            results.append(fetch_product_detail(session, item))
        except Exception as exc:
            errors.append({
                "ticker": ticker,
                "isin": item.get("isin"),
                "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            })
        if index + 1 < len(targets) and args.delay > 0:
            time.sleep(args.delay)

    payload = build_payload(results, len(master))
    payload["requested_count"] = len(targets)
    payload["error_count"] = len(errors)
    payload["errors"] = errors[:50]
    write_payload(payload, args.output)
    print(json.dumps({
        "master_count": len(master),
        "requested_count": len(targets),
        "verified_count": len(results),
        "error_count": len(errors),
        "output": args.output,
        "sample": results[:3],
        "errors": errors[:5],
    }, ensure_ascii=False, indent=2))
    return 0 if results and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
