"""DC 자비스 투자 행동 판정 엔진.

시장 위험과 개별 ETF 기회 점수를 분리한다. 결측 지표는 0점으로 취급하지 않고,
가용 지표의 원래 가중치만 재정규화한다. 목표 비중은 투자자 제약조건이 없으므로 임의 생성하지 않는다.
"""
import json
import os
from datetime import datetime, timezone, timedelta

# ETF 발굴 완료 후 DART 분석이 최신 투자 의견을 재생성하는 파이프라인 연계 버전.

OPPORTUNITY_WEIGHTS = {
    "momentum": 0.30,
    "band_52w": 0.15,
    "supply": 0.25,
    "dart": 0.20,
}
MIN_COVERAGE_PCT = 65
DART_MAX_AGE_DAYS = 14
DART_MIN_HOLDING_COVERAGE_PCT = 60
DART_MIN_SCORED_HOLDINGS = 2
NAV_PREMIUM_CAUTION_PCT = 1.0
NAV_PREMIUM_BLOCK_PCT = 3.0


def _number(value):
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def build_constituent_signal_summary(entry, disclosure_data=None, full_holdings=None, market_signal=None):
    """검증된 실제 보유종목의 기업별 실적·공시 근거를 보존하고 ETF 노출 통계를 참고용으로 집계."""
    entry = entry or {}
    valid_types = {"FUND_HOLDINGS", "ACTUAL_FUND_HOLDINGS", "OFFICIAL_FUND_HOLDINGS", "ISSUER_HOLDINGS"}
    as_of = entry.get("holdings_as_of")
    source = str(entry.get("holdings_source") or "")
    verified = bool(str(entry.get("holdings_composition_type") or "").upper() in valid_types
        and entry.get("holdings_full_list") is True and as_of and source
        and "원천 미기록" not in source
        and _number(entry.get("holdings_weight_coverage_pct")) is not None
        and float(entry.get("holdings_weight_coverage_pct")) >= 99
        and entry.get("holdings_weight_source") in {"COMPST_RTO", "VALU_AMT", "ISSUER_WEIGHT"})
    if not verified:
        return {"verified": False, "not_applicable": False, "status": "실제 편입자료 검증 대기",
            "reason": "구성종목 원천·기준일·전체성·비중이 검증되지 않아 기업 실적·공시 신호를 ETF 판정에 반영하지 않습니다.",
            "as_of": as_of, "risk_weight_pct": None, "opportunity_weight_pct": None,
            "analyzed_weight_pct": 0, "scored_company_count": 0, "risk_companies": [],
            "opportunity_companies": [], "disclosure_items": [],
            "disclosure_status": "실제 편입자료 검증 후 공시 수집",
            "stock_market_signals": {"status": "실제 편입자료 검증 후 수집"}}
    if entry.get("dart_applicable") is False:
        return {"verified": True, "not_applicable": True, "status": "기업 실적 분석 비적용",
            "reason": "검증된 기초자산은 확인됐으나 기업 재무분석 대상 자산이 아닙니다.",
            "as_of": as_of, "risk_weight_pct": 0, "opportunity_weight_pct": 0,
            "analyzed_weight_pct": 0, "scored_company_count": 0, "risk_companies": [],
            "opportunity_companies": [], "disclosure_items": [],
            "disclosure_status": "기업 공시 분석 비적용",
            "stock_market_signals": {"status": "기초자산 유형별 별도 지표 필요"}}

    disclosure_map = {str(x.get("corp_code")): x.get("disclosures", [])
        for x in (disclosure_data or {}).get("companies", []) if x.get("corp_code")}
    risk_weight = opportunity_weight = analyzed_weight = 0.0
    risk_companies, opportunity_companies, disclosure_items = [], [], []
    risk_codes, financing_codes, opportunity_codes = set(), set(), set()
    companies = full_holdings if full_holdings is not None else (entry.get("holdings") or [])
    for company in companies:
        weight = _number(company.get("weight"))
        if weight is None or weight <= 0:
            continue
        weight_pct = weight * 100 if weight <= 1.000001 else weight
        corp_code = str(company.get("corp_code") or "")
        for disclosure in disclosure_map.get(corp_code, []):
            disclosure_items.append({
                "corp_name": company.get("corp_name") or disclosure.get("corp_name"),
                "stock_code": company.get("stock_code"),
                "corp_code": corp_code or None,
                "weight_pct": round(weight_pct, 2),
                "category": disclosure.get("category"),
                "report_nm": disclosure.get("report_nm"),
                "rcept_dt": disclosure.get("rcept_dt"),
                "url": disclosure.get("url"),
                "review_status": disclosure.get("review_status", "원문 확인 필요"),
            })
            if disclosure.get("category") == "위험 점검":
                risk_codes.add(corp_code)
            elif disclosure.get("category") == "자금조달·희석 점검":
                financing_codes.add(corp_code)
            elif disclosure.get("category") == "사업기회 후보":
                opportunity_codes.add(corp_code)

        if not company.get("fresh_for_scoring") or company.get("data_quality_status") != "검증 통과":
            continue
        metrics = company.get("metrics") or {}
        revenue = _number(metrics.get("revenue_growth_pct"))
        operating = _number(metrics.get("operating_profit_growth_pct"))
        net_income = _number(metrics.get("net_income_growth_pct"))
        op_margin = _number(metrics.get("operating_margin_pct"))
        debt_ratio = _number(metrics.get("debt_ratio_pct"))
        current_ratio = _number(metrics.get("current_ratio_pct"))
        analyzed_weight += weight_pct
        negative = ((revenue is not None and operating is not None and revenue < 0 and operating < 0)
            or (operating is not None and net_income is not None and operating <= -30 and net_income < 0)
            or (op_margin is not None and op_margin < 0))
        balance_stress = debt_ratio is not None and debt_ratio >= 500 and current_ratio is not None and current_ratio < 100
        positive = (revenue is not None and operating is not None and net_income is not None
            and revenue >= 15 and operating >= 20 and net_income > 0 and (op_margin is None or op_margin > 0))
        row = {"corp_name": company.get("corp_name") or company.get("stock_code"),
            "stock_code": company.get("stock_code"), "corp_code": corp_code or None,
            "weight_pct": round(weight_pct, 2),
            "revenue_growth_pct": revenue, "operating_profit_growth_pct": operating,
            "net_income_growth_pct": net_income, "operating_margin_pct": op_margin,
            "debt_ratio_pct": debt_ratio, "current_ratio_pct": current_ratio,
            "financial_quality_score": _number(company.get("financial_quality_score")),
            "filing_date": company.get("filing_date"), "source_period": company.get("source_period")}
        if negative or balance_stress:
            risk_weight += weight_pct
            row["signal"] = "실적 악화" if negative else "재무 부담"
            risk_companies.append(row)
        elif positive:
            opportunity_weight += weight_pct
            row["signal"] = "실적 개선"
            opportunity_companies.append(row)

    def company_signal_strength(row):
        values = [_number(row.get(key)) for key in (
            "revenue_growth_pct", "operating_profit_growth_pct", "net_income_growth_pct"
        )]
        values = [value for value in values if value is not None]
        if row.get("signal") == "재무 부담":
            debt = _number(row.get("debt_ratio_pct")) or 0
            current = _number(row.get("current_ratio_pct"))
            return max(0, debt - 500) + max(0, 100 - (current if current is not None else 100))
        if row.get("signal") == "실적 개선":
            return sum(max(0, value) for value in values)
        return sum(max(0, -value) for value in values)

    # 개별 종목은 실적 악화/개선의 강도로 정렬한다. ETF 편입비중으로
    # 상위 종목을 자르거나 위험·기회 조사 순위를 결정하지 않는다.
    top = lambda rows: sorted(
        rows,
        key=lambda x: (company_signal_strength(x), str(x.get("stock_code") or "")),
        reverse=True,
    )
    company_weights = {str(x.get("corp_code")): (_number(x.get("weight")) or 0) * (100 if (_number(x.get("weight")) or 0) <= 1.000001 else 1)
        for x in companies if x.get("corp_code")}
    mapped_company_count = sum(1 for x in companies if x.get("corp_code")) if full_holdings is not None else None
    mapping_coverage_pct = round(mapped_company_count / len(companies) * 100, 1) if full_holdings is not None and companies else None
    monitored_codes = set((disclosure_data or {}).get("monitored_corp_codes") or [
        x.get("corp_code") for x in (disclosure_data or {}).get("companies", []) if x.get("corp_code")
    ])
    mapped_codes = {str(x.get("corp_code")) for x in companies if x.get("corp_code")}
    disclosure_coverage_pct = round(len(mapped_codes & monitored_codes) / len(mapped_codes) * 100, 1) if mapped_codes else None
    disclosure_risk = sum(company_weights.get(code, 0) for code in risk_codes)
    financing_watch = sum(company_weights.get(code, 0) for code in financing_codes)
    disclosure_opportunity = sum(company_weights.get(code, 0) for code in opportunity_codes)
    risk_pct, opportunity_pct, analyzed_pct = round(risk_weight, 2), round(opportunity_weight, 2), round(analyzed_weight, 2)
    if analyzed_pct < 50: status = "기업 실적 커버리지 부족"
    elif risk_pct >= 20 and opportunity_pct >= 20: status = "편입기업 실적 혼재"
    elif risk_pct >= 20: status = "편입기업 실적 위험"
    elif opportunity_pct >= 20: status = "편입기업 실적 개선"
    else: status = "뚜렷한 실적 신호 없음"
    disclosure_status = "DART 주요공시 수집 대기"
    if disclosure_data:
        if disclosure_data.get("status") == "waiting_for_verified_holdings":
            disclosure_status = "실제 편입자료 검증 후 공시 수집"
        elif disclosure_data.get("status") == "waiting_for_dart_company_mapping":
            disclosure_status = "DART 기업코드 매핑 보완 필요"
        elif disclosure_items:
            disclosure_status = f"DART 주요공시 {len(disclosure_items)}건 · 원문 확인 필요"
        elif disclosure_data.get("failures"):
            disclosure_status = "공시 일부 조회 실패 · 확인 필요"
        elif disclosure_coverage_pct is not None and disclosure_coverage_pct < 100:
            disclosure_status = f"DART 공시감시 커버리지 {disclosure_coverage_pct}% · 미조회 기업 있음"
        else:
            disclosure_status = "최근 주요공시 신호 없음"
    return {"verified": True, "not_applicable": False, "status": status,
        "reason": "기업별 실적·공시 근거를 보존했습니다. 편입비중 가중치는 ETF 노출 참고값이며 개별 종목 조사 우선순위의 기준이 아닙니다.",
        "weight_is_context_only": True,
        "as_of": as_of, "risk_weight_pct": risk_pct, "opportunity_weight_pct": opportunity_pct,
        "analyzed_weight_pct": analyzed_pct,
        "scored_company_count": sum(1 for x in companies if x.get("fresh_for_scoring") and x.get("data_quality_status") == "검증 통과"),
        "risk_companies": top(risk_companies), "opportunity_companies": top(opportunity_companies),
        "disclosure_risk_weight_pct": round(disclosure_risk, 2),
        "financing_watch_weight_pct": round(financing_watch, 2),
        "disclosure_opportunity_weight_pct": round(disclosure_opportunity, 2),
        "dart_mapping_coverage_pct": mapping_coverage_pct,
        "dart_mapped_company_count": mapped_company_count,
        "constituent_company_count": len(companies) if full_holdings is not None else entry.get("holdings_count"),
        "disclosure_coverage_pct": disclosure_coverage_pct,
        "disclosure_items": sorted(
            disclosure_items,
            key=lambda x: (
                x.get("rcept_dt") or "",
                {"위험 점검": 3, "자금조달·희석 점검": 2, "사업기회 후보": 1}.get(x.get("category"), 0),
                x.get("corp_name") or "",
            ),
            reverse=True,
        )[:50],
        "disclosure_status": disclosure_status,
        "stock_market_signals": market_signal or {"status": "국내 편입기업 주가·거래활동 자료 수집 대기",
            "investor_net_buy_status": "외국인·기관 순매수 원천 미연결"}}


