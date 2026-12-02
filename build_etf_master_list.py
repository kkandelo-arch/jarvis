"""
DC Jarvis - KRX ETF daily-trading snapshot collector.
The etf_bydd_trd endpoint is not a complete listing master and does not supply listing/delisting status.
Brand classification is derived from the KRX name; no issuer-specific ticker list.
"""
import json
import os
from datetime import datetime, timedelta, timezone

import requests

from krx_openapi import fetch_etf_daily_trade
from etf_brand import enrich_etf_master, summarize_brands


LOOKBACK_CALENDAR_DAYS = 7
CONNECT_TIMEOUT_SECONDS = 10
READ_TIMEOUT_SECONDS = 45
MAX_CONSECUTIVE_READ_TIMEOUTS = 2


def find_recent_trading_date(api_fetcher=None, session=None, now=None):
    """Find the latest available trading day with bounded network-failure handling.

    Reuses one HTTP session. A timeout is not interpreted as a holiday or empty
    trading day. Two consecutive timeouts trip a circuit breaker rather than
    spending several more minutes repeating a likely endpoint outage.
    """
    fetcher = api_fetcher or fetch_etf_daily_trade
    client = session or requests.Session()
    current = now or datetime.now()
    consecutive_timeouts = 0

    for offset in range(LOOKBACK_CALENDAR_DAYS):
        candidate = (current - timedelta(days=offset)).strftime("%Y%m%d")
        try:
            frame = fetcher(
                candidate,
                session=client,
                timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
            )
        except requests.exceptions.Timeout as exc:
            consecutive_timeouts += 1
            print(f"[경고] {candidate} KRX API 응답 시간 초과: {exc}")
            if consecutive_timeouts >= MAX_CONSECUTIVE_READ_TIMEOUTS:
                print(
                    "[중단] 연속 응답 시간 초과로 KRX ETF 일별 API 회로차단. "
                    "휴장일로 오인하지 않고 기존 데이터 보존."
                )
                break
            continue
        except Exception as exc:
            consecutive_timeouts = 0
            print(f"[경고] {candidate} KRX API 조회 실패: {exc}")
            continue

        consecutive_timeouts = 0
        if frame is not None and not frame.empty:
            print(f"[정보] {candidate} 기준 KRX ETF 일별매매정보 응답 {len(frame)}개 확인")
            return candidate, frame

    return None, None


def build_etf_master_payload(date_used, etfs):
    """Build an explicitly scoped daily-trading snapshot, never a full listing master."""
    brand_counts = summarize_brands(etfs)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "date_used": date_used,
        "count": len(etfs),
        "count_semantics": "KRX ETF daily-trading response rows for date_used; not the full listed ETF population",
        "coverage_scope": "daily_trading_records_only",
        "listing_status_included": False,
        "source": "KRX Open API etf_bydd_trd",
        "brand_classification_source": "KRX ETF name prefix",
        "brand_counts": brand_counts,
        "etfs": etfs,
    }


def main():
    date_used, frame = find_recent_trading_date()
    if frame is None or frame.empty:
        raise SystemExit("[중단] KRX ETF 일별매매정보를 확인하지 못했습니다. 기존 임시 종목목록은 보존합니다.")

    etfs = []
    for ticker, row in frame.iterrows():
        name = str(row.get("name") or "").strip()
        if not name or name.lower() == "nan":
            name = str(ticker)
        etfs.append({"ticker": str(ticker), "name": name})
    etfs = enrich_etf_master(etfs)

    if not etfs:
        raise SystemExit("[중단] KRX Open API 응답에서 ETF 종목을 확인하지 못했습니다.")

    result = build_etf_master_payload(date_used, etfs)
    brand_counts = result["brand_counts"]

    os.makedirs("data", exist_ok=True)
    filepath = "data/etf_master_list.json"
    temp = filepath + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    os.replace(temp, filepath)

    print(f"[완료] KRX ETF 일별매매정보 응답 {len(etfs)}개 저장 (기준일: {date_used}); 전체 상장 마스터가 아님")
    print("[브랜드별 ETF 수] " + ", ".join(f"{brand}: {count}" for brand, count in brand_counts.items()))


if __name__ == "__main__":
    main()
