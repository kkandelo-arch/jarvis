"""
DC 자비스 - 포트폴리오 분석 모듈 (3단계)
holdings.json(보유종목)을 읽어서 현재가 기준 평가손익을 계산
결과는 data/portfolio_snapshot.json 에 저장, 이력은 data/portfolio_history.json 에 누적
"""
import json
import os
from datetime import datetime, timezone

from pykrx import stock


def load_holdings():
    try:
        with open("data/holdings.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[경고] holdings.json 로드 실패, 빈 포트폴리오로 처리: {e}")
        return []


def get_current_price(ticker):
    try:
        today = datetime.now().strftime("%Y%m%d")
        ohlcv = stock.get_etf_ohlcv_by_date(today, today, ticker)
        if ohlcv.empty:
            from datetime import timedelta
            start = (datetime.now() - timedelta(days=7)).strftime("%Y%m%d")
            ohlcv = stock.get_etf_ohlcv_by_date(start, today, ticker)
            if ohlcv.empty:
                return None, None
        valid_close = ohlcv["종가"].dropna()
        if valid_close.empty:
            return None, None
        price_date = valid_close.index[-1]
        price_as_of = price_date.date().isoformat() if hasattr(price_date, "date") else str(price_date)[:10]
        return float(valid_close.iloc[-1]), price_as_of
    except Exception as e:
        print(f"[경고] {ticker} 현재가 조회 실패: {e}")
        return None, None


def main():
    holdings = load_holdings()
    print(f"[디버그] 보유종목 {len(holdings)}개 로드")

    items = []
    total_cost = 0
    total_value = 0
    priced_cost = 0
    priced_count = 0

    for h in holdings:
        ticker = h["ticker"]
        name = h.get("name", ticker)
        qty = h["quantity"]
        avg_price = h["avg_price"]
        cost = qty * avg_price

        current_price, price_as_of = get_current_price(ticker)
        if current_price is None:
            # 현재가 조회 실패를 보유종목 부재로 취급하지 않는다.
            # 종목/수량/매입가는 유지하고 평가 관련 값만 미확정으로 둔다.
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

    snapshot = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "market_data_as_of": market_data_as_of,
        "market_data_source": "KRX ETF OHLCV via pykrx",
        "holdings_count": len(items),
        "priced_holdings_count": priced_count,
        "valuation_complete": valuation_complete,
        "total_cost": round(total_cost) if valuation_complete else None,
        "total_eval_amount": round(total_value) if valuation_complete else None,
        "total_pnl_amount": round(total_pnl) if valuation_complete else None,
        "total_pnl_pct": total_pnl_pct if valuation_complete else None,
        "items": items,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/portfolio_snapshot.json", "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2)

    history_path = "data/portfolio_history.json"
    try:
        with open(history_path, "r", encoding="utf-8") as f:
            raw_history = json.load(f)
    except Exception:
        raw_history = []

    # 하루 3회 실행되면서 같은 날짜가 중복 기록되던 문제 정리:
    # 날짜별로 마지막 값만 남기고, 오늘자는 이번 실행 값으로 덮어씀(upsert)
    by_date = {}
    for entry in raw_history:
        if entry.get("date"):
            by_date[entry["date"]] = entry

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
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

    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

    print(json.dumps(snapshot, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