def calculate_opportunity(item):
    """Legacy discovery schema를 호환하면서 시장위험·백테스트를 기회점수에서 제외."""
    c = item.get("components") or {}
    metrics = {
        "momentum": _number(c.get("momentum_score")) if _number(c.get("momentum_20d_pct")) is not None else None,
        "band_52w": (_number(c.get("band_score")) if _number(c.get("band_position_pct")) is not None
                     else (_number(c.get("momentum_60d_score")) if _number(c.get("momentum_60d_pct")) is not None else None)),
        "supply": _number(c.get("fund_flow_score") if c.get("fund_flow_score") is not None else c.get("supply_score"))
            if (c.get("fund_flow_net_eok") is not None or c.get("supply_net_eok") is not None) else None,
        "dart": _number(c.get("smart_score")) if c.get("dart_holdings_verified") and c.get("smart_score_available") and _number(c.get("dart_coverage_pct")) is not None and _number(c.get("dart_coverage_pct")) >= DART_MIN_HOLDING_COVERAGE_PCT and int(c.get("dart_scored_holdings_count") or 0) >= DART_MIN_SCORED_HOLDINGS else None,
    }
    available = {k: v for k, v in metrics.items() if v is not None}
    weight = sum(OPPORTUNITY_WEIGHTS[k] for k in available)
    coverage = round(weight / sum(OPPORTUNITY_WEIGHTS.values()) * 100)
    trend_basis = ("52주 고저점 위치" if _number(c.get("band_position_pct")) is not None
                   else ("60거래일 추세 대체" if _number(c.get("momentum_60d_pct")) is not None else None))
    if coverage < MIN_COVERAGE_PCT or not available:
        return {
            "score": None, "coverage_pct": coverage, "status": "판단보류",
            "missing": [k for k, v in metrics.items() if v is None],
            "trend_basis": trend_basis,
        }
    score = round(sum(available[k] * OPPORTUNITY_WEIGHTS[k] for k in available) / weight)
    return {
        "score": score, "coverage_pct": coverage,
        "status": "정상" if coverage == 100 else "부분수집",
        "missing": [k for k, v in metrics.items() if v is None],
        "trend_basis": trend_basis,
    }


