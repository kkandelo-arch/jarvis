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


MASTER_PATH = Path("data/krx_etf_listing_master.json")
DETAILS_PATH = Path("data/krx_etf_product_details.json")
OUTPUT_PATH = Path("data/issuer_etf_documents.json")
LIBRARY_URL = "https://www.samsungfund.com/etf/product/library/pdf.do"
PRODUCT_URL_TEMPLATE = "https://www.samsungfund.com/etf/product/view.do?id=2ETF01"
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



class SamsungProductLinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() in {"a", "button"}:
            self.current = {
                "href": attrs.get("href") or attrs.get("data-href") or attrs.get("data-url") or "",
                "title": attrs.get("title", ""),
                "aria": attrs.get("aria-label", ""),
                "onclick": attrs.get("onclick", ""),
                "text": [],
            }

    def handle_data(self, data):
        if self.current is not None:
            self.current["text"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() in {"a", "button"} and self.current is not None:
            item = self.current
            item["text"] = norm_text(" ".join(item["text"]))
            self.links.append(item)
            self.current = None


def parse_samsung_product_page(html, products, checked_at=None):
    checked = checked_at or datetime.now(timezone.utc).isoformat()
    page_text = norm_text(re.sub(r"<[^>]+>", " ", html or ""))
    records, errors = [], []
    for ticker, product in products.items():
        if norm_identity(product.get("name")) not in norm_identity(page_text) or ticker not in page_text:
            errors.append({"ticker": ticker, "error": "product_page_identity_not_verified"})
            continue
        parser = SamsungProductLinkParser()
        parser.feed(html or "")
        docs = []
        for link in parser.links:
            doc_type = classify_document(link.get("text"), link.get("title"), link.get("aria"))
            if not doc_type:
                continue
            href = link.get("href", "")
            if not href or href.lower().startswith(("javascript:", "#")):
                match = re.search(r"""['"]([^'"]+\.pdf(?:\?[^'"]*)?)['"]""", link.get("onclick", ""), flags=re.I)
                href = match.group(1) if match else href
            url = urljoin(PRODUCT_URL_TEMPLATE, href)
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.netloc.lower() not in {"www.samsungfund.com", "samsungfund.com"}:
                errors.append({"ticker": ticker, "error": "non_official_document_domain", "url": url})
                continue
            docs.append({
                "document_type": doc_type, "url": url,
                "label": link.get("text") or link.get("title") or link.get("aria"),
                "source_page": PRODUCT_URL_TEMPLATE, "source_checked_at": checked,
            })
        unique = {}
        for doc in docs:
            unique.setdefault(doc["document_type"], doc)
        required = {"trust_agreement", "prospectus", "simplified_prospectus"}
        missing = sorted(required - set(unique))
        records.append({
            "ticker": ticker, "isin": product.get("isin"), "name": product.get("name"),
            "issuer": product.get("issuer"), "source": "삼성자산운용 KODEX ETF 공식 상품페이지",
            "source_page": PRODUCT_URL_TEMPLATE, "source_checked_at": checked,
            "identity_match": True, "documents": [unique[k] for k in sorted(unique)],
            "missing_document_types": missing,
            "source_status": "document_links_verified" if not missing else "partial",
            "document_content_status": "not_fetched", "eligibility_status": "review_required",
        })
    return {
        "source": "삼성자산운용 KODEX ETF 공식 상품페이지",
        "source_page": PRODUCT_URL_TEMPLATE, "source_checked_at": checked,
        "scope": "issuer_subset", "requested_count": len(products),
        "found_count": sum(x["source_status"] == "document_links_verified" for x in records),
        "error_count": len(errors), "records": records, "errors": errors,
    }




def verify_pdf_response(status, headers, body):
    """Validate an official document response without assuming URL suffix means PDF."""
    if status < 200 or status >= 300:
        return {"access_status": "http_error", "http_status": status,
                "pdf_signature_verified": False}
    content = body[:5] if isinstance(body, (bytes, bytearray)) else bytes(body)[:5]
    if content != b"%PDF-":
        return {"access_status": "not_pdf", "http_status": status,
                "content_type": headers.get("content-type", ""),
                "pdf_signature_verified": False}
    return {"access_status": "pdf_access_verified", "http_status": status,
            "content_type": headers.get("content-type", ""),
            "pdf_signature_verified": True}


def fetch_pdf_with_browser_session(request_context, url, referer, timeout_ms=30000):
    response = request_context.get(
        url,
        timeout=timeout_ms,
        headers={
            "Referer": referer,
            "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        },
    )
    try:
        headers = {str(k).lower(): str(v) for k, v in response.headers.items()}
        return verify_pdf_response(response.status, headers, response.body())
    finally:
        response.dispose()



def fetch_pdf_via_browser_navigation(browser_context, url, referer, timeout_ms=30000):
    """Retry an issuer PDF through a real Chromium navigation after API-request denial."""
    page = browser_context.new_page()
    try:
        page.set_extra_http_headers({
            "Referer": referer,
            "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
        })
        response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        if response is None:
            return {"access_status": "no_http_response",
                    "pdf_signature_verified": False}
        headers = {str(k).lower(): str(v) for k, v in response.headers.items()}
        return verify_pdf_response(response.status, headers, response.body())
    finally:
        page.close()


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
        context = browser.new_context(locale="ko-KR")
        page = context.new_page()
        page.goto(PRODUCT_URL_TEMPLATE, wait_until="domcontentloaded", timeout=args.timeout * 1000)
        page.wait_for_timeout(6000)
        product_html = page.content()
        result = parse_samsung_product_page(product_html, targets)
        label_details = {}
        document_labels = {
            "집합투자규약": "trust_agreement",
            "투자설명서": "prospectus",
            "간이투자설명서": "simplified_prospectus",
        }
        verified_docs = []
        for label, doc_type in document_labels.items():
            locator = page.get_by_text(label, exact=True)
            label_details[label] = {"visible_count": locator.count()}
            if locator.count() == 1:
                link_data = locator.first.evaluate("""(el) => {
                    const box = el.closest('.down-box');
                    const anchor = box ? box.querySelector('a[href]') : null;
                    return {href: anchor ? anchor.getAttribute('href') : null,
                            boxText: box ? box.innerText : null};
                }""")
                href = link_data.get("href")
                if href:
                    url = urljoin(PRODUCT_URL_TEMPLATE, href)
                    parsed = urlparse(url)
                    if parsed.scheme == "https" and parsed.netloc.lower() in {"www.samsungfund.com", "samsungfund.com"}:
                        verified_docs.append({
                            "document_type": doc_type, "url": url, "label": label,
                            "source_page": PRODUCT_URL_TEMPLATE,
                            "source_checked_at": result["source_checked_at"],
                        })
                label_details[label]["download_href"] = href
        access_errors = []
        for doc in verified_docs:
            try:
                doc.update(fetch_pdf_with_browser_session(
                    context.request, doc["url"], PRODUCT_URL_TEMPLATE,
                    timeout_ms=args.timeout * 1000,
                ))
                if not doc.get("pdf_signature_verified"):
                    doc["api_request_attempt"] = {
                        "access_status": doc.get("access_status"),
                        "http_status": doc.get("http_status"),
                    }
                    doc.update(fetch_pdf_via_browser_navigation(
                        context, doc["url"], PRODUCT_URL_TEMPLATE,
                        timeout_ms=args.timeout * 1000,
                    ))
                    doc["browser_navigation_attempted"] = True
            except Exception as exc:
                doc.update({"access_status": "request_failed",
                            "pdf_signature_verified": False,
                            "access_error": f"{type(exc).__name__}: {exc}"[:500]})
            if not doc.get("pdf_signature_verified"):
                access_errors.append({
                    "document_type": doc["document_type"], "url": doc["url"],
                    "access_status": doc.get("access_status"),
                    "http_status": doc.get("http_status"),
                    "error": doc.get("access_error"),
                })
        for record in result["records"]:
            record["documents"] = verified_docs
            required = {"trust_agreement", "prospectus", "simplified_prospectus"}
            missing = sorted(required - {x["document_type"] for x in verified_docs})
            record["missing_document_types"] = missing
            record["source_status"] = "document_links_verified" if not missing else "partial"
            record["document_access_status"] = (
                "all_pdf_content_verified"
                if all(x.get("pdf_signature_verified") for x in verified_docs)
                   and not missing
                else "access_blocked_or_unverified"
            )
        result["found_count"] = sum(x["source_status"] == "document_links_verified" for x in result["records"])
        result["error_count"] = 0 if result["found_count"] == len(targets) else 1
        if result["error_count"]:
            result["errors"] = [{"ticker": ",".join(targets), "error": "one_or_more_official_document_links_missing"}]
        result["access_errors"] = access_errors
        result["content_access_error_count"] = len(access_errors)
        result.setdefault("diagnostics", {}).update({
            "browser_session_cookie_count": len(context.cookies()),
            "rendered_page_url": page.url,
            "rendered_page_title": page.title(),
            "html_length": len(product_html),
            "document_labels": label_details,
        })
        context.close()
        browser.close()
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
        "error_count": result["error_count"],
        "content_access_error_count": result.get("content_access_error_count", 0),
        "errors": result["errors"],
        "access_errors": result.get("access_errors", []),
        "diagnostics": result.get("diagnostics"),
        "sample": result["records"][:2], "output": str(output),
    }, ensure_ascii=False, indent=2))
    return 0 if (
        result["found_count"] == len(targets)
        and result["error_count"] == 0
        and result.get("content_access_error_count", 0) == 0
        and all(x["source_status"] == "document_links_verified"
                and x.get("document_access_status") == "all_pdf_content_verified"
                for x in result["records"])
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
