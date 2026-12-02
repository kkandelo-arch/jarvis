"""실서버 표본검증: KRX KODEX 200 ETF 투자자별 거래실적."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

from krx_web_session import create_krx_authenticated_session

BASE = "https://data.krx.co.kr"
JSON_URL = BASE + "/comm/bldAttendant/getJsonData.cmd"
SCREEN_URL = BASE + "/contents/MDC/MDI/outerLoader/index.cmd?screenId=MDCSTAT023"
ETF = {"ticker": "069500", "isin": "KR7069500007", "name": "KODEX 200"}


def extract_rows(payload):
    """KRX JSON의 행 배열을 찾아 원본 구조를 보존한다."""
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return None
    for key, value in payload.items():
        if isinstance(value, list) and (not value or isinstance(value[0], dict)):
            return value
    return None


def fetch_json(session, bld, params):
    response = session.post(
        JSON_URL,
        data={"bld": bld, "locale": "ko_KR", **params},
        headers={
            "Referer": SCREEN_URL,
            "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        },
        timeout=30,
    )
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"{bld}: non-JSON response ({response.status_code}), "
            f"content-type={response.headers.get('content-type')}"
        ) from exc
    if isinstance(payload, dict) and (
        payload.get("_error_code") or payload.get("error") or payload.get("message")
        and not extract_rows(payload)
    ):
        raise RuntimeError(f"{bld}: KRX API error response: {str(payload)[:500]}")
    rows = extract_rows(payload)
    if rows is None:
        raise RuntimeError(f"{bld}: no row array found; keys={list(payload) if isinstance(payload, dict) else type(payload).__name__}")
    return {"http_status": response.status_code, "payload": payload, "rows": rows}


def main():
    start = os.environ.get("KRX_START_DATE", "20261126")
    end = os.environ.get("KRX_END_DATE", "20261203")
    if not (start.isdigit() and len(start) == 8 and end.isdigit() and len(end) == 8 and start <= end):
        raise ValueError("KRX_START_DATE / KRX_END_DATE must be YYYYMMDD and start <= end")

    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "source": "KRX Data Marketplace / 투자자별 거래실적(개별종목)",
        "screen_id": "MDCSTAT023",
        "ticker": ETF["ticker"],
        "isin": ETF["isin"],
        "product": ETF["name"],
        "period": {"start": start, "end": end},
        "definitions_from_screen": {
            "trade_volume": "매도/매수/순매수 거래량",
            "trade_value": "매도/매수/순매수 거래대금",
            "investor_groups": ["기관 합계", "기타법인", "개인", "외국인 합계",
                "금융투자", "보험", "투신", "사모", "은행", "기타금융",
                "연기금 등", "외국인", "기타외국인", "전체"],
            "daily_trend_parameters": {"askBid": "1=매도, 2=매수, 3=순매수", "trdVolVal": "1=거래량, 2=거래대금"},
        },
        "queries": {},
    }
    session = create_krx_authenticated_session()
    report["login_status"] = "authenticated"

    aggregate_params = {
        "isuCd": ETF["isin"], "isuCd2": ETF["ticker"],
        "strtDd": start, "endDd": end,
    }
    daily_params = {
        "isuCd": ETF["isin"], "strtDd": start, "endDd": end,
        "askBid": "3", "trdVolVal": "2",
    }
    for label, bld, params in [
        ("period_aggregate", "dbms/MDC/STAT/standard/MDCSTAT02301", aggregate_params),
        ("daily_net_buy_value", "dbms/MDC/STAT/standard/MDCSTAT02303", daily_params),
    ]:
        result = fetch_json(session, bld, params)
        rows = result["rows"]
        report["queries"][label] = {
            "bld": bld, "request_params": params,
            "http_status": result["http_status"],
            "row_count": len(rows),
            "row_keys": sorted({key for row in rows if isinstance(row, dict) for key in row}),
            "sample_rows": rows[:3],
            "raw_payload": result["payload"],
        }
        if not rows:
            raise RuntimeError(f"{label}: KRX returned an empty result set")

    report["result"] = "success"
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/krx_etf_investor_flow_sample.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in report.items() if k != "queries"}, ensure_ascii=False, indent=2))
    for name, query in report["queries"].items():
        print(json.dumps({
            "query": name, "bld": query["bld"], "row_count": query["row_count"],
            "row_keys": query["row_keys"], "sample_rows": query["sample_rows"],
        }, ensure_ascii=False, indent=2))
    print("::notice::KRX KODEX 200 investor-flow sample retrieved.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"::error::{type(exc).__name__}: {exc}")
        raise