def action_display_label(action):
    """Translate internal rule codes into plain-language labels for the app."""
    return {
        "매수 검토": "신규 매수 후보",
        "분할 매수 검토": "나눠서 진입 검토",
        "매수 대기": "지금은 매수 대기",
        "관망": "추가 관찰",
        "신규 투자 제외": "현재 후보에서 제외",
        "비중 확대 검토": "추가 매수 검토",
        "보유 유지": "계속 보유",
        "비중 축소 검토": "일부 축소 검토",
        "매도 검토": "매도 여부 점검",
        "판단보류": "자료 부족 · 판단 보류",
    }.get(action, action or "판정 자료 없음")


def classify_opportunity_action(item, market_risk_score):
    """ETF 가격·수급과 검증된 기초기업 실적을 함께 확인해 신규 기회를 판정."""
    calc = calculate_opportunity(item)
    if calc["score"] is None:
        return {**calc, "action": "판단보류", "reason": "기회지표 데이터 충족률이 기준 미달입니다."}
    c = item.get("components") or {}
    score = calc["score"]
    mom = _number(c.get("momentum_20d_pct"))
    supply = _number(c.get("fund_flow_net_eok") if c.get("fund_flow_net_eok") is not None else c.get("supply_net_eok"))
    risk = _number(market_risk_score)
    premium = _number(c.get("premium_discount_pct"))
    signals = c.get("constituent_signals") or {}
    company_support = bool(signals.get("verified") and (signals.get("not_applicable") or (signals.get("opportunity_weight_pct") or 0) >= 20))
    if risk is not None and risk >= 80:
        action, reason = "매수 대기", "개별 ETF 신호와 별개로 시장 위험도가 높아 신규 진입을 대기합니다."
    elif premium is not None and premium >= NAV_PREMIUM_BLOCK_PCT:
        action, reason = "매수 대기", f"NAV 대비 프리미엄이 {premium:.2f}%로 높아 현재 가격의 추격매수를 보류합니다."
    elif score >= 75 and (mom is None or mom >= 0) and (supply is None or supply > 0):
        if not company_support:
            action, reason = "관망", "ETF 가격·수급은 양호하지만 실제 편입기업의 실적 개선이 검증되지 않았습니다. 기업 실적과 주요공시를 확인한 뒤 신규 진입을 재평가합니다."
        elif (risk is not None and risk >= 55) or (premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT):
            action, reason = "분할 매수 검토", "편입기업 실적과 ETF 수급·추세가 양호하지만 시장 위험 또는 NAV 괴리가 있어 분할 접근을 검토합니다."
        else:
            action, reason = "매수 검토", "실제 편입기업의 실적 개선과 ETF 자체의 가격·수급 신호가 함께 양호합니다."
    elif score >= 60:
        action, reason = "매수 대기", "관심을 유지하되 ETF 수급·추세와 편입기업 실적·공시의 추가 확인이 필요합니다."
    elif score >= 45:
        action, reason = "관망", "현재 기회 신호가 충분히 강하지 않습니다."
    else:
        action, reason = "신규 투자 제외", "현재 지표 조합에서 신규 투자 매력이 낮습니다."
    return {**calc, "action": action, "reason": reason}


