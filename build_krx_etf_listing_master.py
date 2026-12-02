"""Collect the current full ETF basic-information population from KRX Data Marketplace.

This is a separate reference-data feed from KRX Open API etf_bydd_trd.
The KRX web BLD is the same public query used by the ETF "전종목 기본정보" page.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import requests

KRX_DATA_URL = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
KRX_BLD = "dbms/MDC/STAT/standard/MDCSTAT04601"
KRX_PAGE = "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201020201"
REQUIRED_FIELDS = {"ISU_CD", "ISU_SRT_CD", "ISU_NM", "LIST_DD"}
TICKER_PATTERN = re.compile(r"^[A-Z0-9]{6}$")
ISIN_PATTERN = re.compile(r"^KR[A-Z0-9]{10}$")
OUTPUT_PATH = Path("data/krx_etf_listing_master.json")


def parse_krx_etf_basic_payload(payload):
    """Validate every returned row; never silently drop rows from the master."""
    if not isinstance(payload, dict):
        raise RuntimeError("KRX ETF basic-info response is not a JSON object")
    rows = payload.get("output")
    if rows is None:
        rows = payload.get("OutBlock_1")
    if not isinstance(rows, list) or not rows:
        message = payload.get("message") or payload.get("msg") or payload.get("error") or str(payload)[:300]
        raise RuntimeError(f"KRX ETF basic-info response has no non-empty output list: {message}")

    records = []
    seen_tickers = set()
    seen_isins = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise RuntimeError(f"KRX ETF basic-info row {index} is not an object")
        missing = REQUIRED_FIELDS.difference(row.keys())
        if missing:
            raise RuntimeError(
                f"KRX ETF basic-info row {index} missing required fields: "
                + ", ".join(sorted(missing))
            )

        ticker = str(row.get("ISU_SRT_CD") or "").strip().upper()
        isin = str(row.get("ISU_CD") or "").strip().upper()
        name = str(row.get("ISU_NM") or "").strip()
        listing_date = str(row.get("LIST_DD") or "").strip()
        if not TICKER_PATTERN.fullmatch(ticker):
            raise RuntimeError(f"KRX ETF basic-info row {index} has invalid 6-character ticker: {ticker!r}")
        if not ISIN_PATTERN.fullmatch(isin):
            raise RuntimeError(f"KRX ETF basic-info row {index} has invalid ISIN: {isin!r}")
        if not name or not listing_date:
            raise RuntimeError(f"KRX ETF basic-info row {index} is missing name or listing date")
        if ticker in seen_tickers:
            raise RuntimeError(f"KRX ETF basic-info response contains duplicate ticker: {ticker}")
        if isin in seen_isins:
            raise RuntimeError(f"KRX ETF basic-info response contains duplicate ISIN: {isin}")
        seen_tickers.add(ticker)
        seen_isins.add(isin)
        records.append({
            "ticker": ticker,
            "isin": isin,
            "name": name,
            "short_name": str(row.get("ISU_ABBRV") or "").strip() or None,
            "english_name": str(row.get("ISU_ENG_NM") or "").strip() or None,
            "listing_date": listing_date,
            "underlying_index": str(row.get("ETF_OBJ_IDX_NM") or "").strip() or None,
            "index_calculation_institution_1": str(row.get("IDX_CALC_INST_NM1") or "").strip() or None,
            "index_calculation_institution_2": str(row.get("IDX_CALC_INST_NM2") or "").strip() or None,
            "replication_method_code": str(row.get("ETF_REPLICA_METHD_TP_CD") or "").strip() or None,
            "index_market_class": str(row.get("IDX_MKT_CLSS_NM") or "").strip() or None,
            "index_asset_class": str(row.get("IDX_ASST_CLSS_NM") or "").strip() or None,
            "listed_shares": str(row.get("LIST_SHRS") or "").strip() or None,
            "issuer": str(row.get("COM_ABBRV") or "").strip() or None,
            "creation_unit_size": str(row.get("CU_QTY") or "").strip() or None,
            "total_fee": str(row.get("ETF_TOT_FEE") or "").strip() or None,
            "tax_type": str(row.get("TAX_TP_CD") or "").strip() or None,
            "listing_status": "listed",
        })
    return records

def fetch_krx_etf_basic_info(session=None, timeout=30):
    client = session or requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Origin": "https://data.krx.co.kr",
        "Referer": KRX_PAGE,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    }
    # Establish a first-party KRX web session before calling the BLD endpoint.
    # Some KRX deployments reject a direct POST with HTTP 400 / LOGOUT when
    # the browser session has not first loaded the relevant data page.
    bootstrap = client.get(KRX_PAGE, headers={
        "User-Agent": headers["User-Agent"],
        "Referer": "https://data.krx.co.kr/",
    }, timeout=timeout)
    bootstrap.raise_for_status()
    response = client.post(
        KRX_DATA_URL,
        data={"bld": KRX_BLD, "locale": "ko_KR", "csvxls_isNo": "false"},
        headers=headers,
        timeout=timeout,
    )
    if response.status_code == 400 and "LOGOUT" in response.text.upper():
        raise RuntimeError(
            "KRX rejected the ETF basic-info request with LOGOUT after session bootstrap; "
            "the public web endpoint may require an authorized browser session."
        )
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("KRX ETF basic-info endpoint returned non-JSON content") from exc
    return parse_krx_etf_basic_payload(payload)


def build_payload(records, collected_at=None):
    return {
        "collected_at": collected_at or datetime.now(timezone.utc).isoformat(),
        "source": "KRX Data Marketplace ETF 전종목 기본정보",
        "source_url": "https://data.krx.co.kr/?scrnId=02080511",
        "request_endpoint": KRX_DATA_URL,
        "request_bld": KRX_BLD,
        "coverage_scope": "current_krx_etf_basic_information",
        "count": len(records),
        "raw_row_count": len(records),
        "validation": {
            "all_rows_valid": True,
            "unique_ticker_count": len({row["ticker"] for row in records}),
            "unique_isin_count": len({row["isin"] for row in records}),
            "duplicate_rows_dropped": 0,
        },
        "count_semantics": "All validated rows returned by the KRX ETF 전종목 기본정보 page at collection time; not a DC-eligible count",
        "listing_status_included": True,
        "delisted_history_included": False,
        "etfs": records,
    }


def main():
    records = fetch_krx_etf_basic_info()
    payload = build_payload(records)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = OUTPUT_PATH.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(OUTPUT_PATH)
    print(f"[완료] KRX ETF 전종목 기본정보 {len(records)}개 자동 수집")
    print(f"[저장] {OUTPUT_PATH} (현행 ETF 목록만 수집; 과거 상장폐지 이력은 수집하지 않음)")


if __name__ == "__main__":
    main()
