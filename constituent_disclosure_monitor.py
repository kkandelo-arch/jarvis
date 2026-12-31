"""Monitor recent DART material disclosures for verified ETF constituent companies.

Only companies mapped from complete, source-verified FUND_HOLDINGS are queried.
The filing title is a triage signal, never an automatic buy/sell instruction.
"""
import json
from zoneinfo import ZoneInfo
import os
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

API_URL = "https://opendart.fss.or.kr/api/list.json"
SCORES_PATH = Path("data/dart_smart_scores.json")
CACHE_PATH = Path("data/constituent_disclosures_cache.json")
OUTPUT_PATH = Path("data/constituent_disclosures.json")
ETFRO_PATH = Path("data/etfro_holdings.json")
KST = timezone(timedelta(hours=9))
MAX_COMPANIES = 100
LOOKBACK_DAYS = 90
CACHE_DAYS = 1
REQUEST_DELAY = 0.15
TIMEOUT = 15

RISK_TERMS = (
    "횡령", "배임", "회생절차", "파산", "부도", "영업정지",
    "감사의견 거절", "감사의견 한정", "상장폐지", "관리종목",
    "불성실공시", "공급계약 해지", "계약 해지", "소송 등의 제기",
    "중요한 소송", "채무불이행",
)
FINANCING_TERMS = (
    "유상증자", "제3자배정", "전환사채", "신주인수권부사채",
    "교환사채", "주식관련사채", "단기차입금 증가", "담보제공",
    "최대주주 변경",
)
OPPORTUNITY_TERMS = (
    "단일판매", "공급계약 체결", "신규시설투자", "시설투자",
    "자사주 취득", "자기주식 취득", "자기주식 소각",
    "임상시험", "품목허가", "기술이전",
)

VALID_HOLDINGS_TYPES = {
    "FUND_HOLDINGS", "ACTUAL_FUND_HOLDINGS",
    "OFFICIAL_FUND_HOLDINGS", "ISSUER_HOLDINGS",
}


def classify_disclosure_title(title):
    text = str(title or "").strip()
    if not text:
        return {"category": "기타", "matched_terms": []}
    risk = [term for term in RISK_TERMS if term in text]
    if risk:
        return {"category": "위험 점검", "matched_terms": risk}
    financing = [term for term in FINANCING_TERMS if term in text]
    if financing:
        return {"category": "자금조달·희석 점검", "matched_terms": financing}
    opportunity = [term for term in OPPORTUNITY_TERMS if term in text]
    if opportunity:
        return {"category": "사업기회 후보", "matched_terms": opportunity}
    return {"category": "일반 공시", "matched_terms": []}


def verified_etf_holdings(entry):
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
        str(composition or "").upper() in VALID_HOLDINGS_TYPES
        and full_list is True and as_of and source
        and "원천 미기록" not in source and coverage >= 99
        and weight_source in {"COMPST_RTO", "VALU_AMT", "ISSUER_WEIGHT"}
    )


def holdings_mapping_coverage(holdings_cache, corp_map):
    mapping = (corp_map or {}).get("mapping", corp_map or {})
    holdings = (holdings_cache or {}).get("holdings", holdings_cache or {})
    verified_etfs = 0
    total_rows = 0
    mapped_rows = 0
    unmapped = []
    for entry in holdings.values():
        if not verified_etf_holdings(entry):
            continue
        verified_etfs += 1
        for item in entry.get("items") or []:
            if not isinstance(item, (list, tuple)) or not item:
                continue
            stock_code = str(item[0] or "").strip().zfill(6)
            total_rows += 1
            info = mapping.get(stock_code) or {}
            corp_code = str(info.get("corp_code") or "")
            if len(corp_code) == 8 and corp_code.isdigit():
                mapped_rows += 1
            elif stock_code and stock_code not in unmapped:
                unmapped.append(stock_code)
    return {
        "verified_etf_count": verified_etfs,
        "verified_constituent_rows": total_rows,
        "dart_mapped_rows": mapped_rows,
        "dart_unmapped_rows": max(0, total_rows - mapped_rows),
        "dart_mapping_coverage_pct": round(mapped_rows / total_rows * 100, 1) if total_rows else None,
        "unmapped_stock_codes_sample": unmapped[:30],
    }