def classify_holding_action(item, opportunity):
    """보유 판단은 ETF 자체와 검증된 기초기업의 동시 악화 여부로 결정한다."""
    if opportunity["score"] is None:
        return {**opportunity, "action": "판단보류", "reason": "종목 분석 데이터가 부족합니다. 자료 확보 전 매도·축소 판단을 보류합니다."}
    c = item.get("components") or {}
    score = opportunity["score"]
    mom = _number(c.get("momentum_20d_pct"))
    supply = _number(c.get("fund_flow_net_eok") if c.get("fund_flow_net_eok") is not None else c.get("supply_net_eok"))
    premium = _number(c.get("premium_discount_pct"))
    signals = c.get("constituent_signals") or {}
    constituent_risk = _number(signals.get("risk_weight_pct")) if signals.get("verified") else None
    constituent_opportunity = _number(signals.get("opportunity_weight_pct")) if signals.get("verified") else None
    disclosure_risk = _number(signals.get("disclosure_risk_weight_pct")) or 0
    financing_watch = _number(signals.get("financing_watch_weight_pct")) or 0
    disclosure_opportunity = _number(signals.get("disclosure_opportunity_weight_pct")) or 0
    if premium is not None and premium >= NAV_PREMIUM_BLOCK_PCT:
        return {**opportunity, "action": "보유 유지", "reason": f"NAV 프리미엄이 {premium:.2f}%로 높습니다. 매도 신호로 보지 않고 추가매수만 보류합니다."}
    if constituent_risk is not None and constituent_risk >= 30 and score < 35 and mom is not None and mom <= -10 and supply is not None and supply < 0:
        return {**opportunity, "action": "매도 검토", "reason": f"실제 편입기업 중 실적·재무 위험 비중이 {constituent_risk:.1f}%이고 ETF 가격·수급도 함께 악화됐습니다. 해당 기업 공시와 투자 논리 훼손 여부를 우선 점검합니다."}
    if constituent_risk is not None and constituent_risk >= 20 and score < 45 and mom is not None and mom < -5 and supply is not None and supply < 0:
        return {**opportunity, "action": "비중 축소 검토", "reason": f"실제 편입기업 실적 위험 비중 {constituent_risk:.1f}%와 ETF 가격·자금흐름 약화가 함께 확인됐습니다. 악화 지속성과 회복 가능성을 확인합니다."}
    if score >= 75 and constituent_opportunity is not None and constituent_opportunity >= 20 and (mom is None or mom >= 0) and (supply is None or supply > 0):
        note = f" NAV 프리미엄 {premium:.2f}%를 고려해 추가매수는 분할 접근이 적절합니다." if premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT else ""
        return {**opportunity, "action": "비중 확대 검토", "reason": f"실제 편입기업 중 실적 개선 비중이 {constituent_opportunity:.1f}%이고 ETF 수급·추세도 양호합니다. 추가 매수는 별도 위험한도 확인 후 검토합니다." + note}
    reason = "보유비중은 매매판정에 사용하지 않습니다. 실제 편입기업의 실적 악화와 ETF 수급·추세가 함께 확인되지 않아 축소·매도를 권고하지 않습니다."
    if not signals.get("verified"):
        reason += " 실제 편입기업의 실적·공시 원천 검증이 완료될 때까지 기업 기반 위험판정은 보류합니다."
    elif constituent_risk is not None and constituent_risk >= 20:
        reason += f" 편입비중 기준 실적 위험 신호 {constituent_risk:.1f}%가 확인돼 해당 기업의 최신 공시를 우선 점검해야 합니다."
    elif signals.get("status") == "기업 실적 커버리지 부족":
        reason += " 편입기업 실적 자료의 분석 커버리지가 부족합니다."
    if disclosure_risk > 0:
        reason += f" DART 위험 공시가 있는 기업의 편입비중이 {disclosure_risk:.1f}%입니다. 해당 공시 원문을 우선 확인해야 하며, 제목만으로 매도 판정하지 않습니다."
    if financing_watch > 0:
        reason += f" 자금조달·희석 관련 공시가 있는 기업의 편입비중은 {financing_watch:.1f}%입니다."
    if disclosure_opportunity > 0:
        reason += f" 사업기회 후보 공시가 있는 기업의 편입비중은 {disclosure_opportunity:.1f}%입니다. 계약 규모·기간·상대방·취소 조건을 확인해야 합니다."
    if premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT:
        reason += f" NAV 프리미엄 {premium:.2f}%로 추가매수 가격은 주의가 필요합니다."
    return {**opportunity, "action": "보유 유지", "reason": reason}


def classify_action(item, is_holding, market_risk_score):
    """하위 호환용 래퍼. 신규/보유 구분은 최종 행동에만 적용한다."""
    opportunity = classify_opportunity_action(item, market_risk_score)
    if not is_holding:
        return opportunity
    holding = classify_holding_action(item, opportunity)
    return {**holding, "opportunity_action": opportunity["action"],
            "opportunity_reason": opportunity["reason"]}

