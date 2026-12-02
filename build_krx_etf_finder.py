"""Collect the current ETF code/name list from the official KRX ETF Finder.

This is an independent cross-check for MDCSTAT04601. The default finder
request excludes delisted instruments; historical delisting retrieval is a
separate, not-yet-verified operation.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import requests

KRX_FINDER_URL = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
KRX_FINDER_PAGE = "https://data.krx.co.kr/comm/finder/finder_dataetfisu.jsp"
KRX_FINDER_BLD = "dbms/comm/finder/finder_dataetfisu"
OUTPUT_PATH = Path("data/krx_etf_finder_current.json")
CODE_PATTERN = re.compile(r"^[A-Z0-9]{6}$")


def parse_krx_etf_finder_payload(payload):
    if not isinstance(payload, dict):
        raise RuntimeError("KRX ETF Finder response is not a JSON object")
    rows = payload.get("block1")
    if not isinstance(rows, list) or not rows:
        message = payload.get("message") or payload.get("msg") or payload.get("error") or str(payload)[:300]
        raise RuntimeError(f"KRX ETF Finder response has no non-empty block1 list: {message}")

    records = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticker = str(row.get("short_code") or row.get("shortCode") or "").strip().upper()
        isin = str(row.get("full_code") or row.get("fullCode") or "").strip().upper()
        name = str(row.get("codeName") or row.get("name") or "").strip()
        delisted_at = str(row.get("dellistDd") or row.get("delistDate") or "").strip() or None
        if delisted_at:
            continue
        if not CODE_PATTERN.fullmatch(ticker) or not isin or not name:
            continue
        record = {
            "ticker": ticker,
            "isin": isin,
            "name": name,
            "listing_status": "listed",
        }
        existing = records.get(ticker)
        if existing and existing["isin"] != isin:
            raise RuntimeError(f"KRX ETF Finder returned conflicting ISINs for ticker {ticker}")
        records[ticker] = record

    if not records:
        raise RuntimeError("KRX ETF Finder returned no valid current ETF instruments")
    return sorted(records.values(), key=lambda item: item["ticker"])


def fetch_krx_etf_finder(session=None, timeout=30):
    client = session or requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Origin": "https://data.krx.co.kr",
        "Referer": KRX_FINDER_PAGE,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/javascript, */*; q=0.01",
    }
    # The Finder is an independent public lookup source; establish its own
    # session rather than reusing the basic-info page's session/cookies.
    bootstrap = client.get(KRX_FINDER_PAGE, headers={
        "User-Agent": headers["User-Agent"],
        "Referer": "https://data.krx.co.kr/",
    }, timeout=timeout)
    bootstrap.raise_for_status()
    response = client.post(
        KRX_FINDER_URL,
        data={
            "bld": KRX_FINDER_BLD,
            "locale": "ko_KR",
            "delListIn": "",
            "searchText": "",
        },
        headers=headers,
        timeout=timeout,
    )
    if response.status_code == 400 and "LOGOUT" in response.text.upper():
        raise RuntimeError("KRX ETF Finder rejected the request with HTTP 400 LOGOUT")
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("KRX ETF Finder returned non-JSON content") from exc
    return parse_krx_etf_finder_payload(payload)


def build_payload(records, collected_at=None):
    return {
        "collected_at": collected_at or datetime.now(timezone.utc).isoformat(),
        "source": "KRX ETF Finder (현행 상장 ETF, 상장폐지 제외)",
        "source_url": KRX_FINDER_PAGE,
        "request_endpoint": KRX_FINDER_URL,
        "request_bld": KRX_FINDER_BLD,
        "request_delListIn": "",
        "coverage_scope": "current_krx_etf_finder_listed_only",
        "count": len(records),
        "count_semantics": "Current ETF Finder rows without a delisting date; independent cross-check, not the legal DC-eligible count",
        "delisted_history_included": False,
        "etfs": records,
    }


def main():
    records = fetch_krx_etf_finder()
    payload = build_payload(records)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = OUTPUT_PATH.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(OUTPUT_PATH)
    print(f"[완료] KRX ETF Finder 현행목록 {len(records)}개 수집")
    print(f"[저장] {OUTPUT_PATH} (상장폐지 이력은 미포함)")


if __name__ == "__main__":
    main()