def build_company_queue(holdings_cache, corp_map, portfolio_tickers=None, limit=MAX_COMPANIES):
    """Build the disclosure queue from complete, source-verified holdings, not DART-scored subsets."""
    portfolio_tickers = {str(x) for x in (portfolio_tickers or [])}
    mapping = (corp_map or {}).get("mapping", corp_map or {})
    holdings = (holdings_cache or {}).get("holdings", holdings_cache or {})
    companies = {}
    for etf_ticker, entry in holdings.items():
        if not verified_etf_holdings(entry):
            continue
        for item in entry.get("items") or []:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            stock_code = str(item[0] or "").strip().zfill(6)
            try:
                weight = float(item[1] or 0)
            except (TypeError, ValueError):
                continue
            info = mapping.get(stock_code) or {}
            corp_code = str(info.get("corp_code") or "").strip().zfill(8)
            if len(corp_code) != 8 or not corp_code.isdigit() or weight <= 0:
                continue
            row = companies.setdefault(corp_code, {
                "corp_code": corp_code, "stock_code": stock_code,
                "corp_name": info.get("corp_name") or (entry.get("names") or {}).get(stock_code) or stock_code,
                "aggregate_weight": 0.0, "etf_tickers": [], "priority_holding": False,
            })
            row["aggregate_weight"] += weight
            if str(etf_ticker) not in row["etf_tickers"]:
                row["etf_tickers"].append(str(etf_ticker))
            if str(etf_ticker) in portfolio_tickers:
                row["priority_holding"] = True
    rows = list(companies.values())
    # Aggregate ETF weight is retained as exposure context, never used to rank
    # a company's disclosure importance or imply an investment action.
    rows.sort(key=lambda x: (not x["priority_holding"], x["corp_code"]))
    return rows if limit is None else select_company_batch(rows, limit, rotation=0)


def select_company_batch(companies, limit=MAX_COMPANIES, rotation=0):
    """Select a rotating company batch without ranking by aggregate ETF weight."""
    rows = list(companies or [])
    limit = max(0, int(limit))
    if limit == 0 or not rows:
        return []

    priority = sorted(
        (x for x in rows if x.get("priority_holding")),
        key=lambda x: str(x.get("corp_code") or ""),
    )
    other = sorted(
        (x for x in rows if not x.get("priority_holding")),
        key=lambda x: str(x.get("corp_code") or ""),
    )

    def rotated(items, count, start):
        if not items or count <= 0:
            return []
        start = (int(start) * max(1, count)) % len(items)
        ordered = items[start:] + items[:start]
        return ordered[:count]

    if len(priority) >= limit:
        return rotated(priority, limit, rotation)
    selected = priority
    remaining = limit - len(selected)
    return selected + rotated(other, remaining, rotation)



