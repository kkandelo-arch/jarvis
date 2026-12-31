"""
DC Jarvis - KRX ETF daily-trading snapshot collector.
The etf_bydd_trd endpoint is not a complete listing master and does not supply listing/delisting status.
Brand classification is derived from the KRX name; no issuer-specific ticker list.
"""
import json
import os
import re
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from krx_openapi import fetch_etf_daily_trade
from etf_brand import enrich_etf_master, summarize_brands


LOOKBACK_CALENDAR_DAYS = 7
CONNECT_TIMEOUT_SECONDS = 10
READ_TIMEOUT_SECONDS = 45
MAX_CONSECUTIVE_READ_TIMEOUTS = 2
MIN_POSITIVE_VALUE_RATIO = 0.9


def _normalize_krx_date(value):
    """Return a KRX row date as YYYYMMDD, or None when it cannot be read."""
    raw = str(value).strip()
    if re.fullmatch(r"\d{8}", raw):
        try:
            return datetime.strptime(raw, "%Y%m%d").strftime("%Y%m%d")
        except ValueError:
            return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        try:
            return datetime.strptime(raw, "%Y-%m-%d").strftime("%Y%m%d")
        except ValueError:
            return None
    return None


def _verified_response_date(candidate, frame):
    """Require every returned KRX record to identify exactly the requested date."""
    if "기준일" not in frame.columns:
        raise ValueError(f"KRX response for {candidate} is missing 기준일.")
    dates = [_normalize_krx_date(value) for value in frame["기준일"].tolist()]
    if not dates or any(value is None for value in dates):
        raise ValueError(f"KRX response for {candidate} has a missing or unreadable 기준일.")
    unique_dates = set(dates)
    if len(unique_dates) != 1:
        raise ValueError(f"KRX response for {candidate} mixes 기준일 values: {sorted(unique_dates)}.")
    response_date = next(iter(unique_dates))
    if response_date != candidate:
        raise ValueError(f"KRX response date mismatch: requested {candidate}, received {response_date}.")
    return response_date


def _market_frame_problem(frame):
    """Return a reason when NAV or 순자산총액 has too few positive values (unfinalized KRX day)."""
    for field in ("NAV", "순자산총액"):
        if field not in frame.columns:
            continue
        numeric = pd.to_numeric(frame[field], errors="coerce").dropna()
        if numeric.empty:
            continue
        positive = int((numeric > 0).sum())
        if positive < len(numeric) * MIN_POSITIVE_VALUE_RATIO:
            return f"{field} 양수 {positive}/{len(numeric)}"
    return None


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
            # A non-empty response for another date is not evidence that the
            # requested date was a holiday. Stop rather than looking farther back.
            verified_date = _verified_response_date(candidate, frame)
            problem = _market_frame_problem(frame)
            if problem:
                print(f"[경고] {candidate} KRX ETF 일별매매정보 미확정 응답 건너뜀: {problem}")
                continue
            print(f"[정보] {candidate} 기준 KRX ETF 일별매매정보 응답 {len(frame)}개 확인")
            return verified_date, frame

    return None, None


def build_etf_master_payload(date_used, etfs, response_source_date=None):
    """Build an explicitly scoped daily-trading snapshot, never a full listing master."""
    if not date_used or response_source_date != date_used:
        raise ValueError("Cannot save KRX ETF snapshot without a matching verified response date.")
    brand_counts = summarize_brands(etfs)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "date_used": date_used,
        "response_source_date": response_source_date,
        "date_verification_status": "verified",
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

    result = build_etf_master_payload(date_used, etfs, response_source_date=date_used)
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