def apply_dart_scores(discovery, dart_data, now=None, disclosure_data=None, holdings_cache=None, corp_map=None, market_data=None):
    """DART 점수를 구성종목 커버리지와 자료 신선도 검증 후 ETF에 결합."""
    results = discovery.get("all_results") or discovery.get("top5") or []
    stamp = (dart_data or {}).get("timestamp")
    fresh = False
    try:
        parsed = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        reference = now or datetime.now(timezone.utc)
        if reference.tzinfo is None:
            reference = reference.replace(tzinfo=timezone.utc)
        fresh = timedelta(0) <= reference - parsed <= timedelta(days=DART_MAX_AGE_DAYS)
    except (TypeError, ValueError):
        fresh = False
    score_map = {str(x.get("ticker")): x for x in (dart_data or {}).get("results", []) if x.get("ticker")}
    market_map = (market_data or {}).get("results", {})
    for item in results:
        entry = score_map.get(str(item.get("ticker")))
        c = item.setdefault("components", {})
        cache_entry = ((holdings_cache or {}).get("holdings") or {}).get(str(item.get("ticker")))
        if entry is None and cache_entry:
            entry = {
                "ticker": str(item.get("ticker")),
                "holdings_composition_type": cache_entry.get("composition_type"),
                "holdings_full_list": cache_entry.get("full_list") is True,
                "holdings_source": cache_entry.get("source"),
                "holdings_as_of": cache_entry.get("as_of"),
                "holdings_weight_source": cache_entry.get("weight_source"),
                "holdings_weight_coverage_pct": cache_entry.get("weight_coverage_pct"),
                "holdings": [],
                "dart_applicable": True,
            }
        market_signal = market_map.get(str(item.get("ticker")))
        signals = build_constituent_signal_summary(entry or {}, disclosure_data=disclosure_data, market_signal=market_signal)
        verified_holdings = bool(signals.get("verified"))
        if verified_holdings and cache_entry:
            mapping = (corp_map or {}).get("mapping", corp_map or {})
            metric_map = {}
            for metric in entry.get("holdings") or []:
                if metric.get("corp_code"):
                    metric_map[str(metric.get("corp_code"))] = metric
                if metric.get("stock_code"):
                    metric_map[str(metric.get("stock_code"))] = metric
            full_holdings = []
            for pair in cache_entry.get("items") or []:
                if not isinstance(pair, (list, tuple)) or len(pair) < 2:
                    continue
                stock_code = str(pair[0]).zfill(6)
                corp_info = mapping.get(stock_code) or {}
                corp_code = str(corp_info.get("corp_code") or "")
                metric = metric_map.get(corp_code) or metric_map.get(stock_code) or {}
                full_holdings.append({**metric, "stock_code": stock_code,
                    "corp_code": corp_code or None,
                    "corp_name": metric.get("corp_name") or corp_info.get("corp_name") or (cache_entry.get("names") or {}).get(stock_code) or stock_code,
                    "weight": pair[1]})
            signals = build_constituent_signal_summary(entry or {}, disclosure_data=disclosure_data, full_holdings=full_holdings, market_signal=market_signal)
        valid = bool(fresh and entry and verified_holdings and entry.get("dart_applicable") is True
            and float(entry.get("dart_applicable_weight_pct") or 0) >= 30
            and _number(entry.get("coverage_pct")) is not None
            and float(entry.get("coverage_pct")) >= DART_MIN_HOLDING_COVERAGE_PCT
            and float(entry.get("freshness_coverage_pct") or 0) >= DART_MIN_HOLDING_COVERAGE_PCT
            and int(entry.get("fresh_scored_holdings_count") or 0) >= DART_MIN_SCORED_HOLDINGS
            and int(entry.get("scored_holdings_count") or 0) >= DART_MIN_SCORED_HOLDINGS
            and _number(entry.get("smart_score")) is not None)
        c["dart_holdings_verified"] = verified_holdings
        c["constituent_signals"] = signals
        c["smart_score_available"] = valid
        c["dart_coverage_pct"] = _number(entry.get("coverage_pct")) if entry else None
        c["dart_scored_holdings_count"] = int(entry.get("scored_holdings_count") or 0) if entry else 0
        c["dart_freshness_coverage_pct"] = _number(entry.get("freshness_coverage_pct")) if entry else None
        c["dart_fresh_scored_holdings_count"] = int(entry.get("fresh_scored_holdings_count") or 0) if entry else 0
        c["smart_score"] = _number(entry.get("smart_score")) if valid else None
        c["dart_financial_quality_score"] = _number(entry.get("financial_quality_score")) if entry else None
        c["dart_report_periods"] = entry.get("report_periods", []) if entry else []
        c["dart_oldest_filing_date"] = entry.get("oldest_filing_date") if entry else None
        c["dart_holdings_composition_type"] = entry.get("holdings_composition_type") if entry else None
        c["dart_holdings_full_list"] = bool(entry.get("holdings_full_list")) if entry else False
        c["dart_holdings_source"] = entry.get("holdings_source") if entry else None
        c["dart_holdings_weight_source"] = entry.get("holdings_weight_source") if entry else None
        c["dart_holdings_weight_coverage_pct"] = entry.get("holdings_weight_coverage_pct") if entry else None
        c["dart_holdings_unweighted_count"] = entry.get("holdings_unweighted_count", 0) if entry else 0
        c["dart_holdings_unweighted_items"] = entry.get("holdings_unweighted_items", []) if entry else []
        c["dart_holdings_definition"] = entry.get("holdings_definition") if entry else None
        c["dart_as_of"] = stamp if valid else None
    return results, {"timestamp": stamp, "fresh": fresh,
        "scoring_model": (dart_data or {}).get("scoring_model"),
        "matched_etf_count": sum(1 for x in results if x.get("components", {}).get("smart_score_available"))}


