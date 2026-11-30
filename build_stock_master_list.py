"""Build domestic listed-stock identifiers from approved KRX Open API services."""
import json
import os
from datetime import datetime, timedelta, timezone

from krx_openapi import fetch_stock_basic_info

REQUIRED_MARKETS = ("KOSPI", "KOSDAQ")
OPTIONAL_MARKETS = ("KONEX",)


def find_recent_stock_master():
    for offset in range(7):
        date = (datetime.now() - timedelta(days=offset)).strftime("%Y%m%d")
        frames = {}
        try:
            for market in REQUIRED_MARKETS:
                frame = fetch_stock_basic_info(market, date)
                if frame is None or frame.empty:
                    raise RuntimeError(f"{market} 종목기본정보 응답이 비어 있습니다.")
                frames[market] = frame
        except Exception as exc:
            if "KRX_OPEN_API_KEY" in str(exc):
                raise
            print(f"[경고] {date} KRX 주식 기본정보 조회 실패: {exc}")
            continue

        for market in OPTIONAL_MARKETS:
            try:
                frames[market] = fetch_stock_basic_info(market, date)
            except Exception as exc:
                print(f"[경고] 선택 시장 {market} 종목기본정보 미확보: {exc}")

        return date, frames
    return None, {}


def build_rows(frames):
    rows = []
    for market, frame in frames.items():
        if frame is None or frame.empty:
            continue
        for ticker, row in frame.iterrows():
            rows.append({
                "ticker": str(ticker).strip(),
                "isin": str(row.get("표준코드") or "").strip(),
                "name": str(row.get("종목명") or row.get("종목약명") or ticker).strip(),
                "english_name": row.get("영문종목명"),
                "market": row.get("시장구분") or market,
                "sector": row.get("소속부"),
                "security_type": row.get("증권구분"),
                "stock_type": row.get("주식종류"),
                "listing_date": row.get("상장일"),
                "par_value": row.get("액면가"),
                "listed_shares": row.get("상장주식수"),
            })
    # 동일 단축코드가 복수 응답에 나타나면 최신/주요 시장 데이터를 마지막으로 유지
    unique = {}
    for item in rows:
        if item["ticker"]:
            unique[item["ticker"]] = item
    return sorted(unique.values(), key=lambda x: x["ticker"])


def main():
    date_used, frames = find_recent_stock_master()
    if not frames:
        raise SystemExit("[중단] KRX 주식 종목기본정보를 확보하지 못했습니다. 기존 마스터는 보존합니다.")
    rows = build_rows(frames)
    if not rows:
        raise SystemExit("[중단] KRX 주식 종목기본정보가 비어 있습니다.")

    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "date_used": date_used,
        "count": len(rows),
        "markets": {market: len(frame) for market, frame in frames.items() if frame is not None},
        "source": "KRX Open API stk/ksq/knx_isu_base_info",
        "stocks": rows,
    }
    os.makedirs("data", exist_ok=True)
    path = "data/krx_stock_master.json"
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    os.replace(temp, path)
    print(f"[완료] KRX 국내 주식 마스터 {len(rows)}개 저장 (기준일: {date_used})")


if __name__ == "__main__":
    main()
