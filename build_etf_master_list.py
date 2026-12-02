"""
DC Jarvis - KRX ETF daily-trading snapshot collector.
The etf_bydd_trd endpoint is not a complete listing master and does not supply listing/delisting status.
Brand classification is derived from the KRX name; no issuer-specific ticker list.
"""
import json
import os
from datetime import datetime, timedelta, timezone

from krx_openapi import fetch_etf_daily_trade
from etf_brand import enrich_etf_master, summarize_brands


def find_recent_trading_date():
    for offset in range(7):
        candidate = (datetime.now() - timedelta(days=offset)).strftime("%Y%m%d")
        try:
            frame = fetch_etf_daily_trade(candidate)
        except RuntimeError as exc:
            if "KRX_OPEN_API_KEY" in str(exc):
                raise
            print(f"[경고] {candidate} KRX API 조회 실패: {exc}")
            continue
        except Exception as exc:
            print(f"[경고] {candidate} KRX API 조회 실패: {exc}")
            continue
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
        raise SystemExit("[중단] 최근 7일 내 KRX Open API ETF 일별매매정보 조회 실패. 기존 임시 종목목록은 보존합니다.")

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