def build_company_signal_universe(results):
    """Deduplicate verified constituent evidence into a stock-first investigation list.

    ETF weights are kept only as exposure context. Company priority is based on
    the presence and convergence of financial, disclosure, and price/volume signals.
    """
    companies = {}

    def get_company(stock_code, name=None, corp_code=None):
        ticker = str(stock_code or "").strip().zfill(6)
        if not ticker or ticker == "000000":
            return None
        return companies.setdefault(ticker, {
            "ticker": ticker,
            "name": name or ticker,
            "corp_code": str(corp_code or "") or None,
            "etf_exposures": {},
            "financial_signals": [],
            "disclosures": [],
            "market_signal": None,
            "risk_reasons": [],
            "opportunity_reasons": [],
            "evidence_sources": [],
        })

    def add_exposure(row, etf_ticker, weight_pct):
        if row is None:
            return
        key = str(etf_ticker or "")
        if not key:
            return
        value = _number(weight_pct)
        if value is None:
            return
        row["etf_exposures"][key] = round(value, 2)

    for etf in results or []:
        etf_ticker = str(etf.get("ticker") or "")
        etf_name = etf.get("name") or etf_ticker
        components = etf.get("components") or {}
        signals = components.get("constituent_signals") or {}
        if not signals.get("verified"):
            continue

        for key, reason in (("risk_companies", "위기"), ("opportunity_companies", "기회")):
            for item in signals.get(key) or []:
                stock_code = item.get("stock_code")
                row = get_company(stock_code, item.get("corp_name"), item.get("corp_code"))
                if row is None:
                    continue
                add_exposure(row, etf_ticker, item.get("weight_pct"))
                signature = (
                    item.get("signal"), item.get("filing_date"), item.get("source_period"),
                    item.get("revenue_growth_pct"), item.get("operating_profit_growth_pct"),
                    item.get("net_income_growth_pct"),
                )
                if not any((
                    x.get("_signature") == signature
                    for x in row["financial_signals"]
                )):
                    row["financial_signals"].append({
                        "signal": item.get("signal"),
                        "revenue_growth_pct": item.get("revenue_growth_pct"),
                        "operating_profit_growth_pct": item.get("operating_profit_growth_pct"),
                        "net_income_growth_pct": item.get("net_income_growth_pct"),
                        "operating_margin_pct": item.get("operating_margin_pct"),
                        "debt_ratio_pct": item.get("debt_ratio_pct"),
                        "current_ratio_pct": item.get("current_ratio_pct"),
                        "financial_quality_score": item.get("financial_quality_score"),
                        "filing_date": item.get("filing_date"),
                        "source_period": item.get("source_period"),
                        "_signature": signature,
                    })
                row["evidence_sources"].append("재무실적")
                if reason == "위기":
                    row["risk_reasons"].append(item.get("signal") or "실적 위험")
                else:
                    row["opportunity_reasons"].append(item.get("signal") or "실적 개선")

        for item in signals.get("disclosure_items") or []:
            stock_code = item.get("stock_code")
            row = get_company(stock_code, item.get("corp_name"), item.get("corp_code"))
            if row is None:
                continue
            add_exposure(row, etf_ticker, item.get("weight_pct"))
            signature = (item.get("rcept_dt"), item.get("url"), item.get("report_nm"))
            if not any(x.get("_signature") == signature for x in row["disclosures"]):
                row["disclosures"].append({
                    "category": item.get("category"),
                    "report_nm": item.get("report_nm"),
                    "rcept_dt": item.get("rcept_dt"),
                    "url": item.get("url"),
                    "review_status": item.get("review_status", "원문 확인 필요"),
                    "_signature": signature,
                })
            row["evidence_sources"].append("공시")
            if item.get("category") == "위험 점검":
                row["risk_reasons"].append("위험 공시 원문 확인 필요")
            elif item.get("category") == "자금조달·희석 점검":
                row["risk_reasons"].append("자금조달·희석 공시 확인 필요")
            elif item.get("category") == "사업기회 후보":
                row["opportunity_reasons"].append("사업기회 공시 원문 확인 필요")

        market = signals.get("stock_market_signals") or {}
        for item in market.get("companies") or []:
            stock_code = item.get("ticker")
            row = get_company(stock_code, item.get("name"))
            if row is None:
                continue
            add_exposure(row, etf_ticker, item.get("weight_pct"))
            signature = (item.get("signal"), item.get("return_20d_pct"), item.get("volume_ratio_20d"))
            current = row.get("market_signal")
            if current is None or str(item.get("date") or "") >= str(current.get("date") or ""):
                row["market_signal"] = {
                    "signal": item.get("signal"),
                    "return_5d_pct": item.get("return_5d_pct"),
                    "return_20d_pct": item.get("return_20d_pct"),
                    "volume_ratio_20d": item.get("volume_ratio_20d"),
                    "turnover_ratio_20d": item.get("turnover_ratio_20d"),
                    "date": item.get("date") or item.get("price_data_as_of") or market.get("as_of"),
                    "price_data_as_of": item.get("price_data_as_of") or item.get("date") or market.get("as_of"),
                    "status": item.get("status"),
                }
            if item.get("signal") == "하락·거래량 급증 점검":
                row["risk_reasons"].append("주가 하락·거래량 급증")
                row["evidence_sources"].append("가격·거래활동")
            elif item.get("signal") == "상승·거래량 급증 관찰":
                row["opportunity_reasons"].append("주가 상승·거래량 급증")
                row["evidence_sources"].append("가격·거래활동")
            elif item.get("status") == "분석 가능":
                row["evidence_sources"].append("가격·거래활동")

    output = []
    for row in companies.values():
        for field in ("risk_reasons", "opportunity_reasons", "evidence_sources"):
            row[field] = list(dict.fromkeys(x for x in row[field] if x))
        for item in row["financial_signals"]:
            item.pop("_signature", None)
        for item in row["disclosures"]:
            item.pop("_signature", None)
        row["etf_exposures"] = [
            {"etf_ticker": ticker, "weight_pct": weight}
            for ticker, weight in sorted(row["etf_exposures"].items())
        ]
        risk = bool(row["risk_reasons"])
        opportunity = bool(row["opportunity_reasons"])
        if risk and opportunity:
            priority = "위기·기회 혼재"
        elif risk:
            priority = "위기 우선확인"
        elif opportunity:
            priority = "기회 후보 확인"
        else:
            priority = "일반 관찰"
        row["investigation_priority"] = priority
        row["evidence_count"] = len(row["evidence_sources"])
        row["investor_net_buy_status"] = "개별 종목 외국인·기관 순매수 미확보; ETF 자금흐름으로 대체하지 않음"
        row["decision_effect"] = "종목 조사 우선순위 전용; 자동 매수·축소·매도 지시 없음"
        row["priority_basis"] = "실적·공시·가격/거래활동 근거의 존재와 방향; ETF 편입비중 미사용"
        output.append(row)

    priority_order = {"위기 우선확인": 0, "위기·기회 혼재": 1, "기회 후보 확인": 2, "일반 관찰": 3}
    output.sort(key=lambda x: (
        priority_order.get(x["investigation_priority"], 9),
        -x["evidence_count"],
        x["ticker"],
    ))
    return output


