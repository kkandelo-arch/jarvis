"""Refresh a bounded set of decision-relevant ETF holdings from KRX PDF.

Priority order: existing portfolio -> buy-review candidates -> buy-wait candidates.
At most 20 ETF PDFs are queried per run; recent complete cache entries are reused.
"""
import json
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from krx_etf_holdings import fetch_krx_etf_holdings, latest_etf_trading_dates

DATA = Path("data")
CACHE_PATH = DATA / "etf_holdings_cache.json"
ACTIONS_PATH = DATA / "investment_actions.json"
MASTER_PATH = DATA / "etf_master_list.json"
REPORT_PATH = DATA / "priority_holdings_refresh.json"
STATE_PATH = DATA / "holdings_refresh_state.json"
MAX_PER_RUN = 20
DELAY_SECONDS = 1.0


def _save_json_atomic(path, payload, compact=False):
    tmp = path.with_suffix('.json.tmp')
    if compact:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    else:
        encoded = json.dumps(payload, ensure_ascii=False, indent=2)
    tmp.write_text(encoded, encoding='utf-8')
    tmp.replace(path)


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
    priority_order = {"매수 검토": 0, "매수 검토(가격 주의)": 0, "진입 보류": 1, "매수 대기": 1, "관심 유지": 2}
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
    if priority in ("매수 검토", "매수 검토(가격 주의)"):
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

def _retry_after_hours(status, priority):
    """Back off unavailable PDFs so failed ETFs cannot block the whole queue."""
    if status in ("PDF없음", "가중치 미제공"):
        return 12 if priority == "보유" else 72
    if status == "종목코드매핑오류":
        return 24
    return 6 if priority == "보유" else 24


def _within_retry_cooldown(entry, now):
    try:
        last = datetime.fromisoformat(str(entry.get("last_attempt_at")))
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        delay = max(0, int(entry.get("retry_after_hours", 0)))
        return now - last < timedelta(hours=delay)
    except (TypeError, ValueError):
        return False