def _cache_fresh(entry, today):
    try:
        checked = date.fromisoformat(str(entry.get("checked_at"))[:10])
        return 0 <= (today - checked).days < CACHE_DAYS
    except (TypeError, ValueError):
        return False


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def fetch_company_disclosures(corp_code, corp_name, api_key, today=None, session=requests):
    today = today or datetime.now(ZoneInfo("Asia/Seoul")).date()
    start = today - timedelta(days=LOOKBACK_DAYS)
    params = {
        "crtfc_key": api_key,
        "corp_code": corp_code,
        "bgn_de": start.strftime("%Y%m%d"),
        "end_de": today.strftime("%Y%m%d"),
        "last_reprt_at": "Y",
        "sort": "date",
        "sort_mth": "desc",
        "page_no": "1",
        "page_count": "100",
    }
    response = session.get(API_URL, params=params, timeout=TIMEOUT)
    payload = response.json()
    status = str(payload.get("status") or "")
    if status == "013":
        return {"corp_code": corp_code, "corp_name": corp_name, "status": "정상·공시 없음", "disclosures": []}
    if status != "000":
        raise RuntimeError(f"DART {status}: {payload.get('message', '')}")
    disclosures = []
    for item in payload.get("list", []):
        title = str(item.get("report_nm") or "")
        classified = classify_disclosure_title(title)
        if classified["category"] == "일반 공시":
            continue
        receipt = str(item.get("rcept_no") or "")
        disclosures.append({
            "corp_code": corp_code,
            "corp_name": item.get("corp_name") or corp_name,
            "stock_code": str(item.get("stock_code") or "").zfill(6),
            "report_nm": title,
            "rcept_dt": item.get("rcept_dt"),
            "rcept_no": receipt,
            "category": classified["category"],
            "matched_terms": classified["matched_terms"],
            "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}" if receipt else None,
            "review_status": "원문 확인 필요",
        })
    return {
        "corp_code": corp_code, "corp_name": corp_name,
        "status": "정상", "disclosures": disclosures,
    }



def build_etfro_fallback_company_queue(etfro_data, corp_map, portfolio_tickers=None, limit=MAX_COMPANIES):
    """KRX 공식 PDF 미확보 시 ETFRO 전체 구성종목(full_list=True) 기반 국내 편입기업 보조 감시 큐를 생성한다."""
    portfolio_tickers = {str(t) for t in (portfolio_tickers or [])}
    mapping = (corp_map or {}).get("mapping", corp_map or {})
    records = (etfro_data or {}).get("records") or {}
    if not isinstance(records, dict):
        return [], {"etfro_etf_count": 0, "etfro_mapped_companies": 0}
    companies = {}
    etf_count = 0
    for etf_ticker, rec in records.items():
        if rec.get("status") != "OK" or rec.get("full_list") is not True:
            continue
        etf_count += 1
        for item in rec.get("rows") or []:
            stock_code = str(item.get("code") or item.get("symbol") or "").strip().zfill(6)
            if len(stock_code) != 6 or not stock_code.isdigit():
                continue
            mapped = mapping.get(stock_code)
            if not mapped or not mapped.get("corp_code"):
                continue
            try:
                weight = float(item.get("weight_pct") or 0.0) / 100.0
            except (TypeError, ValueError):
                weight = 0.0
            if weight <= 0:
                continue
            corp_code = str(mapped["corp_code"]).zfill(8)
            row = companies.setdefault(corp_code, {
                "corp_code": corp_code,
                "corp_name": mapped.get("corp_name") or item.get("name") or stock_code,
                "stock_code": stock_code,
                "aggregate_weight": 0.0,
                "etf_tickers": [],
                "priority_holding": False,
                "holdings_source_mode": "etfro_full_list_reference",
            })
            row["aggregate_weight"] += weight
            if str(etf_ticker) not in row["etf_tickers"]:
                row["etf_tickers"].append(str(etf_ticker))
            if str(etf_ticker) in portfolio_tickers:
                row["priority_holding"] = True
    rows = list(companies.values())
    rows.sort(key=lambda x: (not x["priority_holding"], x["corp_code"]))
    stats = {"etfro_etf_count": etf_count, "etfro_mapped_companies": len(rows)}
    return (rows if limit is None else select_company_batch(rows, limit, rotation=0)), stats