def build_investment_actions(discovery, portfolio, holdings, risk, now=None, dart_data=None, disclosure_data=None, holdings_cache=None, corp_map=None, market_data=None):
    results = discovery.get("all_results") or discovery.get("top5") or []
    results, dart_status = apply_dart_scores(discovery, dart_data or {}, now=now, disclosure_data=disclosure_data, holdings_cache=holdings_cache, corp_map=corp_map, market_data=market_data)
    by_ticker = {str(x.get("ticker")): x for x in results if x.get("ticker")}
    held = {str(x.get("ticker")): x for x in (holdings or []) if x.get("ticker")}
    risk_score = _number((risk or {}).get("composite_score"))

    actions = []
    for ticker, h in held.items():
        source = by_ticker.get(ticker)
        if source is None:
            actions.append({
                "ticker": ticker, "name": h.get("name", ticker), "holding": True,
                "action": "판단보류", "action_label": action_display_label("판단보류"), "score": None, "coverage_pct": 0,
                "reason": "보유종목의 최신 ETF 분석 결과가 없습니다. 자료 확보 전 비중 조정 의견을 내지 않습니다.",
                "current_weight_pct": None,
            })
            continue
        opportunity = classify_opportunity_action(source, risk_score)
        result = classify_holding_action(source, opportunity)
        actions.append({
            "ticker": ticker, "name": h.get("name") or source.get("name", ticker),
            "holding": True, "score": result["score"], "coverage_pct": result["coverage_pct"],
            "dart_score": source.get("components", {}).get("smart_score") if source.get("components", {}).get("smart_score_available") else None,
            "dart_coverage_pct": source.get("components", {}).get("dart_coverage_pct"),
            "dart_scored_holdings_count": source.get("components", {}).get("dart_scored_holdings_count"),
            "dart_freshness_coverage_pct": source.get("components", {}).get("dart_freshness_coverage_pct"),
            "dart_report_periods": source.get("components", {}).get("dart_report_periods", []),
            "dart_oldest_filing_date": source.get("components", {}).get("dart_oldest_filing_date"),
            "dart_holdings_composition_type": source.get("components", {}).get("dart_holdings_composition_type"),
            "dart_holdings_weight_source": source.get("components", {}).get("dart_holdings_weight_source"),
            "dart_holdings_weight_coverage_pct": source.get("components", {}).get("dart_holdings_weight_coverage_pct"),
            "dart_holdings_unweighted_count": source.get("components", {}).get("dart_holdings_unweighted_count", 0),
            "dart_holdings_unweighted_items": source.get("components", {}).get("dart_holdings_unweighted_items", []),
            "dart_holdings_definition": source.get("components", {}).get("dart_holdings_definition"),
            "constituent_signals": source.get("components", {}).get("constituent_signals"),
            "dart_holdings_verified": source.get("components", {}).get("dart_holdings_verified", False),
            "dart_as_of": source.get("components", {}).get("dart_as_of"),
            "fund_flow_net_eok": source.get("components", {}).get("fund_flow_net_eok", source.get("components", {}).get("supply_net_eok")),
            "fund_flow_pct_20d": source.get("components", {}).get("fund_flow_pct_20d"),
            "fund_flow_score": source.get("components", {}).get("fund_flow_score", source.get("components", {}).get("supply_score")),
            "premium_discount_pct": source.get("components", {}).get("premium_discount_pct"),
            "nav": source.get("components", {}).get("nav"),
            "opportunity_action": opportunity["action"],
            "opportunity_reason": opportunity["reason"],
            "action": result["action"], "action_label": action_display_label(result["action"]), "reason": result["reason"],
        })

    for ticker, item in by_ticker.items():
        if ticker in held:
            continue
        result = classify_action(item, False, risk_score)
        actions.append({
            "ticker": ticker, "name": item.get("name", ticker), "holding": False,
            "score": result["score"], "coverage_pct": result["coverage_pct"],
            "dart_score": item.get("components", {}).get("smart_score") if item.get("components", {}).get("smart_score_available") else None,
            "dart_coverage_pct": item.get("components", {}).get("dart_coverage_pct"),
            "dart_scored_holdings_count": item.get("components", {}).get("dart_scored_holdings_count"),
            "dart_freshness_coverage_pct": item.get("components", {}).get("dart_freshness_coverage_pct"),
            "dart_report_periods": item.get("components", {}).get("dart_report_periods", []),
            "dart_oldest_filing_date": item.get("components", {}).get("dart_oldest_filing_date"),
            "dart_holdings_composition_type": item.get("components", {}).get("dart_holdings_composition_type"),
            "dart_holdings_weight_source": item.get("components", {}).get("dart_holdings_weight_source"),
            "dart_holdings_weight_coverage_pct": item.get("components", {}).get("dart_holdings_weight_coverage_pct"),
            "dart_holdings_unweighted_count": item.get("components", {}).get("dart_holdings_unweighted_count", 0),
            "dart_holdings_unweighted_items": item.get("components", {}).get("dart_holdings_unweighted_items", []),
            "dart_holdings_definition": item.get("components", {}).get("dart_holdings_definition"),
            "constituent_signals": item.get("components", {}).get("constituent_signals"),
            "dart_holdings_verified": item.get("components", {}).get("dart_holdings_verified", False),
            "dart_as_of": item.get("components", {}).get("dart_as_of"),
            "fund_flow_net_eok": item.get("components", {}).get("fund_flow_net_eok", item.get("components", {}).get("supply_net_eok")),
            "fund_flow_pct_20d": item.get("components", {}).get("fund_flow_pct_20d"),
            "fund_flow_score": item.get("components", {}).get("fund_flow_score", item.get("components", {}).get("supply_score")),
            "premium_discount_pct": item.get("components", {}).get("premium_discount_pct"),
            "nav": item.get("components", {}).get("nav"),
            "action": result["action"], "action_label": action_display_label(result["action"]), "reason": result["reason"],
        })

    snapshot_items = (portfolio or {}).get("items") or []
    total_value = sum(
        _number(x.get("eval_amount")) or 0
        for x in snapshot_items if x.get("valuation_available") and x.get("eval_amount") is not None
    )
    valuation_complete = bool((portfolio or {}).get("valuation_complete")) and len(snapshot_items) == len(held) and total_value > 0
    valued = []
    for x in snapshot_items:
        value = _number(x.get("eval_amount"))
        if value is None or value < 0:
            continue
        weight_pct = round(value / total_value * 100, 2) if valuation_complete else None
        valued.append({
            "ticker": str(x.get("ticker")),
            "name": x.get("name", x.get("ticker")),
            "eval_amount": round(value),
            "current_price": _number(x.get("current_price")),
            "quantity": _number(x.get("quantity")),
            "current_weight_pct": weight_pct,
            "status": "평가 완료" if weight_pct is not None else "평가 미완료",
        })

    valued_total_pct = sum(x["current_weight_pct"] for x in valued if x["current_weight_pct"] is not None)

    company_signals = build_company_signal_universe(results)
    company_signal_summary = {
        "company_count": len(company_signals),
        "risk_count": sum(1 for x in company_signals if x["investigation_priority"] in ("위기 우선확인", "위기·기회 혼재")),
        "opportunity_count": sum(1 for x in company_signals if x["investigation_priority"] in ("기회 후보 확인", "위기·기회 혼재")),
        "mixed_count": sum(1 for x in company_signals if x["investigation_priority"] == "위기·기회 혼재"),
    }

    concentration = {
        "valuation_complete": valuation_complete,
        "total_eval_amount": round(total_value) if valuation_complete else None,
        "items": valued,
        "largest_position_pct": max((x["current_weight_pct"] for x in valued if x["current_weight_pct"] is not None), default=None),
        "target_weights": None,
        "target_weight_status": "미설정",
        "target_weight_note": "투자기간·손실감내도·현금비중·종목별 한도를 확인하지 않고 목표 비중을 임의로 만들지 않습니다.",
        "rebalance_status": ("평가 자료 부족" if not valuation_complete else "보유비중은 현황 참고용이며 종목별 위기·기회 판정과 분리"),
        "valued_weight_total_pct": round(valued_total_pct, 2),
    }

    buy_actions = [x for x in actions if not x["holding"] and x["action"] in ("매수 검토", "분할 매수 검토")]
    holding_actions = [x for x in actions if x["holding"]]
    return {
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "engine_version": "1.6",
        "market_risk_score": risk_score,
        "market_risk_is_separate_from_opportunity": True,
        "dart_is_included_when_reliable": True,
        "dart_min_coverage_pct": DART_MIN_HOLDING_COVERAGE_PCT,
        "dart_min_scored_holdings": DART_MIN_SCORED_HOLDINGS,
        "dart_max_age_days": DART_MAX_AGE_DAYS,
        "holding_status_does_not_change_opportunity_score": True,
        "portfolio_weight_never_changes_asset_action": True,
        "holding_trim_sell_requires_asset_thesis_deterioration": True,
        "rules": {
            "opportunity_weights": OPPORTUNITY_WEIGHTS,
            "minimum_data_coverage_pct": MIN_COVERAGE_PCT,
            "market_risk_buy_caution_threshold": 55,
            "market_risk_buy_block_threshold": 80,
            "portfolio_weight_is_context_only": True,
            "nav_premium_caution_threshold_pct": NAV_PREMIUM_CAUTION_PCT,
            "nav_premium_new_buy_block_threshold_pct": NAV_PREMIUM_BLOCK_PCT,
            "no_sell_based_on_unrealized_loss_alone": True,
        },
        "summary": {
            "new_buy_review_count": len(buy_actions),
            "holding_review_count": len(holding_actions),
            "holdings_trim_or_sell_review_count": sum(x["action"] in ("비중 축소 검토", "매도 검토") for x in holding_actions),
            "judgement_pending_count": sum(x["action"] == "판단보류" for x in actions),
        },
        "portfolio": concentration,
        "dart_status": dart_status,
        "company_signals": company_signals,
        "company_signal_summary": company_signal_summary,
        "actions": actions,
        "source_timestamps": {
            "discovery": discovery.get("timestamp"),
            "portfolio": (portfolio or {}).get("timestamp"),
            "risk": (risk or {}).get("timestamp"),
            "dart": dart_status.get("timestamp"),
        },
        "disclaimer": "의견은 공개 데이터 기반의 규칙형 검토 신호이며 자동 주문·개인화 투자자문이 아닙니다. 목표 비중과 거래 수량은 투자자 제약조건 입력 전 산출하지 않습니다.",
    }


def main():
    def load(path, default):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return default

    discovery = load("data/etf_discovery.json", {})
    portfolio = load("data/portfolio_snapshot.json", {})
    holdings = load("data/holdings.json", [])
    risk = load("data/risk_score.json", {})
    dart_data = load("data/dart_smart_scores.json", {})
    disclosure_data = load("data/constituent_disclosures.json", {})
    market_data = load("data/constituent_market_signals.json", {})
    holdings_cache = load("data/etf_holdings_cache.json", {"holdings": {}})
    corp_map = load("data/dart_corp_map.json", {"mapping": {}})
    if not discovery:
        raise SystemExit("ETF 발굴 자료가 없어 투자 의견 생성을 중단합니다.")
    result = build_investment_actions(discovery, portfolio, holdings, risk, dart_data=dart_data, disclosure_data=disclosure_data, holdings_cache=holdings_cache, corp_map=corp_map, market_data=market_data)
    os.makedirs("data", exist_ok=True)
    tmp = "data/investment_actions.json.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    os.replace(tmp, "data/investment_actions.json")
    print(json.dumps(result["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