def main():
    DATA.mkdir(exist_ok=True)
    actions = _load(ACTIONS_PATH, {})
    master = _load(MASTER_PATH, {})
    cache = _load(CACHE_PATH, {"holdings": {}})
    holdings = cache.setdefault("holdings", {})
    state = _load(STATE_PATH, {"attempts": {}})
    attempts_state = state.setdefault("attempts", {})
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    now_utc = datetime.now(timezone.utc)
    queue = build_priority_queue(actions, master)

    selected = []
    skipped_fresh = 0
    skipped_recent_failure = 0
    for item in queue:
        ticker = item["ticker"]
        old = holdings.get(ticker)
        if (old and old.get("source_type") == "KRX_PDF" and old.get("full_list") is True
                and float(old.get("weight_coverage_pct", 0) or 0) >= 90):
            if _age_days(old, today) < _cache_ttl(item["priority"]):
                skipped_fresh += 1
                continue
        prior_attempt = attempts_state.get(ticker)
        # Held ETFs are always retried: a failed/missing holdings snapshot must
        # never be hidden for 12 hours behind the retry cooldown.
        if (item["priority"] != "보유" and prior_attempt
                and _within_retry_cooldown(prior_attempt, now_utc)):
            skipped_recent_failure += 1
            continue
        selected.append(item)
        if len(selected) >= MAX_PER_RUN:
            break

    # Resolve the latest actual trading date once for the whole ETF queue via
    # the approved all-ETF KRX Open API; never fetch each ETF's full price history.
    trade_dates = latest_etf_trading_dates([x["ticker"] for x in selected]) if selected else {}

    results = []
    def checkpoint():
        stamp = datetime.now(timezone.utc).isoformat()
        cache['updated_at'] = stamp
        state['updated_at'] = stamp
        _save_json_atomic(CACHE_PATH, cache, compact=True)
        _save_json_atomic(STATE_PATH, state)

    for item in selected:
        ticker = item["ticker"]
        try:
            frame, diagnostics = fetch_krx_etf_holdings(
                ticker, trade_date=trade_dates.get(ticker), resolve_trade_date=False, return_diagnostics=True
            )
        except Exception as exc:
            message = str(exc)
            status = "종목코드매핑오류" if "종목코드 매핑 실패" in message else "인증/조회오류"
            results.append({
                **item, "status": status,
                "reason": f"{type(exc).__name__}: {message[:240]}",
            })
            attempts_state[ticker] = {
                "last_attempt_at": now_utc.isoformat(),
                "status": status,
                "retry_after_hours": _retry_after_hours(status, item["priority"]),
            }
            checkpoint()
            if any(token in message for token in ('인증 세션', '로그인 세션', '세션이 만료', '접근 거부', '이용제한')):
                print(f'[중단] KRX 공통 오류로 나머지 ETF 조회 중단: {message[:200]}')
                break
            time.sleep(DELAY_SECONDS)
            continue
        if frame is None or frame.empty:
            diagnostic_status = diagnostics.get("status")
            has_errors = diagnostic_status not in (
                "해당일 PDF 데이터 없음", "최근 거래일 확인 실패",
                "구성비중·평가금액 미제공",
            )
            status = (
                "가중치 미제공" if diagnostic_status == "구성비중·평가금액 미제공"
                else ("조회오류" if has_errors else "PDF없음")
            )
            raw_rows = diagnostics.get("raw_samples", []) if diagnostic_status == "구성비중·평가금액 미제공" else []
            unweighted_items = []
            for row in raw_rows:
                component_code = str(row.get("티커") or row.get("구성종목표준코드") or "").strip()
                component_name = str(row.get("구성종목명") or "").strip()
                if not component_code and not component_name:
                    continue
                unweighted_items.append({
                    "code": component_code or component_name,
                    "isin": str(row.get("구성종목표준코드") or "").strip() or None,
                    "name": component_name or None,
                    "quantity": _optional_float(row.get("계약수")),
                    "market_id": str(row.get("MKT_ID") or "").strip() or None,
                    "security_group_id": str(row.get("SECUGRP_ID") or "").strip() or None,
                })
            quantity_change = None
            if unweighted_items:
                # Preserve daily CU basket quantities as a separate evidence series.
                # These are not portfolio weights or investor cash flows.
                from cu_basket_tracker import append_quantity_snapshot
                previous_entry = holdings.get(ticker, {})
                history, quantity_change = append_quantity_snapshot(
                    previous_entry.get("quantity_history", []),
                    diagnostics.get("trade_date"), unweighted_items,
                    max_snapshots=90,
                )
                holdings[ticker] = {
                    "quantity_history": history,
                    "quantity_change": quantity_change,
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                    "source": "KRX PDF (authenticated)",
                    "source_type": "KRX_PDF",
                    "composition_type": "CU_BASKET",
                    "weight_source": None, "weight_sum": 0, "weight_coverage_pct": 0,
                    "data_definition": "KRX 납부자산구성내역(PDF); 해외자산 평가금액·비중 미제공. 수량·식별정보만 보존.",
                    "as_of": diagnostics.get("trade_date"),
                    "full_list": len(unweighted_items) == diagnostics.get("row_count"),
                    "row_count": diagnostics.get("row_count", len(unweighted_items)),
                    "weighted_row_count": 0, "items": [],
                    "unweighted_items": unweighted_items,
                    "brand": item["brand"], "etf_name": item["name"],
                }
            results.append({
                **item,
                "status": status,
                "unweighted_row_count": len(unweighted_items),
                "quantity_change": quantity_change,
                "diagnostics": diagnostics,
            })
            attempts_state[ticker] = {
                "last_attempt_at": now_utc.isoformat(),
                "status": status,
                "retry_after_hours": _retry_after_hours(status, item["priority"]),
            }
            checkpoint()
            if diagnostics.get('status') == 'KRX PDF 조회 오류':
                print('[중단] KRX PDF 응답/세션 오류로 나머지 ETF 조회 중단')
                break
            time.sleep(DELAY_SECONDS)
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
        values = {
            str(code): float(row["금액"])
            for code, row in frame.iterrows()
            if row.get("금액") is not None and float(row["금액"]) > 0
        }
        items = [[str(code), round(float(row["정규화비중"]), 10)]
                 for code, row in frame.iterrows()
                 if row.get("정규화비중") is not None and float(row["정규화비중"]) > 0]
        # Keep a parallel CU-quantity history even when valid weights exist.
        # This is CU basket evidence, not actual fund holdings or investor flows.
        from cu_basket_tracker import append_quantity_snapshot
        quantity_items = [
            {"code": str(code), "name": names.get(str(code)),
             "quantity": quantity}
            for code, quantity in quantities.items()
        ]
        previous_entry = holdings.get(ticker, {})
        quantity_history, quantity_change = append_quantity_snapshot(
            previous_entry.get("quantity_history", []),
            frame.attrs.get("as_of"), quantity_items, max_snapshots=90,
        ) if quantity_items else (previous_entry.get("quantity_history", []), None)
        holdings[ticker] = {
            "quantity_history": quantity_history,
            "quantity_change": quantity_change,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "source": frame.attrs.get("source", "KRX PDF (authenticated pykrxauth)"),
            "source_type": "KRX_PDF",
            "composition_type": "CU_BASKET",
            "weight_source": frame.attrs.get("weight_source", "VALU_AMT"),
            "weight_sum": frame.attrs.get("weight_sum", sum(x[1] for x in items)),
            "weight_coverage_pct": frame.attrs.get("weight_coverage_pct", min(100, sum(x[1] for x in items) * 100)),
            "data_definition": frame.attrs.get("data_definition", "KRX 납부자산구성내역(PDF); CU 기준 바스켓. 실제 펀드 보유내역과 동일하다고 단정하지 않음."),
            "as_of": frame.attrs.get("as_of"),
            "listing_date": frame.attrs.get("listing_date"),
            "full_list": True,
            "row_count": len(frame),
            "weighted_row_count": len(items),
            "items": items,
            "names": names,
            "quantities": quantities,
            "values": values,
            "brand": item["brand"],
            "etf_name": item["name"],
        }
        results.append({
            **item, "status": "성공", "as_of": frame.attrs.get("as_of"),
            "row_count": len(frame), "weighted_row_count": len(items),
            "weight_sum": round(sum(x[1] for x in items), 6),
            "weight_source": frame.attrs.get("weight_source", "VALU_AMT"),
        })
        attempts_state.pop(ticker, None)
        checkpoint()
        time.sleep(DELAY_SECONDS)

    checkpoint()

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "KRX PDF (upstream pykrx authenticated session)",
        "selection": "portfolio_then_buy_review_then_buy_wait",
        "max_per_run": MAX_PER_RUN,
        "queue_count": len(queue),
        "skipped_fresh": skipped_fresh,
        "skipped_recent_failure": skipped_recent_failure,
        "attempted": len(results),
        # "success" means the KRX PDF was retrieved and parsed, even when
        # KRX omits valuation/weight fields for overseas or mixed ETFs.
        "success": sum(x["status"] in ("성공", "가중치 미제공") for x in results),
        "weighted_success": sum(x["status"] == "성공" for x in results),
        "weight_unavailable": sum(x["status"] == "가중치 미제공" for x in results),
        "failed": sum(x["status"] not in ("성공", "가중치 미제공") for x in results),
        "remaining_uncached_or_stale": max(0, len(queue) - skipped_fresh - skipped_recent_failure - len(results)),
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
