#!/usr/bin/env python3
"""Index official issuer ETF documents without downloading or storing bulk PDFs.

The first adapter targets NH-Amundi's public HANARO ETF document library. A document
is accepted only when the library entry's ticker and normalized product name match
the KRX product master. This is a source index, not a legal eligibility decision.
"""
import argparse
import json
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

MASTER_PATH = Path("data/krx_etf_listing_master.json")
DETAILS_PATH = Path("data/krx_etf_product_details.json")
OUTPUT_PATH = Path("data/issuer_etf_documents.json")
HANARO_LIBRARY_URL = "https://www.hanaroetf.com/fund/etf-data-board"
HANARO_ISSUER_NAMES = {"엔에이치아문디자산운용(주)", "NH-Amundi자산운용(주)"}


def norm_text(value):
    return " ".join(str(value or "").split())


def norm_identity(value):
    return "".join(ch.casefold() for ch in str(value or "") if ch.isalnum())


class HanaroLibraryParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.products = []
        self.current = None
        self.heading_depth = 0
        self.link = None

    def _finish_product(self):
        if self.current:
            self.current["heading"] = norm_text(" ".join(self.current["heading_parts"]))
            self.current["text"] = norm_text(" ".join(self.current["text_parts"]))
            self.current.pop("heading_parts", None)
            self.current.pop("text_parts", None)
            self.products.append(self.current)
            self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() in {"h3", "h4"}:
            self._finish_product()
            self.current = {"heading_parts": [], "text_parts": [], "links": []}
            self.heading_depth = 1
        elif self.current and tag.lower() == "a":
            self.link = {"href": attrs.get("href"), "text_parts": []}

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "a" and self.link:
            self.link["text"] = norm_text(" ".join(self.link.pop("text_parts")))
            if self.current and self.link.get("href"):
                self.current["links"].append(self.link)
            self.link = None
        elif tag in {"h3", "h4"}:
            self.heading_depth = 0

    def handle_data(self, data):
        if self.current:
            self.current["text_parts"].append(data)
            if self.heading_depth:
                self.current["heading_parts"].append(data)
        if self.link:
            self.link["text_parts"].append(data)

    def close(self):
        super().close()
        self._finish_product()


def parse_hanaro_library(html, product_by_ticker, checked_at=None):
    parser = HanaroLibraryParser()
    parser.feed(html or "")
    parser.close()
    checked = checked_at or datetime.now(timezone.utc).isoformat()
    results = []
    seen = set()
    errors = []
    for block in parser.products:
        match = re.search(r"종목코드\s*[:：]\s*([A-Za-z0-9]{6})", block.get("text", ""))
        if not match:
            continue
        ticker = match.group(1).upper()
        if ticker not in product_by_ticker:
            continue
        if ticker in seen:
            errors.append({"ticker": ticker, "error": "duplicate_ticker_on_issuer_library"})
            continue
        seen.add(ticker)
        expected = product_by_ticker[ticker]
        library_name = block.get("heading", "")
        if norm_identity(library_name) != norm_identity(expected.get("name")):
            errors.append({
                "ticker": ticker,
                "error": "product_name_mismatch",
                "library_name": library_name,
                "krx_name": expected.get("name"),
            })
            continue

        docs = []
        for index, link in enumerate(block.get("links", [])):
            label = norm_text(link.get("text"))
            if "간이투자설명서" in label:
                doc_type = "simplified_prospectus"
            elif "투자설명서" in label:
                doc_type = "prospectus"
            elif "집합투자규약" in label or "신탁계약" in label:
                doc_type = "trust_agreement"
            else:
                continue
            url = urljoin(HANARO_LIBRARY_URL, link.get("href") or "")
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.netloc.lower() not in {"www.hanaroetf.com", "hanaroetf.com"}:
                errors.append({"ticker": ticker, "error": "non_official_document_domain", "url": url})
                continue
            docs.append({
                "document_type": doc_type,
                "url": url,
                "label": label,
                "source_page": HANARO_LIBRARY_URL,
                "source_checked_at": checked,
            })

        unique = {}
        for doc in docs:
            unique.setdefault(doc["document_type"], doc)
        required = {"trust_agreement", "prospectus", "simplified_prospectus"}
        missing = sorted(required - set(unique))
        results.append({
            "ticker": ticker,
            "isin": expected.get("isin"),
            "name": expected.get("name"),
            "issuer": expected.get("issuer"),
            "source": "NH-Amundi HANARO ETF 공식 자료실",
            "source_page": HANARO_LIBRARY_URL,
            "source_checked_at": checked,
            "identity_match": True,
            "documents": [unique[key] for key in sorted(unique)],
            "missing_document_types": missing,
            "source_status": "document_links_verified" if not missing else "partial",
            "document_content_status": "not_fetched",
            "eligibility_status": "review_required",
        })
    return {
        "source": "NH-Amundi HANARO ETF 공식 자료실",
        "source_page": HANARO_LIBRARY_URL,
        "source_checked_at": checked,
        "scope": "issuer_subset",
        "requested_count": len(product_by_ticker),
        "found_count": len(results),
        "error_count": len(errors),
        "records": results,
        "errors": errors,
    }


