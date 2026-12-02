"""실서버 표본검증: KRX KODEX 200 ETF 투자자별 거래실적."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

from krx_web_session import create_krx_authenticated_session

JSON_URL = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
SCREEN_URL = "https://data.krx.co.kr/contents/MDC/MDI/outerLoader/index.cmd?screenId=MDCSTAT023"
ETF = {"ticker": "069500", "isin": "KR7069500007", "name": "KODEX 200"}
OUT = Path("artifacts/krx_etf_investor_flow_sample.json")


def extract_rows(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return None
    for value in payload.values():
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
            f"{bld}: non-JSON response, content-type={response.headers.get('content-type')}"
        ) from exc
    return {
        "http_status": response.status_code,
        "payload": payload,
        "rows": extract_rows(payload),
    }


def save_report(report):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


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
        "screen_fields": {
            "trade_metrics": ["거래량 매도/매수/순매수", "거래대금 매도/매수/순매수"],
            "investor_groups": ["기관 합계", "기타법인", "개인", "외국인 합계",
                "금융투자", "보험", "투신", "사모", "은행", "기타금융",
                "연기금 등", "외국인", "기타외국인", "전체"],
        },
        "queries": {},
    }
    session = create_krx_authenticated_session()
    report["login_status"] = "authenticated"

    aggregate_params = {
        "isuCd": ETF["isin"], "isuCd2": ETF["ticker"],
        "strtDd": start, "endDd": end,
    }
    aggregate = fetch_json(
        session, "dbms/MDC/STAT/standard/MDCSTAT02301", aggregate_params
    )
    aggregate_rows = aggregate["rows"] or []
    report["queries"]["period_aggregate"] = {
        "bld": "MDCSTAT02301",
        "request_params": aggregate_params,
        "http_status": aggregate["http_status"],
        "row_count": len(aggregate_rows),
        "row_keys": sorted({k for row in aggregate_rows if isinstance(row, dict) for k in row}),
        "sample_rows": aggregate_rows[:3],
        "raw_payload": aggregate["payload"],
    }
    save_report(report)

    daily_bld = "dbms/MDC/STAT/standard/MDCSTAT02303"
    # MDCSTAT02302/02303 daily-trend calls require inqTpCd=2; without it KRX may return an empty output array.
    # askBid=3 is net buying; trdVolVal=2 is trading value (1 would be volume).
    daily_base = {
        "isuCd": ETF["isin"], "strtDd": start, "endDd": end,
        "inqTpCd": "2", "askBid": "3", "trdVolVal": "2",
    }
    variants = [
        ("daily_default", daily_base),
        ("daily_with_short_code", {**daily_base, "isuCd2": ETF["ticker"]}),
    ]
    daily_success = None
    for label, params in variants:
        result = fetch_json(session, daily_bld, params)
        rows = result["rows"] or []
        report["queries"][label] = {
            "bld": "MDCSTAT02303",
            "request_params": params,
            "http_status": result["http_status"],
            "row_count": len(rows),
            "row_keys": sorted({k for row in rows if isinstance(row, dict) for k in row}),
            "sample_rows": rows[:3],
            "raw_payload": result["payload"],
        }
        save_report(report)
        print(json.dumps({
            "query": label, "row_count": len(rows),
            "row_keys": report["queries"][label]["row_keys"],
            "sample_rows": rows[:2],
            "raw_payload": result["payload"] if not rows else None,
        }, ensure_ascii=False, indent=2))
        if rows:
            daily_success = label
            break

    report["result"] = (
        "success" if aggregate_rows and daily_success
        else "partial_or_failed"
    )
    report["daily_success_variant"] = daily_success
    save_report(report)
    print(json.dumps({
        "result": report["result"],
        "period_aggregate_rows": len(aggregate_rows),
        "daily_success_variant": daily_success,
        "artifact": str(OUT),
    }, ensure_ascii=False, indent=2))
    if report["result"] != "success":
        print("::error::KRX returned no usable daily investor-flow rows; raw responses were saved for diagnosis.")
        return 1
    print("::notice::KRX KODEX 200 investor-flow sample retrieved.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"::error::{type(exc).__name__}: {exc}")
        raise
