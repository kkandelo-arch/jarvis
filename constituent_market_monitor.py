"""Track price/volume signals for domestic constituents of verified ETF holdings.

This module never substitutes CU baskets, index constituents, or issuer-page
samples for verified FUND_HOLDINGS. KRX daily trading data contains price,
volume and turnover, not foreign/institutional net-buy fields; those remain
explicitly unavailable rather than inferred.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from krx_openapi import fetch_stock_daily_trade

HOLDINGS_PATH = Path("data/etf_holdings_cache.json")
MASTER_PATH = Path("data/krx_stock_master.json")
ETF_MASTER_PATH = Path("data/etf_master_list.json")
HISTORY_PATH = Path("data/constituent_stock_market_history.json")
OUTPUT_PATH = Path("data/constituent_market_signals.json")
INVESTOR_FLOW_PATH = Path("data/krx_investor_flow.json")
KST = timezone(timedelta(hours=9))
VALID_TYPES = {"FUND_HOLDINGS", "ACTUAL_FUND_HOLDINGS", "OFFICIAL_FUND_HOLDINGS", "ISSUER_HOLDINGS"}
MARKETS = ("KOSPI", "KOSDAQ", "KONEX")
HISTORY_LIMIT = 120
MIN_HISTORY = 21


def _load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def _as_pct(value):
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return number * 100 if 0 < number <= 1.000001 else number


def verified_fund_holdings(entry):
    source = str(entry.get("holdings_source") or entry.get("source") or "")
    composition = entry.get("holdings_composition_type") or entry.get("composition_type")
    full_list = entry.get("holdings_full_list") if "holdings_full_list" in entry else entry.get("full_list")
    as_of = entry.get("holdings_as_of") or entry.get("as_of")
    coverage = entry.get("holdings_weight_coverage_pct")
    if coverage is None:
        coverage = entry.get("weight_coverage_pct")
    weight_source = entry.get("holdings_weight_source") or entry.get("weight_source")
    try:
        coverage = float(coverage or 0)
    except (TypeError, ValueError):
        coverage = 0
    return bool(
        str(composition or "").upper() in VALID_TYPES and full_list is True
        and as_of and source and "원천 미기록" not in source
        and coverage >= 99
        and weight_source in {"COMPST_RTO", "VALU_AMT", "ISSUER_WEIGHT"}
    )


def _normalize_market(value):
    raw = str(value or "").upper()
    if "KOSPI" in raw or "유가증권" in raw:
        return "KOSPI"
    if "KOSDAQ" in raw or "코스닥" in raw:
        return "KOSDAQ"
    if "KONEX" in raw or "코넥스" in raw:
        return "KONEX"
    return raw


def build_constituent_queue(holdings_cache, stock_master):
    holdings = (holdings_cache or {}).get("holdings", holdings_cache or {})
    stocks = (stock_master or {}).get("stocks", [])
    master = {str(x.get("ticker") or "").zfill(6): x for x in stocks if x.get("ticker")}
    queue = {}
    etf_weights = {}
    for etf_ticker, entry in holdings.items():
        if not verified_fund_holdings(entry):
            continue
        etf_weights[str(etf_ticker)] = {}
        names = entry.get("names") or {}
        for item in entry.get("items") or []:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            ticker = str(item[0] or "").strip().zfill(6)
            try:
                weight_pct = _as_pct(item[1])
            except (TypeError, ValueError):
                continue
            if ticker not in master or weight_pct <= 0:
                continue
            info = master[ticker]
            row = queue.setdefault(ticker, {
                "ticker": ticker,
                "name": info.get("name") or names.get(ticker) or ticker,
                "isin": str(info.get("isin") or "").strip(),
                "market": _normalize_market(info.get("market")),
                "etf_weights": {},
            })
            row["etf_weights"][str(etf_ticker)] = weight_pct
            etf_weights[str(etf_ticker)][ticker] = weight_pct
    return list(queue.values()), etf_weights


def _safe_number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def update_history(history, market_frames, queue, target_date):
    history = history if isinstance(history, dict) else {}
    isin_to_ticker = {x["isin"]: x["ticker"] for x in queue if x.get("isin")}
    by_ticker = {}
    for market, frame in market_frames.items():
        if frame is None or frame.empty:
            continue
        for isin, row in frame.iterrows():
            ticker = isin_to_ticker.get(str(isin).strip())
            if not ticker:
                continue
            close = _safe_number(row.get("종가"))
            if close is None or close <= 0:
                continue
            by_ticker[ticker] = {
                "date": target_date,
                "close": close,
                "change_pct": _safe_number(row.get("등락률")),
                "volume": _safe_number(row.get("거래량")),
                "turnover_krw": _safe_number(row.get("거래대금")),
                "market_cap_krw": _safe_number(row.get("시가총액")),
                "market": market,
            }
    for ticker, snapshot in by_ticker.items():
        rows = history.setdefault(ticker, [])
        rows[:] = [x for x in rows if x.get("date") != target_date]
        rows.append(snapshot)
        rows.sort(key=lambda x: x.get("date") or "")
        history[ticker] = rows[-HISTORY_LIMIT:]
    return history, by_ticker


def calculate_stock_signal(history_rows):
    rows = sorted(history_rows or [], key=lambda x: x.get("date") or "")
    if not rows:
        return {"status": "가격자료 없음", "return_5d_pct": None, "return_20d_pct": None,
                "volume_ratio_20d": None, "turnover_ratio_20d": None, "signal": "자료 부족"}
    current = rows[-1]
    if len(rows) < MIN_HISTORY:
        return {"status": "20거래일 자료 축적 중", "return_5d_pct": None, "return_20d_pct": None,
                "volume_ratio_20d": None, "turnover_ratio_20d": None, "signal": "자료 축적 중"}
    base5 = rows[-6]
    base20 = rows[-21]
    ret5 = (current["close"] / base5["close"] - 1) * 100 if base5.get("close") else None
    ret20 = (current["close"] / base20["close"] - 1) * 100 if base20.get("close") else None
    prior = rows[-21:-1]
    volumes = [x.get("volume") for x in prior if x.get("volume") is not None and x.get("volume") >= 0]
    turnovers = [x.get("turnover_krw") for x in prior if x.get("turnover_krw") is not None and x.get("turnover_krw") >= 0]
    avg_volume = sum(volumes) / len(volumes) if volumes else None
    avg_turnover = sum(turnovers) / len(turnovers) if turnovers else None
    volume_ratio = current.get("volume") / avg_volume if avg_volume and current.get("volume") is not None else None
    turnover_ratio = current.get("turnover_krw") / avg_turnover if avg_turnover and current.get("turnover_krw") is not None else None
    signal = "뚜렷한 가격·거래활동 신호 없음"
    if ret20 is not None and ret5 is not None and volume_ratio is not None:
        if ret20 <= -15 and ret5 <= -5 and volume_ratio >= 1.5:
            signal = "하락·거래량 급증 점검"
        elif ret20 >= 15 and ret5 >= 3 and volume_ratio >= 1.5:
            signal = "상승·거래량 급증 관찰"
    return {
        "status": "분석 가능", "return_5d_pct": round(ret5, 2) if ret5 is not None else None,
        "return_20d_pct": round(ret20, 2) if ret20 is not None else None,
        "volume_ratio_20d": round(volume_ratio, 2) if volume_ratio is not None else None,
        "turnover_ratio_20d": round(turnover_ratio, 2) if turnover_ratio is not None else None,
        "signal": signal,
    }


def _company_signal_sort_key(row):
    """Order by observed company signal, never by ETF holding weight."""
    signal = row.get("signal")
    if signal == "하락·거래량 급증 점검":
        priority = 0
    elif signal == "상승·거래량 급증 관찰":
        priority = 1
    elif signal in ("자료 부족", "자료 축적 중"):
        priority = 3
    else:
        priority = 2
    try:
        magnitude = abs(float(row.get("return_20d_pct") or 0))
    except (TypeError, ValueError):
        magnitude = 0
    try:
        activity = float(row.get("volume_ratio_20d") or 0)
    except (TypeError, ValueError):
        activity = 0
    return (priority, -magnitude, -activity, str(row.get("ticker") or ""))


def build_company_market_signals(queue, history):
    """Create one stock-first list across ETFs; weights are exposure context only."""
    companies = []
    for company in queue or []:
        ticker = str(company.get("ticker") or "")
        signal = calculate_stock_signal((history or {}).get(ticker, []))
        if signal["signal"] == "하락·거래량 급증 점검":
            priority_label = "위기 우선확인"
        elif signal["signal"] == "상승·거래량 급증 관찰":
            priority_label = "기회 후보 확인"
        elif signal["signal"] in ("자료 부족", "자료 축적 중"):
            priority_label = "자료 축적 중"
        else:
            priority_label = "일반 관찰"
        exposures = [
            {"etf_ticker": str(etf), "weight_pct": round(float(weight), 2)}
            for etf, weight in sorted((company.get("etf_weights") or {}).items())
        ]
        companies.append({
            "ticker": ticker,
            "name": company.get("name") or ticker,
            "isin": company.get("isin"),
            "market": company.get("market"),
            "price_data_as_of": max((x.get("date") for x in (history or {}).get(ticker, [])), default=None),
            "investigation_priority": priority_label,
            "signal_source": "KRX 일별 가격·거래량·거래대금",
            "etf_exposures": exposures,
            "etf_exposure_is_context_only": True,
            **signal,
        })
    return sorted(companies, key=_company_signal_sort_key)


def build_etf_market_signals(holdings_cache, stock_master, history):
    queue, etf_weights = build_constituent_queue(holdings_cache, stock_master)
    company_rows = build_company_market_signals(queue, history)
    company_by_ticker = {row["ticker"]: row for row in company_rows}
    results = {}
    for etf_ticker, weights in etf_weights.items():
        rows = []
        domestic_weight = sum(weights.values())
        analyzed_weight = risk_weight = opportunity_weight = 0.0
        for ticker, weight in weights.items():
            company = company_by_ticker.get(ticker, {"ticker": ticker, "name": ticker})
            signal = {k: company.get(k) for k in (
                "status", "return_5d_pct", "return_20d_pct", "volume_ratio_20d",
                "turnover_ratio_20d", "signal", "investigation_priority", "price_data_as_of"
            )}
            if signal.get("status") == "분석 가능":
                analyzed_weight += weight
            if signal.get("signal") == "하락·거래량 급증 점검":
                risk_weight += weight
            elif signal.get("signal") == "상승·거래량 급증 관찰":
                opportunity_weight += weight
            rows.append({
                "ticker": ticker, "name": company.get("name", ticker),
                "weight_pct": round(weight, 2), **signal,
            })
        if domestic_weight <= 0:
            status = "국내 주식 편입자료 없음"
        elif analyzed_weight / domestic_weight * 100 < 50:
            status = "주가·거래활동 이력 축적 중"
        elif risk_weight >= 20 and opportunity_weight >= 20:
            status = "편입기업 가격 신호 혼재"
        elif risk_weight >= 20:
            status = "편입기업 하락·거래량 급증"
        elif opportunity_weight >= 20:
            status = "편입기업 상승·거래량 급증"
        else:
            status = "뚜렷한 가격·거래활동 신호 없음"
        results[etf_ticker] = {
            "status": status,
            "as_of": max((row.get("date") for ticker in weights for row in (history or {}).get(ticker, [])), default=None),
            "domestic_weight_pct": round(domestic_weight, 2),
            "analyzed_weight_pct": round(analyzed_weight, 2),
            "coverage_pct": round(analyzed_weight / domestic_weight * 100, 2) if domestic_weight else None,
            "risk_weight_pct": round(risk_weight, 2),
            "opportunity_weight_pct": round(opportunity_weight, 2),
            "companies": sorted(rows, key=lambda x: _company_signal_sort_key(x)) ,
            "interpretation": "편입기업 신호를 ETF 노출로 요약한 참고 정보이며 비중축소·매도 지시가 아님",
            "decision_effect": "종목 조사 우선순위만 변경; 매수·축소·매도 판정은 변경하지 않음",
            "investor_net_buy_status": "KRX 일별 시세 API에 외국인·기관 순매수 필드가 없어 별도 공식 수급원천 연결 전까지 미확보",
        }
    return results



def _investor_net_buy_status_text(flow_data=None):
    flow = flow_data if isinstance(flow_data, dict) else _load(INVESTOR_FLOW_PATH, {})
    if flow.get("status") in ("success", "success_with_warnings") and flow.get("stock_count", 0) > 0:
        d = flow.get("date_used") or "기준일 미상"
        kst = flow.get("collected_at_kst") or ""
        kst_part = f" · 수집 {kst}" if kst else ""
        return (
            f"KRX 공식 외국인·기관 순매수 확보 ({d} 기준, 전 국내주식 {flow['stock_count']}종목"
            f" · ETF {flow.get('etf_flow_count', 0)}종목{kst_part})"
        )
    return "KRX 일별 시세 API에 외국인·기관 순매수 필드가 없어 별도 공식 수급원천 연결 전까지 미확보"

def main():
    holdings_cache = _load(HOLDINGS_PATH, {"holdings": {}})
    stock_master = _load(MASTER_PATH, {"stocks": []})
    etf_master = _load(ETF_MASTER_PATH, {})
    target_date = str(etf_master.get("date_used") or "")[:10].replace("-", "")
    history = _load(HISTORY_PATH, {})
    flow_data = _load(INVESTOR_FLOW_PATH, {})
    now_utc = datetime.now(timezone.utc)
    collected_kst = now_utc.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")
    queue, _ = build_constituent_queue(holdings_cache, stock_master)
    if not any(verified_fund_holdings(x) for x in (holdings_cache.get("holdings") or {}).values()):
        report = {"timestamp": now_utc.isoformat(), "collected_at_kst": collected_kst, "status": "waiting_for_verified_holdings",
                  "target_date": target_date or None, "verified_stock_count": 0, "current_quote_count": 0,
                  "companies": [], "results": {},
                  "company_signal_counts": {"risk": 0, "opportunity": 0, "other": 0},
                  "investor_net_buy_status": _investor_net_buy_status_text(flow_data), "krx_investor_flow_date": flow_data.get("date_used"), "krx_investor_flow_collected_at_kst": flow_data.get("collected_at_kst")}
        _save(OUTPUT_PATH, report)
        print(json.dumps({k: report[k] for k in ("status", "verified_stock_count")}, ensure_ascii=False))
        return
    if not target_date or not stock_master.get("stocks"):
        report = {"timestamp": datetime.now(timezone.utc).isoformat(), "status": "stock_master_missing",
                  "target_date": target_date or None, "verified_stock_count": len(queue), "results": {}}
        _save(OUTPUT_PATH, report)
        print(json.dumps({k: report[k] for k in ("status", "verified_stock_count")}, ensure_ascii=False))
        return
    market_frames, errors = {}, []
    markets_needed = sorted({x["market"] for x in queue if x.get("market") in MARKETS})
    for market in markets_needed:
        try:
            market_frames[market] = fetch_stock_daily_trade(market, target_date)
        except Exception as exc:
            errors.append({"market": market, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
    history, current = update_history(history, market_frames, queue, target_date)
    _save(HISTORY_PATH, history)
    company_rows = build_company_market_signals(queue, history)
    results = build_etf_market_signals(holdings_cache, stock_master, history)
    report = {
        "timestamp": now_utc.isoformat(),
        "collected_at_kst": collected_kst,
        "status": "source_unavailable" if errors and not current else "source_unavailable" if not current else "success_with_warnings" if errors else "success",
        "target_date": target_date, "verified_stock_count": len(queue),
        "current_quote_count": len(current), "errors": errors,
        "companies": company_rows, "results": results,
        "company_signal_counts": {
            "risk": sum(1 for x in company_rows if x["signal"] == "하락·거래량 급증 점검"),
            "opportunity": sum(1 for x in company_rows if x["signal"] == "상승·거래량 급증 관찰"),
            "other": sum(1 for x in company_rows if x["signal"] not in ("하락·거래량 급증 점검", "상승·거래량 급증 관찰")),
        },
        "investor_net_buy_status": _investor_net_buy_status_text(flow_data),
        "krx_investor_flow_date": flow_data.get("date_used"),
        "krx_investor_flow_collected_at_kst": flow_data.get("collected_at_kst"),
    }
    _save(OUTPUT_PATH, report)
    print(json.dumps({k: report[k] for k in ("status", "target_date", "verified_stock_count", "current_quote_count", "errors")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
