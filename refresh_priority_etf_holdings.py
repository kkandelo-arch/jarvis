"""Refresh a bounded set of decision-relevant ETF holdings from KRX PDF.

Priority order: existing portfolio -> buy-review candidates -> buy-wait candidates.
At most 20 ETF PDFs are queried per run; recent complete cache entries are reused.
"""
import json
import time
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from krx_etf_holdings import fetch_krx_etf_holdings

DATA = Path("data")
CACHE_PATH = DATA / "etf_holdings_cache.json"
ACTIONS_PATH = DATA / "investment_actions.json"
MASTER_PATH = DATA / "etf_master_list.json"
REPORT_PATH = DATA / "priority_holdings_refresh.json"
MAX_PER_RUN = 20
DELAY_SECONDS = 0.5


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _age_days(entry, today):
    try:
        return (today - date.fromisoformat(str(entry.get("as_of"))[:10])).days
    except (TypeError, ValueError):
        return 9999


def build_priority_queue(actions, master):
    names = {str(x.get("ticker")): x for x in master.get("etfs", [])}
    queue, seen = [], set()

    def add(ticker, name=None, priority="candidate", score=None):
        ticker = str(ticker or "").strip()
        if not ticker or ticker in seen:
            return
        seen.add(ticker)
        meta = names.get(ticker, {})
        queue.append({
            "ticker": ticker,
            "name": name or meta.get("name") or ticker,
            "brand": meta.get("brand") or "미분류",
            "priority": priority,
            "score": score,
        })

    portfolio = actions.get("portfolio", {}).get("items", [])
    for item in portfolio:
        add(item.get("ticker"), item.get("name"), "보유")

    rows = actions.get("actions", [])
    priority_order = {"매수 검토": 0, "매수 대기": 1, "관심 유지": 2}
    selected = [x for x in rows if x.get("action") in priority_order]
    selected.sort(key=lambda x: (
        priority_order[x.get("action")],
        -(float(x.get("score")) if x.get("score") is not None else -1),
    ))
    for item in selected:
        add(item.get("ticker"), item.get("name"), item.get("action"), item.get("score"))
    return queue


def _cache_ttl(priority):
    if priority == "보유":
        return 1
    if priority == "매수 검토":
        return 3
    return 7


def _optional_float(value):
    """Parse optional KRX numeric fields; '-' means unavailable, not fatal."""
    text = str(value).strip().replace(",", "")
    if text.lower() in ("", "-", "nan", "none", "null"):
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def main():
    DATA.mkdir(exist_ok=True)
    actions = _load(ACTIONS_PATH, {})
    master = _load(MASTER_PATH, {})
    cache = _load(CACHE_PATH, {"holdings": {}})
    holdings = cache.setdefault("holdings", {})
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    queue = build_priority_queue(actions, master)

    selected = []
    skipped_fresh = 0
    for item in queue:
        old = holdings.get(item["ticker"])
        if old and old.get("source_type") == "KRX_PDF" and old.get("full_list") is True:
            if _age_days(old, today) < _cache_ttl(item["priority"]):
                skipped_fresh += 1
                continue
        selected.append(item)
        if len(selected) >= MAX_PER_RUN:
            break

    results = []
    for item in selected:
        ticker = item["ticker"]
        try:
            frame, diagnostics = fetch_krx_etf_holdings(
                ticker, lookback_days=10 if item["priority"] == "보유" else 3, return_diagnostics=True
            )
        except Exception as exc:
            message = str(exc)
            status = "종목코드매핑오류" if "종목코드 매핑 실패" in message else "인증/조회오류"
            results.append({
                **item, "status": status,
                "reason": f"{type(exc).__name__}: {message[:240]}",
            })
            time.sleep(DELAY_SECONDS)
            continue
        if frame is None or frame.empty:
            has_errors = bool(diagnostics.get("error_count"))
            results.append({
                **item,
                "status": "조회오류" if has_errors else "PDF없음",
                "diagnostics": diagnostics,
            })
            time.sleep(DELAY_SECONDS)
            continue

        amount_total = float(frame["금액"].sum())
        if amount_total <= 0:
            results.append({**item, "status": "금액오류"})
            continue

        name_col = next((c for c in frame.columns
                         if "종목명" in str(c).replace(" ", "") or str(c).lower() == "name"), None)
        quantity_col = next((c for c in frame.columns
                             if "수량" in str(c).replace(" ", "") or "계약수" in str(c).replace(" ", "")), None)
        names = {str(code): str(row[name_col]).strip()
                 for code, row in frame.iterrows()
                 if name_col and str(row[name_col]).strip().lower() != "nan"}
        quantities = {}
        if quantity_col:
            for code, row in frame.iterrows():
                quantity = _optional_float(row[quantity_col])
                if quantity is not None:
                    quantities[str(code)] = quantity
        values = {str(code): float(row["금액"]) for code, row in frame.iterrows()}
        items = [[str(code), round(float(row["금액"]) / amount_total, 10)]
                 for code, row in frame.iterrows()]
        holdings[ticker] = {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "source": frame.attrs.get("source", "KRX PDF (authenticated pykrxauth)"),
            "source_type": "KRX_PDF",
            "as_of": frame.attrs.get("as_of"),
            "full_list": True,
            "row_count": len(items),
            "items": items,
            "names": names,
            "quantities": quantities,
            "values": values,
            "brand": item["brand"],
            "etf_name": item["name"],
        }
        results.append({
            **item, "status": "성공", "as_of": frame.attrs.get("as_of"),
            "row_count": len(items), "weight_sum": round(sum(x[1] for x in items), 6),
        })
        time.sleep(DELAY_SECONDS)

    cache["updated_at"] = datetime.now(timezone.utc).isoformat()
    tmp = CACHE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(CACHE_PATH)

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "KRX PDF (upstream pykrx authenticated session)",
        "selection": "portfolio_then_buy_review_then_buy_wait",
        "max_per_run": MAX_PER_RUN,
        "queue_count": len(queue),
        "skipped_fresh": skipped_fresh,
        "attempted": len(results),
        "success": sum(x["status"] == "성공" for x in results),
        "failed": sum(x["status"] != "성공" for x in results),
        "remaining_uncached_or_stale": max(0, len(queue) - skipped_fresh - len(results)),
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
