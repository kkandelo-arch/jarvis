"""Live discovery smoke test for OpenDART fund prospectus disclosures."""
from datetime import datetime
import io
import json
from zoneinfo import ZoneInfo
import os
import re
import sys
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

import requests

DART_BASE = "https://opendart.fss.or.kr/api"
CORP_CODE_URL = f"{DART_BASE}/corpCode.xml"
LIST_URL = f"{DART_BASE}/list.json"
DOCUMENT_URL = f"{DART_BASE}/document.xml"
DART_VIEWER_URL = "https://dart.fss.or.kr/report/viewer.do"
DART_MAIN_URL = "https://dart.fss.or.kr/dsaf001/main.do"
MAX_DOCUMENT_CHECKS = 10
SAMPLE_ISSUER = "삼성자산운용"
SAMPLE_ETF_NAME = "KODEX 200"
SAMPLE_TICKER = "069500"
START_DATE = "20250101"
MAX_PAGES_PER_DETAIL_TYPE = 8


def normalize_name(value):
    value = str(value or "").upper()
    value = value.replace("(주)", "").replace("㈜", "").replace("주식회사", "")
    return re.sub(r"[^0-9A-Z가-힣]", "", value)


def fetch_corp_codes(api_key, timeout=30):
    response = requests.get(CORP_CODE_URL, params={"crtfc_key": api_key}, timeout=timeout)
    response.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        xml_name = next(name for name in archive.namelist() if name.lower().endswith(".xml"))
        root = ET.fromstring(archive.read(xml_name))
    return [
        {
            "corp_code": node.findtext("corp_code", "").strip(),
            "corp_name": node.findtext("corp_name", "").strip(),
            "stock_code": node.findtext("stock_code", "").strip(),
        }
        for node in root.findall("list")
    ]


def find_issuer(corp_codes, issuer_name):
    target = normalize_name(issuer_name)
    # DART corpCode.xml is the legal-entity identity source. Do not accept
    # substring matches: an asset manager can have similarly named affiliates.
    matches = [item for item in corp_codes if normalize_name(item["corp_name"]) == target]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise RuntimeError(
            f"Could not uniquely map issuer '{issuer_name}' to DART corp_code; "
            "no exact normalized legal-entity name match"
        )
    raise RuntimeError(
        f"Multiple DART corp_code matches for issuer '{issuer_name}'; "
        f"candidate_count={len(matches)}"
    )