def main():
    api_key = os.environ.get("DART_API_KEY")
    if not api_key:
        raise SystemExit("DART_API_KEY is required")
    holdings_cache = _load(Path("data/etf_holdings_cache.json"), {"holdings": {}})
    corp_map = _load(Path("data/dart_corp_map.json"), {"mapping": {}})
    portfolio = _load(Path("data/holdings.json"), [])
    portfolio_tickers = [x.get("ticker") for x in portfolio if x.get("ticker")]
    full_queue = build_company_queue(holdings_cache, corp_map, portfolio_tickers, limit=None)
    mapping_stats = holdings_mapping_coverage(holdings_cache, corp_map)
    holdings_source_mode = "verified_fund_holdings"
    etfro_fallback_stats = {"etfro_etf_count": 0, "etfro_mapped_companies": 0}
    if not full_queue:
        etfro_data = _load(ETFRO_PATH, {})
        etfro_queue, etfro_fallback_stats = build_etfro_fallback_company_queue(
            etfro_data, corp_map, portfolio_tickers, limit=None
        )
        if etfro_queue:
            full_queue = etfro_queue
            holdings_source_mode = "etfro_full_list_reference"
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    rotation_day = today.toordinal()
    queue = select_company_batch(full_queue, MAX_COMPANIES, rotation=rotation_day)
    cache = _load(CACHE_PATH, {"companies": {}}).get("companies", {})
    output = []
    queried = 0
    failures = []
    for company in queue:
        corp_code = company["corp_code"]
        cached = cache.get(corp_code)
        if cached and _cache_fresh(cached, today):
            result = dict(cached)
            result["cache_used"] = True
        else:
            try:
                result = fetch_company_disclosures(corp_code, company["corp_name"], api_key, today=today)
                result["checked_at"] = datetime.now(timezone.utc).isoformat()
                result["cache_used"] = False
                cache[corp_code] = result
                queried += 1
                time.sleep(REQUEST_DELAY)
            except Exception as exc:
                failures.append({"corp_code": corp_code, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
                if cached:
                    result = dict(cached)
                    result["cache_used"] = True
                    result["status"] = "이전 자료 사용 · 최신 조회 실패"
                else:
                    result = {"corp_code": corp_code, "corp_name": company["corp_name"],
                              "status": "조회 실패", "disclosures": [], "cache_used": False}
        result.update({
            "stock_code": company["stock_code"],
            "aggregate_weight": round(company["aggregate_weight"], 6),
            "etf_tickers": company["etf_tickers"],
            "priority_holding": company["priority_holding"],
        })
        output.append(result)
    _save(CACHE_PATH, {"updated_at": datetime.now(timezone.utc).isoformat(), "companies": cache})
    category_counts = {}
    for company in output:
        for disclosure in company.get("disclosures", []):
            category = disclosure["category"]
            category_counts[category] = category_counts.get(category, 0) + 1
    now_utc = datetime.now(timezone.utc)
    report = {
        "timestamp": now_utc.isoformat(),
        "collected_at_kst": now_utc.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST"),
        "holdings_source_mode": holdings_source_mode,
        "etfro_fallback_stats": etfro_fallback_stats,
        "source": "OpenDART 공시검색 API list.json",
        "lookback_days": LOOKBACK_DAYS,
        "max_companies": MAX_COMPANIES,
        "selection_policy": "보유 ETF 편입기업 우선, 이후 기업코드 기준 순환 수집; ETF 합산비중은 노출 참고값이며 공시 조사 우선순위에 사용하지 않음",
        "selection_rotation_day": rotation_day,
        "verified_company_universe": len(full_queue),
        "selected_company_count": len(queue),
        "monitored_corp_codes": [x["corp_code"] for x in queue],
        **mapping_stats,
        "queried_count": queried,
        "company_count": len(output),
        "disclosure_count": sum(len(x.get("disclosures", [])) for x in output),
        "category_counts": category_counts,
        "failures": failures,
        "status": ("waiting_for_verified_holdings" if (mapping_stats["verified_etf_count"] == 0 and holdings_source_mode != "etfro_full_list_reference")
                   else "waiting_for_dart_company_mapping" if not full_queue
                   else "success_with_warnings" if failures else "success"),
        "companies": output,
    }
    _save(OUTPUT_PATH, report)
    print(json.dumps({k: report[k] for k in ("status", "verified_company_universe", "queried_count", "disclosure_count", "category_counts", "failures")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
