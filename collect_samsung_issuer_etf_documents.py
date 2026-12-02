#!/usr/bin/env python3
"""Index official Samsung Asset Management (KODEX) ETF fund-document links.

Only accepts rows whose exact KRX product name and ticker (when present) identify
the target ETF. This indexes public links; it does not download PDFs or determine
DC legal eligibility.
"""
import argparse
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

MASTER_PATH = Path("data/krx_etf_listing_master.json")
DETAILS_PATH = Path("data/krx_etf_product_details.json")
OUTPUT_PATH = Path("data/issuer_etf_documents.json")
LIBRARY_URL = "https://www.samsungfund.com/etf/product/library/pdf.do"
ISSUER_NAMES = {"삼성자산운용(주)", "삼성자산운용"}


def norm_text(value):
    return " ".join(str(value or "").split())


def norm_identity(value):
    return "".join(ch.casefold() for ch in str(value or "") if ch.isalnum())


def classify_document(*values):
    text = norm_text(" ".join(str(x or "") for x in values))
    if "간이투자설명서" in text or "간이 투자설명서" in text:
        return "simplified_prospectus"
    if "집합투자규약" in text or "신탁계약" in text:
        return "trust_agreement"
    if "투자설명서" in text:
        return "prospectus"
    return None


class SamsungLibraryParser(HTMLParser):
    """Collect table rows, retaining each link's cell index and accessible labels."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None
        self.link = None
        self.headers = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        tag = tag.lower()
        if tag == "tr":
            self.row = {"cells": [], "links": []}
        elif tag in {"th", "td"} and self.row is not None:
            self.cell = {"tag": tag, "text": [], "attrs": attrs}
        elif tag == "a" and self.row is not None:
            self.link = {"href": attrs.get("href"), "title": attrs.get("title", ""),
                         "aria": attrs.get("aria-label", ""), "text": []}

    def handle_data(self, data):
        if self.cell is not None:
            self.cell["text"].append(data)
        if self.link is not None:
            self.link["text"].append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "a" and self.link is not None:
            link = self.link
            link["text"] = norm_text(" ".join(link["text"]))
            if self.row is not None:
                link["cell_index"] = len(self.row["cells"])
                self.row["links"].append(link)
            self.link = None
        elif tag in {"th", "td"} and self.cell is not None:
            self.cell["text"] = norm_text(" ".join(self.cell["text"]))
            if self.row is not None:
                self.row["cells"].append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row["cells"]:
                self.rows.append(self.row)
            self.row = None

    def close(self):
        super().close()
        if self.row is not None and self.row["cells"]:
            self.rows.append(self.row)
            self.row = None
        # Build per-column document labels from header rows.
        for row in self.rows:
            if row["cells"] and all(c["tag"] == "th" for c in row["cells"]):
                for i, cell in enumerate(row["cells"]):
                    doc_type = classify_document(cell["text"])
                    if doc_type:
                        self.headers[i] = doc_type


def parse_samsung_library(html, products, checked_at=None):
    parser = SamsungLibraryParser()
    parser.feed(html or "")
    parser.close()
    checked = checked_at or datetime.now(timezone.utc).isoformat()
    records, errors = [], []
    seen = set()
    for row in parser.rows:
        row_text = norm_text(" ".join(c["text"] for c in row["cells"]))
        # Product name is an exact normalized KRX match. If a ticker is printed
        # in the row, it must agree with the selected KRX ticker.
        for ticker, product in products.items():
            name = product.get("name", "")
            if norm_identity(name) not in norm_identity(row_text):
                continue
            code_match = re.search(r"(?<![A-Za-z0-9])([0-9A-Za-z]{6})(?![A-Za-z0-9])", row_text)
            if code_match and code_match.group(1).upper() != ticker.upper():
                continue
            if ticker in seen:
                errors.append({"ticker": ticker, "error": "duplicate_ticker_on_issuer_library"})
                continue
            seen.add(ticker)
            docs = []
            for link in row["links"]:
                doc_type = classify_document(link.get("text"), link.get("title"), link.get("aria"))
                if not doc_type:
                    doc_type = parser.headers.get(link.get("cell_index"))
                if not doc_type:
                    continue
                url = urljoin(LIBRARY_URL, link.get("href") or "")
                parsed = urlparse(url)
                if parsed.scheme != "https" or parsed.netloc.lower() not in {"www.samsungfund.com", "samsungfund.com"}:
                    errors.append({"ticker": ticker, "error": "non_official_document_domain", "url": url})
                    continue
                docs.append({
                    "document_type": doc_type, "url": url,
                    "label": link.get("text") or link.get("title") or link.get("aria"),
                    "source_page": LIBRARY_URL, "source_checked_at": checked,
                })
            unique = {}
            for doc in docs:
                unique.setdefault(doc["document_type"], doc)
            required = {"trust_agreement", "prospectus", "simplified_prospectus"}
            missing = sorted(required - set(unique))
            records.append({
                "ticker": ticker, "isin": product.get("isin"), "name": name,
                "issuer": product.get("issuer"), "source": "삼성자산운용 KODEX ETF 공식 문서 자료실",
                "source_page": LIBRARY_URL, "source_checked_at": checked,
                "identity_match": True, "documents": [unique[k] for k in sorted(unique)],
                "missing_document_types": missing,
                "source_status": "document_links_verified" if not missing else "partial",
                "document_content_status": "not_fetched", "eligibility_status": "review_required",
            })
    if not records:
        errors.append({"ticker": ",".join(products), "error": "target_product_row_not_found"})
    return {
        "source": "삼성자산운용 KODEX ETF 공식 문서 자료실",
        "source_page": LIBRARY_URL, "source_checked_at": checked,
        "scope": "issuer_subset", "requested_count": len(products),
        "found_count": len(records), "error_count": len(errors),
        "records": records, "errors": errors,
    }


def load_targets(master_path, details_path, tickers):
    master = json.loads(Path(master_path).read_text(encoding="utf-8"))
    details = json.loads(Path(details_path).read_text(encoding="utf-8"))
    master_rows = master.get("etfs") or master.get("records") or []
    rows = details.get("records") or []
    if (not master_rows or details.get("scope") != "full_current_krx_etf_population"
        or details.get("master_count") != len(master_rows)
        or details.get("verified_count") != len(master_rows)
        or details.get("unverified_count") != 0 or details.get("error_count") != 0
        or len(rows) != len(master_rows)):
        raise ValueError("Full, fully verified, error-free KRX product population is required")
    master_by = {str(x.get("ticker") or "").upper(): x for x in master_rows}
    detail_by = {str(x.get("ticker") or "").upper(): x for x in rows}
    if not all(master_by) or len(master_by) != len(master_rows) or set(master_by) != set(detail_by):
        raise ValueError("KRX master and product detail ticker sets differ or contain duplicates")
    targets = {}
    for ticker in tickers:
        ticker = ticker.upper()
        product = detail_by.get(ticker)
        master_item = master_by.get(ticker)
        if not product or product.get("issuer") not in ISSUER_NAMES:
            raise ValueError(f"Requested ticker is not a Samsung ETF in current KRX population: {ticker}")
        if not master_item or str(master_item.get("isin") or "").upper() != str(product.get("isin") or "").upper():
            raise ValueError(f"KRX master identity mismatch for {ticker}")
        targets[ticker] = product
    return targets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default="069500")
    ap.add_argument("--master", default=str(MASTER_PATH))
    ap.add_argument("--details", default=str(DETAILS_PATH))
    ap.add_argument("--output", default=str(OUTPUT_PATH))
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args()
    tickers = [x.strip().upper() for x in args.tickers.split(",") if x.strip()]
    targets = load_targets(args.master, args.details, tickers)
    # The official library is client-rendered. Use a real browser DOM after its
    # JavaScript requests complete; plain requests only returns the empty shell.
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is required for the JavaScript-rendered Samsung ETF library") from exc
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(locale="ko-KR")
        page.goto(LIBRARY_URL, wait_until="domcontentloaded", timeout=args.timeout * 1000)
        page.wait_for_timeout(5000)
        page.wait_for_load_state("networkidle", timeout=args.timeout * 1000)
        rendered_html = page.content()
        browser.close()
    result = parse_samsung_library(rendered_html, targets)
    if result["found_count"] == 0:
        html = rendered_html
        for needle in ("KODEX 200", "069500", "집합투자규약", "투자설명서"):
            pos = html.casefold().find(needle.casefold())
            if pos >= 0:
                result.setdefault("diagnostics", {})[needle] = norm_text(html[max(0, pos - 300):pos + 900])
        scripts = re.findall(r'<script[^>]+src=["\\\']([^"\\\']+)', html, flags=re.I)
        product_script = next((x for x in scripts if "product.js" in x), None)
        script_text = ""
        if product_script:
            js_response = requests.get(urljoin(LIBRARY_URL, product_script), headers={"User-Agent": "Mozilla/5.0 Jarvis ETF official-document index"}, timeout=args.timeout)
            js_response.raise_for_status()
            script_text = js_response.text
        mobile_response = requests.get("https://m.samsungfund.com/etf/product/view.do?id=2ETF01", headers={"User-Agent": "Mozilla/5.0 Jarvis ETF official-document index"}, timeout=args.timeout)
        mobile_response.raise_for_status()
        mobile_html = mobile_response.text
        result.setdefault("diagnostics", {})["mobile_product_page"] = {
            "html_length": len(mobile_html),
            "ticker_present": "069500" in mobile_html,
            "name_present": "KODEX 200" in mobile_html,
            "pdf_hrefs": re.findall(r'href=["\\\']([^"\\\']+\\.pdf[^"\\\']*)', mobile_html, flags=re.I)[:30],
            "document_label_positions": {term: mobile_html.find(term) for term in ("집합투자규약", "투자설명서", "간이투자설명서")},
            "anchor_snippets": [norm_text(x)[:500] for x in re.findall(r'<a[^>]*>.*?</a>', mobile_html, flags=re.I | re.S) if any(k in x for k in ("집합투자규약", "투자설명서", "간이투자설명서"))][:20],
        }
        result.setdefault("diagnostics", {}).update({
            "html_length": len(html),
            "table_count": html.lower().count("<table"),
            "row_count": html.lower().count("<tr"),
            "anchor_count": html.lower().count("<a "),
            "script_srcs": scripts[:40],
            "product_js_length": len(script_text),
            "product_js_relevant_lines": [norm_text(x)[:1200] for x in script_text.splitlines() if any(k in x.casefold() for k in ("pdf", "library", "document", "etf"))][:80],
            "product_js_endpoint_literals": re.findall(r'["\\\'](/[^"\\\']*(?:api/v1|pdf|download|file|list|search|etf)[^"\\\']*)["\\\']', script_text, flags=re.I)[:200],
            "product_js_contexts": [script_text[max(0, m.start()-500):m.start()+1400] for m in list(re.finditer(r'pdf|집합투자규약|간이투자설명서|투자설명서|document|fileDown|fileDownload', script_text, flags=re.I))[-40:]],
            "form_actions": re.findall(r'<form[^>]+action=["\\\']([^"\\\']+)', html, flags=re.I)[:20],
        })
    # Merge with existing issuer index; keep unrelated verified records.
    output = Path(args.output)
    existing = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
    old = {x.get("ticker"): x for x in existing.get("records", []) if x.get("ticker") not in targets}
    old.update({x["ticker"]: x for x in result["records"]})
    combined = {
        "schema_version": 1, "source": "Official ETF issuer document index",
        "source_checked_at": result["source_checked_at"], "scope": "issuer_subset",
        "requested_count": len(old), "found_count": len(old),
        "error_count": result["error_count"], "records": list(old.values()),
        "errors": result["errors"],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "requested_count": result["requested_count"], "found_count": result["found_count"],
        "complete_document_set_count": sum(x["source_status"] == "document_links_verified" for x in result["records"]),
        "error_count": result["error_count"], "errors": result["errors"],
        "diagnostics": result.get("diagnostics"),
        "sample": result["records"][:2], "output": str(output),
    }, ensure_ascii=False, indent=2))
    return 0 if result["found_count"] == len(targets) and result["error_count"] == 0 and all(x["source_status"] == "document_links_verified" for x in result["records"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
