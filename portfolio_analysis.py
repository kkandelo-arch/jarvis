"""
DC 자비스 - 포트폴리오 분석 모듈 (3단계)
holdings.json(보유종목)을 읽어서 현재가 기준 평가손익을 계산
결과는 data/portfolio_snapshot.json 에 저장, 이력은 data/portfolio_history.json 에 누적

가격 조회 우선순위:
  1) 이미 수집된 data/etf_discovery.json (최신 KRX/포털 확정 종가)
  2) 승인된 KRX Open API (krx_openapi.fetch_etf_daily_trade)
  3) pykrx 폴백 (구형 환경 호환)
"""
import json
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from json_io import atomic_write_json
from market_schedule import is_trading_day

KST = ZoneInfo("Asia/Seoul")

# 구형 테스트 호환용 심볼 유지 (pykrx 미설치 환경에서도 import 가능)
try:
    from pykrx import stock
except Exception:
    stock = None


def load_holdings():
    try:
        with open("data/holdings.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[경고] holdings.json 로드 실패, 빈 포트폴리오로 처리: {e}")
        return []


def _load_discovery_price_index(path="data/etf_discovery.json"):
    """이미 수집된 etf_discovery.json에서 ticker -> (price, as_of) 인덱스를 구축한다."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}, None
    as_of = data.get("market_data_as_of") or data.get("source_as_of")
    index = {}
    for bucket_key in ("all_etfs", "etfs", "candidates", "top_etfs"):
        rows = data.get(bucket_key)
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict):
                continue
            ticker = str(item.get("ticker") or "").strip()
            if not ticker or ticker in index:
                continue
            price = item.get("close")
            if price is None:
                price = item.get("current_price")
            if price is None:
                price = item.get("price")
            try:
                price_val = float(price) if price is not None else None
            except (TypeError, ValueError):
                price_val = None
            if price_val is not None and price_val > 0:
                item_as_of = item.get("price_as_of") or item.get("market_data_as_of") or as_of
                index[ticker] = (price_val, str(item_as_of)[:10] if item_as_of else None)
    return index, as_of


def _fetch_price_from_krx_openapi(ticker, max_calendar_days=10):
    """승인된 KRX Open API에서 최근 거래일 종가를 조회한다."""
    try:
        from krx_openapi import fetch_etf_daily_trade
    except Exception:
        return None, None
    base = datetime.now(KST).date()
    for offset in range(max_calendar_days):
        candidate = base - timedelta(days=offset)
        if not is_trading_day(candidate):
            continue
        day = candidate.strftime("%Y%m%d")
        try:
            frame = fetch_etf_daily_trade(day)
        except Exception:
            continue
        if frame is None or frame.empty:
            continue
        if str(ticker) in frame.index:
            row = frame.loc[str(ticker)]
            close_val = row.get("close") if hasattr(row, "get") else None
            if close_val is None and hasattr(row, "get"):
                close_val = row.get("종가")
            try:
                val = float(close_val)
                if val > 0:
                    return val, candidate.isoformat()
            except (TypeError, ValueError):
                continue
    return None, None


def get_current_price(ticker, discovery_index=None):
    ticker_key = str(ticker).strip()
    if discovery_index is None:
        discovery_index, _ = _load_discovery_price_index()
    if ticker_key in discovery_index:
        return discovery_index[ticker_key]

    price, price_as_of = _fetch_price_from_krx_openapi(ticker_key)
    if price is not None:
        return price, price_as_of

    if stock is None:
        return None, None
    try:
        now_kst = datetime.now(KST)
        today = now_kst.strftime("%Y%m%d")
        ohlcv = stock.get_etf_ohlcv_by_date(today, today, ticker_key)
        if ohlcv.empty:
            start = (now_kst - timedelta(days=7)).strftime("%Y%m%d")
            ohlcv = stock.get_etf_ohlcv_by_date(start, today, ticker_key)
            if ohlcv.empty:
                return None, None
        valid_close = ohlcv["종가"].dropna()
        if valid_close.empty:
            return None, None
        price_date = valid_close.index[-1]
        price_as_of = price_date.date().isoformat() if hasattr(price_date, "date") else str(price_date)[:10]
        return float(valid_close.iloc[-1]), price_as_of
    except Exception as e:
        print(f"[경고] {ticker_key} 현재가 조회 실패: {e}")
        return None, None


def main():
    holdings = load_holdings()
    print(f"[디버그] 보유종목 {len(holdings)}개 로드")
    discovery_index, _ = _load_discovery_price_index()

    items = []
    total_cost = 0
    total_value = 0
    priced_cost = 0
    priced_count = 0
    used_sources = set()

    for h in holdings:
        ticker = h["ticker"]
        name = h.get("name", ticker)
        qty = h["quantity"]
        avg_price = h["avg_price"]
        cost = qty * avg_price

        if str(ticker).strip() in discovery_index:
            current_price, price_as_of = discovery_index[str(ticker).strip()]
            used_sources.add("etf_discovery")
        else:
            current_price, price_as_of = get_current_price(ticker, discovery_index={})
            if current_price is not None:
                used_sources.add("krx_openapi_or_fallback")

        if current_price is None:
            items.append({
                "ticker": ticker,
                "name": name,
                "quantity": qty,
                "avg_price": avg_price,
                "current_price": None,
                "price_as_of": None,
                "purchase_date": h.get("purchase_date"),
                "eval_amount": None,
                "pnl_amount": None,
                "pnl_pct": None,
                "valuation_available": False,
            })
            print(f"[경고] {name}({ticker}) 현재가 조회 실패, 보유정보만 표시")
            continue

        value = qty * current_price
        pnl = value - cost
        pnl_pct = round((pnl / cost) * 100, 2) if cost > 0 else 0

        total_cost += cost
        total_value += value
        priced_cost += cost
        priced_count += 1

        items.append({
            "ticker": ticker,
            "name": name,
            "quantity": qty,
            "avg_price": avg_price,
            "current_price": current_price,
            "price_as_of": price_as_of,
            "purchase_date": h.get("purchase_date"),
            "eval_amount": round(value),
            "pnl_amount": round(pnl),
            "pnl_pct": pnl_pct,
            "valuation_available": True,
        })
        print(f"[디버그] {name}({ticker}) 평가손익 {pnl_pct}%")

    total_pnl = total_value - total_cost
    total_pnl_pct = round((total_pnl / total_cost) * 100, 2) if total_cost > 0 else 0
    valuation_complete = priced_count == len(holdings)
    price_dates = [x["price_as_of"] for x in items if x.get("price_as_of")]
    market_data_as_of = min(price_dates) if valuation_complete and price_dates else None

    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.isoformat()
    source_label = (
        "KRX ETF daily snapshot (etf_discovery)"
        if used_sources == {"etf_discovery"}
        else "KRX ETF Open API / etf_discovery"
    )
    snapshot = {
        "timestamp": now_iso,
        "fetched_at": now_iso,
        "market_data_as_of": market_data_as_of,
        "market_data_source": source_label,
        "holdings_count": len(items),
        "priced_holdings_count": priced_count,
        "valuation_complete": valuation_complete,
        "total_cost": round(total_cost) if valuation_complete else None,
        "total_eval_amount": round(total_value) if valuation_complete else None,
        "total_pnl_amount": round(total_pnl) if valuation_complete else None,
        "total_pnl_pct": total_pnl_pct if valuation_complete else None,
        "items": items,
    }

    atomic_write_json("data/portfolio_snapshot.json", snapshot, indent=2)

    history_path = "data/portfolio_history.json"
    try:
        with open(history_path, "r", encoding="utf-8") as f:
            raw_history = json.load(f)
    except Exception:
        raw_history = []

    by_date = {}
    for entry in raw_history:
        if entry.get("date"):
            by_date[entry["date"]] = entry

    # KST 기준일(또는 시장 기준일)로 이력 기록
    today_str = market_data_as_of or datetime.now(KST).strftime("%Y-%m-%d")
    if valuation_complete:
        by_date[today_str] = {
            "date": today_str,
            "total_eval_amount": round(total_value),
            "total_pnl_pct": total_pnl_pct,
        }
    else:
        print("[경고] 일부 종목의 현재가가 없어 포트폴리오 이력은 갱신하지 않음")

    history = [by_date[d] for d in sorted(by_date.keys())][-365:]

    dedup_count = len(raw_history) - len({e.get("date") for e in raw_history})
    if dedup_count > 0:
        print(f"[디버그] 기존 중복 기록 {dedup_count}건 정리됨 (날짜별 1건으로 통합)")

    atomic_write_json(history_path, history, indent=2)
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