def fetch_fund_disclosures(api_key, corp_code, detail_type, timeout=20, max_pages=MAX_PAGES_PER_DETAIL_TYPE):
    params = {
        "crtfc_key": api_key,
        "corp_code": corp_code,
        "bgn_de": START_DATE,
        "end_de": datetime.now(ZoneInfo("Asia/Seoul")).date().strftime("%Y%m%d"),
        "last_reprt_at": "Y",
        "pblntf_ty": "G",
        "pblntf_detail_ty": detail_type,
        "sort": "date",
        "sort_mth": "desc",
        "page_no": 1,
        "page_count": 100,
    }
    all_rows = []
    truncated = False
    while True:
        response = requests.get(LIST_URL, params=params, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
        status = str(payload.get("status") or "")
        if status == "013":
            break
        if status != "000":
            raise RuntimeError(
                f"OpenDART list API failed: status={status}, message={payload.get('message', '')}"
            )
        all_rows.extend(payload.get("list") or [])
        total_pages = int(payload.get("total_page") or 1)
        if params["page_no"] >= total_pages:
            break
        if params["page_no"] >= max_pages:
            truncated = True
            break
        params["page_no"] += 1
    return all_rows, truncated


def fetch_document_text(api_key, receipt_no, timeout=30):
    """Download one DART original filing and return searchable XML text."""
    response = requests.get(
        DOCUMENT_URL,
        params={"crtfc_key": api_key, "rcept_no": receipt_no},
        timeout=timeout,
    )
    response.raise_for_status()
    content = response.content
    if not zipfile.is_zipfile(io.BytesIO(content)):
        # OpenDART returns an XML status/message payload for unavailable or
        # rejected filings; surface that API response instead of a vague
        # BadZipFile exception.
        try:
            root = ET.fromstring(content)
            status = root.findtext("status", "").strip()
            message = root.findtext("message", "").strip()
            if status or message:
                raise RuntimeError(
                    f"OpenDART document API rejected receipt {receipt_no}: "
                    f"status={status or 'unknown'}, message={message or 'no message'}"
                )
        except ET.ParseError:
            pass
        preview = content[:160].decode("utf-8", errors="replace").replace("\\n", " ")
        raise RuntimeError(
            f"OpenDART document API did not return a ZIP archive for {receipt_no}; "
            f"content_type={response.headers.get('Content-Type', '')}, body={preview!r}"
        )
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        chunks = []
        for name in archive.namelist():
            if name.lower().endswith((".xml", ".txt", ".html", ".htm")):
                raw = archive.read(name)
                try:
                    chunks.append(raw.decode("utf-8"))
                except UnicodeDecodeError:
                    chunks.append(raw.decode("cp949", errors="replace"))
    if not chunks:
        raise RuntimeError(f"DART original document archive has no readable text: {receipt_no}")
    return "\n".join(chunks)


def extract_viewer_requests(main_html, receipt_no):
    """Extract DART's own viewer parameters from the filing landing page."""
    pattern = re.compile(
        r"viewDoc\s*\(\s*['\"]([^'\"]+)['\"]\s*,\s*"
        r"['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]\s*,\s*"
        r"['\"]([^'\"]*)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*,\s*"
        r"['\"]([^'\"]+)['\"]\s*(?:,\s*['\"]([^'\"]*)['\"]\s*)?\)"
    )
    found = []
    for match in pattern.finditer(main_html or ""):
        rcp_no, dcm_no, ele_id, offset, length, dtd, toc_no = match.groups()
        if rcp_no == receipt_no:
            found.append({"rcpNo": rcp_no, "dcmNo": dcm_no, "eleId": ele_id,
                          "offset": offset, "length": length, "dtd": dtd,
                          "tocNo": toc_no or ""})
    return found


def summarize_viewer_landing(main_html):
    """Return bounded, structured diagnostics for the public DART landing HTML."""
    html = main_html or ""
    diagnostics = {"html_length": len(html)}
    tokens = ("viewDoc", "viewer.do", "rcpNo", "dcmNo", "iframe", "report/viewer")
    for token in tokens:
        diagnostics[f"{token}_count"] = len(re.findall(re.escape(token), html, re.IGNORECASE))

    # Keep bounded call/markup context in the artifact rather than a truncated error.
    snippets = []
    for token in ("viewDoc", "viewer.do", "iframe"):
        positions = [m.start() for m in re.finditer(re.escape(token), html, re.IGNORECASE)]
        for position in positions[:12]:
            snippet_start = max(0, position - 500)
            snippet_end = min(len(html), position + len(token) + 700)
            snippets.append({"token": token, "position": position,
                             "text": re.sub(r"\s+", " ", html[snippet_start:snippet_end])})
    diagnostics["snippets"] = snippets

    iframe_sources = re.findall(
        r"""<iframe\b[^>]*?\bsrc\s*=\s*[\'"]([^\'"]+)[\'"]""",
        html, re.IGNORECASE,
    )
    diagnostics["iframe_sources"] = iframe_sources[:20]
    viewer_urls = re.findall(
        r"""(?:src|href)\s*=\s*[\'"]([^\'"]*viewer\.do[^\'"]*)[\'"]""",
        html, re.IGNORECASE,
    )
    diagnostics["viewer_urls"] = viewer_urls[:20]
    return diagnostics

def fetch_dart_viewer_text(receipt_no, timeout=30):
    """Fallback to the public DART filing viewer when document.xml has no archive."""
    landing = requests.get(DART_MAIN_URL, params={"rcpNo": receipt_no}, timeout=timeout)
    landing.raise_for_status()
    viewer_requests = extract_viewer_requests(landing.text, receipt_no)
    if not viewer_requests:
        diagnostics = summarize_viewer_landing(landing.text)
        raise RuntimeError(
            f"DART viewer landing page has no extractable viewDoc parameters for {receipt_no}; "
            f"html_length={diagnostics['html_length']}; "
            f"viewDoc_count={diagnostics['viewDoc_count']}; "
            f"iframe_sources={len(diagnostics['iframe_sources'])}; "
            f"viewer_urls={len(diagnostics['viewer_urls'])}"
        )
    chunks = []
    for params in viewer_requests:
        response = requests.get(DART_VIEWER_URL, params=params, timeout=timeout)
        response.raise_for_status()
        if response.text.strip():
            chunks.append(response.text)
    if not chunks:
        raise RuntimeError(f"DART viewer returned no document body for {receipt_no}")
    return "\n".join(chunks)

def document_matches_sample(document_text, ticker=SAMPLE_TICKER, fund_name=SAMPLE_ETF_NAME):
    """Require the actual filing body, not just its generic report title, to identify the ETF."""
    normalized_document = normalize_name(document_text)
    name_match = normalize_name(fund_name) in normalized_document
    ticker_match = bool(re.search(rf"(?<![0-9]){re.escape(ticker)}(?![0-9])", document_text))
    return name_match or ticker_match


def write_report(report):
    output_path = os.environ.get("DART_REPORT_PATH", "").strip()
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

def main():
    api_key = os.environ.get("DART_API_KEY", "")
    if not api_key:
        print("::error::DART_API_KEY secret is missing.")
        return 1
    report = {
        "issuer": SAMPLE_ISSUER,
        "sample_etf": SAMPLE_ETF_NAME,
        "ticker": SAMPLE_TICKER,
        "period_start": START_DATE,
    }
    try:
        corp_codes = fetch_corp_codes(api_key)
        issuer = find_issuer(corp_codes, SAMPLE_ISSUER)
        report["issuer_corp_code"] = issuer["corp_code"]
        rows = []
        for detail_type in ("G001", "G002"):
            found, truncated = fetch_fund_disclosures(api_key, issuer["corp_code"], detail_type)
            report[f"{detail_type}_count"] = len(found)
            report[f"{detail_type}_search_truncated"] = truncated
            rows.extend({**row, "detail_type": detail_type} for row in found)
        candidates = sorted(rows, key=lambda row: str(row.get("rcept_dt") or ""), reverse=True)[:MAX_DOCUMENT_CHECKS]
        verified_documents = []
        document_errors = []
        viewer_diagnostics = []
        for row in candidates:
            receipt_no = str(row.get("rcept_no") or "").strip()
            if not receipt_no:
                continue
            try:
                try:
                    body = fetch_document_text(api_key, receipt_no, timeout=10)
                    retrieval_method = "opendart_document_api"
                except RuntimeError as api_error:
                    if "status=014" not in str(api_error):
                        raise
                    body = fetch_dart_viewer_text(receipt_no, timeout=10)
                    retrieval_method = "dart_public_viewer_fallback"
                if document_matches_sample(body):
                    verified_documents.append({
                        "report_nm": row.get("report_nm"),
                        "rcept_no": receipt_no,
                        "rcept_dt": row.get("rcept_dt"),
                        "corp_name": row.get("corp_name"),
                        "flr_nm": row.get("flr_nm"),
                        "detail_type": row.get("detail_type"),
                        "document_url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt_no}",
                        "identity_match": "fund_name_or_ticker_in_original_document",
                        "retrieval_method": retrieval_method,
                    })
            except Exception as exc:
                error_text = f"{type(exc).__name__}: {str(exc)[:300]}"
                document_errors.append({"rcept_no": receipt_no, "error": error_text})
                if "DART viewer landing page has no extractable viewDoc parameters" in str(exc):
                    try:
                        landing = requests.get(DART_MAIN_URL, params={"rcpNo": receipt_no}, timeout=10)
                        landing.raise_for_status()
                        viewer_diagnostics.append({
                            "rcept_no": receipt_no,
                            **summarize_viewer_landing(landing.text),
                        })
                    except Exception as diagnostic_error:
                        viewer_diagnostics.append({
                            "rcept_no": receipt_no,
                            "diagnostic_error": f"{type(diagnostic_error).__name__}: {str(diagnostic_error)[:200]}",
                        })
        report["document_candidates_checked"] = len(candidates)
        report["document_identity_match_count"] = len(verified_documents)
        report["document_check_errors"] = document_errors[:10]
        report["viewer_diagnostics"] = viewer_diagnostics[:5]
        report["sample_matches"] = verified_documents[:10]
        report["result"] = "document_matched" if verified_documents else "no_document_identity_match"
        write_report(report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not verified_documents:
            print("::warning::No original DART document identified KODEX 200 by fund name or ticker; use issuer official product documents as primary evidence.")
        else:
            print("::notice::At least one DART original document identifies the sample ETF by fund name or ticker.")
        return 0
    except Exception as exc:
        report["result"] = "failed"
        report["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
        write_report(report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    sys.exit(main())