def load_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_hanaro_targets(master_path, details_path, tickers=None):
    master = load_json(master_path)
    details = load_json(details_path)
    master_rows = master.get("records") or master.get("etfs") or []
    detail_rows = details.get("records") or []
    if (
        not master_rows
        or details.get("scope") != "full_current_krx_etf_population"
        or details.get("master_count") != len(master_rows)
        or details.get("verified_count") != len(master_rows)
        or details.get("unverified_count") != 0
        or details.get("error_count") != 0
        or len(detail_rows) != len(master_rows)
    ):
        raise ValueError("Full, fully verified, error-free KRX product detail population is required")
    master_by_ticker = {str(x.get("ticker") or "").upper(): x for x in master_rows}
    detail_by_ticker = {str(x.get("ticker") or "").upper(): x for x in detail_rows}
    if not all(master_by_ticker) or len(master_by_ticker) != len(master_rows):
        raise ValueError("Missing or duplicate ticker in KRX master")
    if not all(detail_by_ticker) or len(detail_by_ticker) != len(detail_rows):
        raise ValueError("Missing or duplicate ticker in KRX product details")
    if set(master_by_ticker) != set(detail_by_ticker):
        raise ValueError("KRX master and product detail ticker sets differ")
    selected = {str(x).upper() for x in (tickers or [])}
    targets = {}
    for item in detail_rows:
        ticker = str(item.get("ticker") or "").upper()
        if selected and ticker not in selected:
            continue
        if item.get("issuer") not in HANARO_ISSUER_NAMES:
            continue
        master_item = master_by_ticker.get(ticker)
        if not master_item or str(master_item.get("isin") or "").upper() != str(item.get("isin") or "").upper():
            raise ValueError(f"KRX master identity mismatch for {ticker}")
        targets[ticker] = item
    if selected and set(targets) != selected:
        raise ValueError("Requested ticker is not an NH-Amundi ETF in the current KRX population")
    return targets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", default=str(MASTER_PATH))
    parser.add_argument("--details", default=str(DETAILS_PATH))
    parser.add_argument("--tickers", default="", help="Comma-separated NH-Amundi tickers; blank selects all")
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args()
    tickers = [x.strip() for x in args.tickers.split(",") if x.strip()]
    targets = load_hanaro_targets(args.master, args.details, tickers)
    if not targets:
        raise RuntimeError("No NH-Amundi ETF targets found")
    response = requests.get(
        HANARO_LIBRARY_URL,
        headers={"User-Agent": "Mozilla/5.0 Jarvis ETF official-document index"},
        timeout=args.timeout,
    )
    response.raise_for_status()
    result = parse_hanaro_library(response.text, targets)
    result["requested_count"] = len(targets)
    result["issuer"] = "엔에이치아문디자산운용(주)"
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "requested_count": result["requested_count"],
        "found_count": result["found_count"],
        "complete_document_set_count": sum(1 for x in result["records"] if x["source_status"] == "document_links_verified"),
        "error_count": result["error_count"],
        "errors": result["errors"][:10],
        "sample": result["records"][:3],
        "output": str(output),
    }, ensure_ascii=False, indent=2))
    return 0 if result["found_count"] == len(targets) and result["error_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
