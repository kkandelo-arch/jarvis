"""DC 자비스 투자 행동 판정 엔진.

시장 위험과 개별 ETF 기회 점수를 분리한다. 결측 지표는 0점으로 취급하지 않고,
가용 지표의 원래 가중치만 재정규화한다. 목표 비중은 투자자 제약조건이 없으므로 임의 생성하지 않는다.
"""
import json
import os
from datetime import date, datetime, timedelta, timezone, timedelta

# ETF 발굴 완료 후 DART 분석이 최신 투자 의견을 재생성하는 파이프라인 연계 버전.

# ETF 자체 지표만 기회점수에 반영한다. 구성 종목/DART 점수는 보조 근거로만 보존한다.
OPPORTUNITY_WEIGHTS = {
    "momentum": 0.40,
    "band_52w": 0.20,
    "etf_flow_estimate": 0.40,
}
W14_OPPORTUNITY_WEIGHTS = {
    "risk_adj_momentum": 0.50,
    "trend": 0.30,
    "stability": 0.20,
}
W14_BUY_ENTRY_SCORE = 75
W14_BUY_EXIT_SCORE = 65
CRISIS_SELL_MAX_SCORE = 45
CRISIS_SELL_DD_252D_PCT = -20.0
CRISIS_SELL_MOM_20D_PCT = -15.0
CRISIS_TRIM_MAX_SCORE = 50
CRISIS_TRIM_DD_60D_PCT = -12.0
CRISIS_TRIM_DD_252D_PCT = -15.0
MIN_COVERAGE_PCT = 65
DART_MAX_AGE_DAYS = 14
DART_MIN_HOLDING_COVERAGE_PCT = 60
DART_MIN_SCORED_HOLDINGS = 2
NAV_PREMIUM_CAUTION_PCT = 1.0
NAV_PREMIUM_BLOCK_PCT = 2.0
DECISION_RULE_VERSION = "etf-risk-opportunity/cand-comp-a/2"


def _number(value):
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _market_date(value):
    if value is None:
        return None
    raw = str(value).strip()
    try:
        if len(raw) == 8 and raw.isdigit():
            return date(int(raw[:4]), int(raw[4:6]), int(raw[6:])).isoformat()
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date().isoformat()
    except (TypeError, ValueError):
        return None


def _validated_nav_premium(components):
    """Use a premium only when this ticker's close and NAV are dated for its target day."""
    c = components or {}
    target = _market_date(c.get("judgment_target_date"))
    if target is None:
        return None, "판단 대상 거래일 확인 불가"
    observation_date = _market_date(c.get("observation_date"))
    if observation_date is None:
        return None, "종목 이력 마지막 관측일 확인 불가"
    if observation_date != target:
        return None, f"종목 이력 마지막 관측일({observation_date})이 판단 대상 거래일({target})과 다름"
    if _number(c.get("close")) is None:
        return None, "종가 자료 없음"
    nav = _number(c.get("nav"))
    if nav is None or nav <= 0:
        return None, "NAV 자료 없음"
    close_as_of = _market_date(c.get("close_as_of"))
    if close_as_of is None:
        return None, "종가 기준일 확인 불가"
    nav_as_of = _market_date(c.get("nav_as_of"))
    if nav_as_of is None:
        return None, "NAV 기준일 확인 불가"
    if close_as_of != target:
        return None, f"종가 기준일({close_as_of})이 판단 대상 거래일({target})과 다름"
    if nav_as_of != target:
        return None, f"NAV 기준일({nav_as_of})이 판단 대상 거래일({target})과 다름"
    premium = _number(c.get("premium_discount_pct"))
    if premium is None:
        return None, "기준일이 확인된 괴리율 값 없음"
    return premium, None


def _append_premium_exclusion(reason, exclusion):
    return f"{reason} 괴리율 규칙 제외: {exclusion}." if exclusion else reason


def _nav_price_fields(components, premium, exclusion):
    if premium is None:
        detail = exclusion or "NAV 가격 검증 자료 없음"
        return {
            "nav_price_status": "unverified",
            "nav_price_notice": f"NAV 대비 매매 가격 미검증: {detail}",
            "nav_premium_exclusion_reason": detail,
        }
    if premium >= NAV_PREMIUM_CAUTION_PCT:
        notice = f"NAV 프리미엄 {premium:.2f}% · 추가 매수 가격 주의"
    else:
        notice = f"NAV 대비 가격 확인 {premium:+.2f}%"
    return {
        "nav_price_status": "verified",
        "nav_price_notice": notice,
        "nav_premium_exclusion_reason": None,
    }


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
    """ETF 자체 지표만으로 기회점수를 계산한다.

    W14 CAND_COMP_A 지표(위험조정 모멘텀 50% + 추세 30% + 안정성 20%)가 있으면 이를 사용하고,
    이전 형식 데이터는 기존 40/20/40 가중치로 자동 호환 계산한다.
    구성 종목/DART 점수와 시장 전체 위험도는 ETF 기회점수에 포함하지 않는다.
    """
    c = item.get("components") or {}
    w14_metrics = {
        "risk_adj_momentum": _number(c.get("w14_msci_momentum_score")),
        "trend": _number(c.get("w14_tsmom_score")),
        "stability": _number(c.get("w14_stability_score")),
    }
    w14_direct = _number(c.get("w14_opportunity_score"))
    has_w14 = (
        any(v is not None for v in w14_metrics.values())
        or w14_direct is not None
        or bool(c.get("w14_model_version"))
    )
    if has_w14:
        tsmom_basis = c.get("tsmom_basis")
        trend_basis = (
            "120거래일 추세(TSMOM)" if tsmom_basis == "120d"
            else ("60거래일 대체 추세(TSMOM)" if tsmom_basis == "60d_fallback" else None)
        )
        available = {k: v for k, v in w14_metrics.items() if v is not None}
        if available:
            weight = sum(W14_OPPORTUNITY_WEIGHTS[k] for k in available)
            coverage = round(weight / sum(W14_OPPORTUNITY_WEIGHTS.values()) * 100)
            missing = [k for k, v in w14_metrics.items() if v is None]
            if coverage < MIN_COVERAGE_PCT:
                return {
                    "score": None, "coverage_pct": coverage, "status": "판단보류",
                    "missing": missing, "trend_basis": trend_basis,
                    "scoring_model": "CAND_COMP_A/1",
                }
            score = round(sum(available[k] * W14_OPPORTUNITY_WEIGHTS[k] for k in available) / weight)
            return {
                "score": score, "coverage_pct": coverage,
                "status": "정상" if coverage == 100 else "부분수집",
                "missing": missing, "trend_basis": trend_basis,
                "scoring_model": "CAND_COMP_A/1",
            }
        w14_cov = _number(c.get("w14_coverage_pct"))
        coverage = round(w14_cov) if w14_cov is not None else (100 if w14_direct is not None else 0)
        if w14_direct is None or coverage < MIN_COVERAGE_PCT:
            return {
                "score": None, "coverage_pct": coverage, "status": "판단보류",
                "missing": [k for k, v in w14_metrics.items() if v is None],
                "trend_basis": trend_basis, "scoring_model": "CAND_COMP_A/1",
            }
        return {
            "score": round(w14_direct), "coverage_pct": coverage,
            "status": "정상" if coverage == 100 else "부분수집",
            "missing": [], "trend_basis": trend_basis,
            "scoring_model": "CAND_COMP_A/1",
        }

    metrics = {
        "momentum": _number(c.get("momentum_score")) if _number(c.get("momentum_20d_pct")) is not None else None,
        "band_52w": (_number(c.get("band_score")) if _number(c.get("band_position_pct")) is not None
                     else (_number(c.get("momentum_60d_score")) if _number(c.get("momentum_60d_pct")) is not None else None)),
        "etf_flow_estimate": _number(
            c.get("fund_flow_score") if c.get("fund_flow_score") is not None else c.get("supply_score")
        ) if (c.get("fund_flow_net_eok") is not None or c.get("supply_net_eok") is not None) else None,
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
            "trend_basis": trend_basis, "scoring_model": "legacy/1",
        }
    score = round(sum(available[k] * OPPORTUNITY_WEIGHTS[k] for k in available) / weight)
    return {
        "score": score, "coverage_pct": coverage,
        "status": "정상" if coverage == 100 else "부분수집",
        "missing": [k for k, v in metrics.items() if v is None],
        "trend_basis": trend_basis, "scoring_model": "legacy/1",
    }


def action_display_label(action):
    """Translate internal rule codes into unified plain-language labels for the app."""
    return {
        "매수 검토": "매수 검토",
        "매수 검토(가격 주의)": "매수 검토",
        "분할 매수 검토": "매수 검토",
        "진입 보류": "진입 보류",
        "매수 대기": "진입 보류",
        "보류·관찰": "보류·관찰",
        "관망": "보류·관찰",
        "후보 제외": "후보 제외",
        "신규 투자 제외": "후보 제외",
        "비중 확대 검토": "추가 매수",
        "추가 매수": "추가 매수",
        "보유 유지": "보유 유지",
        "비중 축소 검토": "비중 축소",
        "비중 축소": "비중 축소",
        "매도 검토": "매도 검토",
        "판단보류": "판단 보류",
        "판단 보류": "판단 보류",
    }.get(action, action or "판단 보류")


def classify_opportunity_action(item, market_risk_score=None, prev_action=None):
    """ETF 자체 지표로 신규 매수 기회를 판정한다. 시장·구성 종목 신호는 판정 게이트가 아니다."""
    calc = calculate_opportunity(item)
    c = item.get("components") or {}
    premium, premium_exclusion = _validated_nav_premium(c)
    investable = c.get("investable")
    if calc["score"] is None:
        if investable is False:
            failed_reasons = c.get("investability_failed_reasons") or []
            detail = ", ".join(str(x) for x in failed_reasons) if failed_reasons else "상장기간·규모·유동성 기준 미충족"
            reason = _append_premium_exclusion(
                f"DC 투자 가능성 기준을 충족하지 못해 신규 매수 후보에서 제외합니다({detail}).",
                premium_exclusion,
            )
            return {**calc, "action": "후보 제외", "reason": reason,
                    "investable": investable, "hysteresis_applied": False,
                    "nav_premium_used_pct": premium, **_nav_price_fields(c, premium, premium_exclusion)}
        reason = _append_premium_exclusion("ETF 자체 판단 데이터 충족률이 기준 미달입니다.", premium_exclusion)
        return {**calc, "action": "판단보류", "reason": reason,
                "investable": investable, "hysteresis_applied": False,
                "nav_premium_used_pct": premium, **_nav_price_fields(c, premium, premium_exclusion)}
    score = calc["score"]
    mom = _number(c.get("momentum_20d_pct"))
    flow = _number(c.get("fund_flow_net_eok") if c.get("fund_flow_net_eok") is not None else c.get("supply_net_eok"))
    ret_120d = _number(c.get("ret_120d_pct"))
    is_w14 = calc.get("scoring_model") == "CAND_COMP_A/1"

    was_buy = prev_action in ("매수 검토", "매수 검토(가격 주의)", "분할 매수 검토")
    buy_threshold = W14_BUY_EXIT_SCORE if was_buy else W14_BUY_ENTRY_SCORE
    if is_w14:
        buy_signal_ok = score >= buy_threshold and (ret_120d is None or ret_120d >= 0)
    else:
        buy_signal_ok = score >= buy_threshold and (mom is None or mom >= 0) and (flow is None or flow > 0)
    hysteresis_applied = bool(was_buy and buy_signal_ok and score < W14_BUY_ENTRY_SCORE)

    if premium is not None and premium >= NAV_PREMIUM_BLOCK_PCT:
        action, reason = "진입 보류", f"NAV 대비 프리미엄이 {premium:.2f}%로 높아(+{NAV_PREMIUM_BLOCK_PCT:.1f}% 이상) 현재 가격의 추격매수를 보류합니다."
        hysteresis_applied = False
    elif investable is False:
        failed_reasons = c.get("investability_failed_reasons") or []
        detail = ", ".join(str(x) for x in failed_reasons) if failed_reasons else "규모·유동성·상장기간·괴리율 기준 미충족"
        action = "후보 제외"
        reason = f"DC 투자 가능성 기준을 충족하지 못해 신규 매수 후보에서 제외합니다({detail})."
        hysteresis_applied = False
    elif buy_signal_ok:
        buf = " 직전 거래일 매수 후보 자격을 이탈 완충 구간으로 유지합니다." if hysteresis_applied else ""
        if premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT:
            action = "매수 검토(가격 주의)"
            reason = (
                f"ETF 자체 위험조정 수익률·추세 지표가 양호하지만 NAV 프리미엄({premium:.2f}%)이 있어 지정가·분할 체결 등 가격에 주의합니다."
                if is_w14 else
                f"ETF 자체 가격·추세와 자금흐름 지표가 양호하지만 NAV 괴리({premium:.2f}%)가 있어 체결 가격에 주의합니다."
            ) + buf
        else:
            action = "매수 검토"
            reason = (
                "ETF 자체 위험조정 수익률·추세·안정성 지표가 함께 양호합니다."
                if is_w14 else
                "ETF 자체 가격·추세와 자금흐름 지표가 함께 양호합니다."
            ) + buf
    elif score >= 60:
        action, reason = "진입 보류", "ETF 자체 기회 신호는 관찰할 수준이나 추세와 여건의 추가 확인이 필요합니다."
    elif score >= 45:
        action, reason = "보류·관찰", "ETF 자체 기회 신호가 아직 충분히 강하지 않습니다."
    else:
        action, reason = "후보 제외", "현재 ETF 자체 지표 조합에서 신규 투자 매력이 낮습니다."
    reason = _append_premium_exclusion(reason, premium_exclusion)
    return {**calc, "action": action, "reason": reason,
            "investable": investable, "hysteresis_applied": hysteresis_applied,
            "nav_premium_used_pct": premium, **_nav_price_fields(c, premium, premium_exclusion)}


def classify_holding_action(item, opportunity, prev_holding_action=None):
    """보유 ETF도 ETF 자체 지표만으로 유지·확대·축소·매도를 판정한다."""
    if opportunity["score"] is None:
        reason = opportunity.get("reason") or "ETF 자체 분석 데이터가 부족합니다. 자료 확보 전 비중 조정 판단을 보류합니다."
        if opportunity.get("nav_premium_exclusion_reason") and "괴리율 규칙 제외:" not in reason:
            reason = _append_premium_exclusion(reason, opportunity["nav_premium_exclusion_reason"])
        return {**opportunity, "action": "판단보류", "reason": reason,
                "crisis_bypass_triggered": False, "hysteresis_applied": False}
    c = item.get("components") or {}
    score = opportunity["score"]
    mom = _number(c.get("momentum_20d_pct"))
    flow = _number(c.get("fund_flow_net_eok") if c.get("fund_flow_net_eok") is not None else c.get("supply_net_eok"))
    ret_120d = _number(c.get("ret_120d_pct"))
    dd_60 = _number(c.get("drawdown_60d_pct"))
    dd_252 = _number(c.get("drawdown_252d_pct"))
    premium, premium_exclusion = _validated_nav_premium(c)
    is_w14 = opportunity.get("scoring_model") == "CAND_COMP_A/1"

    # AUM/NAV 기반 flow 값은 ETF 전체 설정·환매 추정치이며 투자자 유형별 순매수가 아니다.
    # 가격 프리미엄은 추가 매수/확대만 제한하며, 매도·축소 신호를 덮지 않는다.
    if score < 35 and mom is not None and mom <= -10 and flow is not None and flow < 0:
        reason = "ETF 자체 기회점수가 낮고 가격 추세와 ETF 자금흐름 추정치가 함께 크게 악화됐습니다. ETF 투자 논리와 상품 여건을 재점검합니다."
        return {**opportunity, "action": "매도 검토", "reason": _append_premium_exclusion(reason, premium_exclusion),
                "crisis_bypass_triggered": False, "hysteresis_applied": False}

    # W14-3 위기 우회 매도 규칙: 큰 폭의 가격 하락 시 자금 유입(저가매수) 여부와 무관하게 매도 점검
    sell_dd_hit = dd_252 is not None and dd_252 <= CRISIS_SELL_DD_252D_PCT
    sell_mom_hit = mom is not None and mom <= CRISIS_SELL_MOM_20D_PCT
    if score < CRISIS_SELL_MAX_SCORE and (sell_dd_hit or sell_mom_hit):
        parts = []
        if sell_dd_hit:
            parts.append(f"1년 고점 대비 {dd_252:.1f}%")
        if sell_mom_hit:
            parts.append(f"최근 1개월 {mom:.1f}%")
        reason = (
            f"ETF 자체 기회점수({score}점)가 낮고 큰 폭 하락({'·'.join(parts)})이 확인되어 "
            "자금 유입 여부와 무관하게 매도 점검을 권고합니다."
        )
        return {**opportunity, "action": "매도 검토", "reason": _append_premium_exclusion(reason, premium_exclusion),
                "crisis_bypass_triggered": True, "hysteresis_applied": False}

    if score < 45 and mom is not None and mom < -5 and flow is not None and flow < 0:
        reason = "ETF 자체 기회점수·가격 추세·자금흐름 추정치가 함께 약화됐습니다. 악화 지속성과 회복 가능성을 확인합니다."
        return {**opportunity, "action": "비중 축소 검토", "reason": _append_premium_exclusion(reason, premium_exclusion),
                "crisis_bypass_triggered": False, "hysteresis_applied": False}

    # W14-3 위기 우회 축소 규칙: 3개월 -12% 또는 1년 -15% 이상 낙폭 + 기회점수 50점 미만
    trim_dd60_hit = dd_60 is not None and dd_60 <= CRISIS_TRIM_DD_60D_PCT
    trim_dd252_hit = dd_252 is not None and dd_252 <= CRISIS_TRIM_DD_252D_PCT
    if score < CRISIS_TRIM_MAX_SCORE and (trim_dd60_hit or trim_dd252_hit):
        parts = []
        if trim_dd60_hit:
            parts.append(f"3개월 고점 대비 {dd_60:.1f}%")
        if trim_dd252_hit:
            parts.append(f"1년 고점 대비 {dd_252:.1f}%")
        reason = (
            f"ETF 자체 기회점수({score}점)가 낮고 낙폭({'·'.join(parts)})이 커져 "
            "자금 유입 여부와 무관하게 일부 비중 축소를 검토합니다."
        )
        return {**opportunity, "action": "비중 축소 검토", "reason": _append_premium_exclusion(reason, premium_exclusion),
                "crisis_bypass_triggered": True, "hysteresis_applied": False}

    if premium is not None and premium >= NAV_PREMIUM_BLOCK_PCT:
        return {**opportunity, "action": "보유 유지", "reason": f"NAV 프리미엄이 {premium:.2f}%로 높아 추가매수만 보류합니다.",
                "crisis_bypass_triggered": False, "hysteresis_applied": False}

    was_add = prev_holding_action == "비중 확대 검토"
    add_threshold = W14_BUY_EXIT_SCORE if was_add else W14_BUY_ENTRY_SCORE
    if is_w14:
        add_ok = score >= add_threshold and (ret_120d is None or ret_120d >= 0)
    else:
        add_ok = score >= add_threshold and (mom is None or mom >= 0) and (flow is None or flow > 0)
    add_hysteresis = bool(was_add and add_ok and score < W14_BUY_ENTRY_SCORE)
    if add_ok:
        note = f" NAV 프리미엄 {premium:.2f}%로 추가매수 가격은 주의가 필요합니다." if premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT else ""
        buf = " 직전 거래일 비중 확대 의견을 이탈 완충 구간으로 유지합니다." if add_hysteresis else ""
        reason = (
            "ETF 자체 위험조정 수익률·추세·안정성 지표가 함께 양호합니다."
            if is_w14 else
            "ETF 자체 기회점수와 가격·자금흐름 지표가 함께 양호합니다."
        ) + buf + note
        return {**opportunity, "action": "비중 확대 검토", "reason": _append_premium_exclusion(reason, premium_exclusion),
                "crisis_bypass_triggered": False, "hysteresis_applied": add_hysteresis}

    reason = "ETF 자체 지표에서 비중 축소·매도 기준에 해당하는 복수의 악화 신호가 확인되지 않아 유지합니다."
    if premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT:
        reason += f" NAV 프리미엄 {premium:.2f}%로 추가매수 가격은 주의가 필요합니다."
    reason = _append_premium_exclusion(reason, premium_exclusion)
    return {**opportunity, "action": "보유 유지", "reason": reason,
            "crisis_bypass_triggered": False, "hysteresis_applied": False}


def classify_action(item, is_holding, market_risk_score=None, prev_action=None, prev_holding_action=None):
    """신규/보유 여부에 따라 ETF 자체 분석 결과를 다섯 가지 행동 중 하나로 연결한다."""
    opportunity = classify_opportunity_action(item, market_risk_score, prev_action=prev_action)
    if not is_holding:
        return opportunity
    holding = classify_holding_action(item, opportunity, prev_holding_action=prev_holding_action)
    return {**holding, "opportunity_action": opportunity["action"],
            "opportunity_reason": opportunity["reason"]}


def _condition(actual, operator, threshold, current, value_available=True):
    if not current or not value_available or actual is None:
        status = "평가 불가"
    else:
        checks = {
            ">=": actual >= threshold,
            ">": actual > threshold,
            "<": actual < threshold,
            "<=": actual <= threshold,
        }
        status = "충족" if checks[operator] else "미충족"
    return {"actual": actual, "operator": operator, "threshold": threshold, "status": status}


def _combine_conditions(conditions):
    statuses = [condition["status"] for condition in conditions]
    if "미충족" in statuses:
        return "미충족"
    if "평가 불가" in statuses or not statuses:
        return "평가 불가"
    return "충족"


def _market_evidence_state(discovery, item):
    c = item.get("components") or {}
    target = _market_date(discovery.get("judgment_target_date"))
    item_target = _market_date(c.get("judgment_target_date"))
    market_as_of = _market_date(discovery.get("market_data_as_of"))
    source_as_of = _market_date(discovery.get("source_as_of"))
    observation = _market_date(c.get("observation_date"))
    close_as_of = _market_date(c.get("close_as_of"))
    if target and any(value and value != target for value in (item_target, market_as_of, source_as_of, observation, close_as_of)):
        return "stale"
    if not all((target, item_target, market_as_of, source_as_of, observation, close_as_of)):
        return "unknown"
    if discovery.get("market_data_source_date_status") != "normal" or not discovery.get("fetched_at"):
        return "unknown"
    if c.get("market_data_freshness_status") != "current":
        return "stale" if c.get("market_data_freshness_status") == "stale" else "unknown"
    return "current"


def _date_within_lag(end_str, as_of_str, max_lag_days=0):
    if not end_str or not as_of_str:
        return False
    if end_str == as_of_str:
        return True
    if max_lag_days <= 0:
        return False
    try:
        delta = (date.fromisoformat(as_of_str) - date.fromisoformat(end_str)).days
    except ValueError:
        return False
    return 0 <= delta <= max_lag_days


def _metric_evidence(value, unit, period, as_of, freshness, present=True, max_lag_days=0):
    period = period if isinstance(period, dict) else None
    end = _market_date(period.get("end")) if period else None
    as_of_norm = _market_date(as_of)
    available = present and period is not None and _date_within_lag(end, as_of_norm, max_lag_days=max_lag_days)
    return {
        "value": value,
        "unit": unit,
        "period_start": _market_date(period.get("start")) if period else None,
        "period_end": end,
        "observations": period.get("observations") if period else None,
        "window": period.get("window") if period else None,
        "as_of": as_of_norm,
        "availability_status": "충족" if freshness == "current" and available else "평가 불가",
    }


def build_judgment_evidence(discovery, item, opportunity, holding_result=None):
    """Persist replayable inputs and tri-state rule evaluations without altering thresholds."""
    c = item.get("components") or {}
    freshness = _market_evidence_state(discovery or {}, item)
    target = _market_date((discovery or {}).get("judgment_target_date"))
    score = opportunity.get("score")
    coverage = opportunity.get("coverage_pct")
    momentum = _number(c.get("momentum_20d_pct"))
    flow = _number(c.get("fund_flow_net_eok") if c.get("fund_flow_net_eok") is not None else c.get("supply_net_eok"))
    flow_score = _number(c.get("fund_flow_score") if c.get("fund_flow_score") is not None else c.get("supply_score"))
    band_available = _number(c.get("band_position_pct")) is not None
    trend_value = c.get("band_position_pct") if band_available else c.get("momentum_60d_pct")
    trend_period = c.get("band_252d_period") if band_available else c.get("momentum_60d_period")
    trend_score_value = c.get("band_score") if band_available else c.get("momentum_60d_score")
    trend_basis = "252거래일 밴드" if band_available else ("60거래일 대체 추세" if trend_value is not None else None)
    premium, premium_exclusion = _validated_nav_premium(c)
    score_ready = score is not None and coverage is not None and coverage >= MIN_COVERAGE_PCT
    metrics = {
        "opportunity_score": {
            "value": score,
            "unit": "점",
            "coverage_pct": coverage,
            "as_of": target,
            "availability_status": "충족" if freshness == "current" and score_ready else "평가 불가",
        },
        "momentum_20d": _metric_evidence(momentum, "%", c.get("momentum_20d_period"), target, freshness, momentum is not None),
        "band_252d_position": _metric_evidence(c.get("band_position_pct"), "%", c.get("band_252d_period"), target, freshness, c.get("band_position_pct") is not None),
        "momentum_60d_alternative": _metric_evidence(c.get("momentum_60d_pct"), "%", c.get("momentum_60d_period"), target, freshness, c.get("momentum_60d_pct") is not None),
        "trend_score_input": _metric_evidence(trend_value, "%", trend_period, target, freshness, trend_value is not None),
        # KRX ETF 순자산총액/설정환매 집계는 공휴일·주말 포함 직전 1거래일(T-1, 최대 5일) 기준일 수 있음
        "fund_flow_20d": _metric_evidence(flow, "억원", c.get("fund_flow_period"), target, freshness, flow is not None, max_lag_days=5),
        "fund_flow_rate_20d": _metric_evidence(c.get("fund_flow_pct_20d"), "%", c.get("fund_flow_period"), target, freshness, c.get("fund_flow_pct_20d") is not None, max_lag_days=5),
        "fund_flow_relative_score": _metric_evidence(flow_score, "점", c.get("fund_flow_period"), target, freshness, flow_score is not None, max_lag_days=5),
        "momentum_score": _metric_evidence(c.get("momentum_score"), "점", c.get("momentum_20d_period"), target, freshness, c.get("momentum_score") is not None),
        "trend_score": _metric_evidence(trend_score_value, "점", trend_period, target, freshness, trend_score_value is not None),
    }
    # The existing 65% coverage rule permits the 52-week/60-day trend component to be absent
    # when the available momentum+flow weights still clear the threshold.
    current_core_inputs = all(metrics[key]["availability_status"] == "충족" for key in ("opportunity_score", "momentum_20d", "fund_flow_20d"))
    current = freshness == "current" and current_core_inputs
    # All decision gates are unknown when source dates cannot establish that inputs are current.
    gate_current = current
    sell_conditions = [
        _condition(score, "<", 35, gate_current, score is not None),
        _condition(momentum, "<=", -10, gate_current, momentum is not None),
        _condition(flow, "<", 0, gate_current, flow is not None),
    ]
    trim_conditions = [
        _condition(score, "<", 45, gate_current, score is not None),
        _condition(momentum, "<", -5, gate_current, momentum is not None),
        _condition(flow, "<", 0, gate_current, flow is not None),
    ]
    opportunity_conditions = {
        "strong_buy_review": [
            _condition(score, ">=", 75, gate_current, score is not None),
            _condition(momentum, ">=", 0, gate_current, momentum is not None),
            _condition(flow, ">", 0, gate_current, flow is not None),
        ],
        "buy_wait": [_condition(score, ">=", 60, gate_current, score is not None)],
        "watch": [_condition(score, ">=", 45, gate_current, score is not None)],
    }
    condition_rows = lambda rows: [
        {"actual": x["actual"], "operator": x["operator"], "threshold": x["threshold"], "status": x["status"]}
        for x in rows
    ]
    return {
        "schema_version": 1,
        "rule_version": DECISION_RULE_VERSION,
        "judgment_status": "current" if current else ("stale" if freshness == "stale" else "unknown"),
        "eligible_as_current_signal": current,
        "market_data": {
            "target_date": target,
            "target_date_source": (discovery or {}).get("judgment_target_date_source"),
            "market_data_as_of": _market_date((discovery or {}).get("market_data_as_of")),
            "source_as_of": _market_date((discovery or {}).get("source_as_of")),
            "fetched_at": (discovery or {}).get("fetched_at"),
            "observation_date": _market_date(c.get("observation_date")),
            "close_as_of": _market_date(c.get("close_as_of")),
            "freshness_status": freshness,
        },
        "metrics": metrics,
        "scoring_inputs": {
            "momentum": {"raw_value": momentum, "score": c.get("momentum_score"), "weight": OPPORTUNITY_WEIGHTS["momentum"], "period": c.get("momentum_20d_period")},
            "trend": {"basis": trend_basis, "raw_value": trend_value, "score": trend_score_value, "weight": OPPORTUNITY_WEIGHTS["band_52w"], "period": trend_period},
            "fund_flow_estimate": {"net_eok": flow, "rate_pct": c.get("fund_flow_pct_20d"), "relative_score": flow_score, "weight": OPPORTUNITY_WEIGHTS["etf_flow_estimate"], "period": c.get("fund_flow_period"), "method": c.get("fund_flow_method") or "AUM/NAV adjusted net creation-redemption estimate"},
            "missing_metric_policy": "가용 지표만 기존 가중치로 재정규화",
        },
        "price_check": {
            "close": _metric_evidence(c.get("close"), "원", {"start": c.get("close_as_of"), "end": c.get("close_as_of"), "observations": 1} if c.get("close_as_of") else None, target, freshness, c.get("close") is not None),
            "nav": _metric_evidence(c.get("nav"), "원", {"start": c.get("nav_as_of"), "end": c.get("nav_as_of"), "observations": 1} if c.get("nav_as_of") else None, target, freshness, c.get("nav") is not None),
            "premium_discount_pct": premium,
            "premium_status": "충족" if premium is not None and freshness == "current" else "평가 불가",
            "premium_exclusion_reason": premium_exclusion,
            "caution_condition": _condition(premium, ">=", NAV_PREMIUM_CAUTION_PCT, freshness == "current", premium is not None),
            "new_buy_block_condition": _condition(premium, ">=", NAV_PREMIUM_BLOCK_PCT, freshness == "current", premium is not None),
        },
        "rules": {
            "opportunity_weights": OPPORTUNITY_WEIGHTS,
            "minimum_coverage_pct": MIN_COVERAGE_PCT,
            "nav_premium_caution_pct": NAV_PREMIUM_CAUTION_PCT,
            "nav_premium_new_buy_block_pct": NAV_PREMIUM_BLOCK_PCT,
        },
        "holding_risk": {
            "sell_review": {"conditions": condition_rows(sell_conditions), "status": _combine_conditions(sell_conditions)},
            "trim_review": {"conditions": condition_rows(trim_conditions), "status": _combine_conditions(trim_conditions)},
            "recorded_action": (holding_result or {}).get("action"),
        },
        "opportunity": {
            "status": "evaluated" if current else "not_evaluable",
            "conditions": {
                name: {"conditions": condition_rows(rows), "status": _combine_conditions(rows)}
                for name, rows in opportunity_conditions.items()
            },
            "recorded_action": opportunity.get("action"),
        },
    }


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


def _w14_summary_fields(components):
    c = components or {}
    return {
        "model_version": c.get("w14_model_version"),
        "msci_momentum_score": _number(c.get("w14_msci_momentum_score")),
        "tsmom_score": _number(c.get("w14_tsmom_score")),
        "stability_score": _number(c.get("w14_stability_score")),
        "ann_volatility_60d_pct": _number(c.get("ann_volatility_60d_pct")),
        "drawdown_60d_pct": _number(c.get("drawdown_60d_pct")),
        "drawdown_252d_pct": _number(c.get("drawdown_252d_pct")),
        "mdd_252d_pct": _number(c.get("mdd_252d_pct")),
        "ret_12_1_pct": _number(c.get("ret_12_1_pct")),
        "ret_6_1_pct": _number(c.get("ret_6_1_pct")),
        "ret_3m_pct": _number(c.get("ret_3m_pct")),
        "ret_120d_pct": _number(c.get("ret_120d_pct")),
        "aum_eok": _number(c.get("aum_eok")),
        "avg_trading_value_20d_eok": _number(c.get("avg_trading_value_20d_eok")),
        "history_trading_days": c.get("history_trading_days"),
    }



def _build_etf_investor_flow_info(ticker, investor_flow_data):
    if not isinstance(investor_flow_data, dict):
        return None
    if investor_flow_data.get("status") not in ("success", "success_with_warnings"):
        return None
    tk = str(ticker or "").strip().upper()
    etf_flow = (investor_flow_data.get("etf_flows") or {}).get(tk)
    const_flow = (investor_flow_data.get("etf_constituent_flows") or {}).get(tk)
    if not etf_flow and not const_flow:
        return None
    return {
        "source": investor_flow_data.get("source"),
        "date_used": investor_flow_data.get("date_used"),
        "collected_at_kst": investor_flow_data.get("collected_at_kst"),
        "etf_flow": etf_flow,
        "constituent_flow": const_flow,
    }

def build_investment_actions(discovery, portfolio, holdings, risk, now=None, dart_data=None, disclosure_data=None, holdings_cache=None, corp_map=None, market_data=None, previous_actions=None, investor_flow_data=None):
    results = discovery.get("all_results") or discovery.get("top5") or []
    results, dart_status = apply_dart_scores(discovery, dart_data or {}, now=now, disclosure_data=disclosure_data, holdings_cache=holdings_cache, corp_map=corp_map, market_data=market_data)
    by_ticker = {str(x.get("ticker")): x for x in results if x.get("ticker")}
    held = {str(x.get("ticker")): x for x in (holdings or []) if x.get("ticker")}
    risk_score = _number((risk or {}).get("composite_score"))
    current_target_date = _market_date((discovery or {}).get("judgment_target_date"))

    prev_by_ticker = {}
    if isinstance(previous_actions, dict) and previous_actions.get("actions"):
        prev_target_date = _market_date(previous_actions.get("judgment_target_date"))
        if not prev_target_date:
            for row in previous_actions.get("actions") or []:
                prev_target_date = _market_date(row.get("judgment_target_date") or row.get("judgment_date"))
                if prev_target_date:
                    break
        # 같은 기준일 재실행 시에는 이전 상태를 적용하지 않아 멱등성을 보장한다.
        if not (current_target_date and prev_target_date and current_target_date == prev_target_date):
            prev_by_ticker = {
                str(row.get("ticker")): row
                for row in (previous_actions.get("actions") or [])
                if row.get("ticker")
            }

    actions = []
    for ticker, h in held.items():
        source = by_ticker.get(ticker)
        if source is None:
            unavailable_evidence = build_judgment_evidence(
                discovery, {"ticker": ticker, "components": {}}, {"score": None, "coverage_pct": 0, "action": "판단보류"},
                {"action": "판단보류"},
            )
            actions.append({
                "ticker": ticker, "name": h.get("name", ticker), "holding": True,
                "action": "판단보류", "action_label": action_display_label("판단보류"), "score": None, "coverage_pct": 0,
                "reason": "보유종목의 최신 ETF 분석 결과가 없습니다. 자료 확보 전 비중 조정 의견을 내지 않습니다.",
                "current_weight_pct": None,
                "judgment_evidence": unavailable_evidence,
                "judgment_status": unavailable_evidence["judgment_status"],
                "eligible_as_current_signal": False,
            })
            continue
        prev_row = prev_by_ticker.get(ticker) or {}
        opportunity = classify_opportunity_action(source, risk_score, prev_action=prev_row.get("opportunity_action") or prev_row.get("action"))
        result = classify_holding_action(source, opportunity, prev_holding_action=prev_row.get("holding_action") or prev_row.get("action"))
        evidence = build_judgment_evidence(discovery, source, opportunity, result)
        src_comp = source.get("components") or {}
        src_mom = _number(src_comp.get("momentum_20d_pct"))
        src_flow = _number(src_comp.get("fund_flow_net_eok") if src_comp.get("fund_flow_net_eok") is not None else src_comp.get("supply_net_eok"))
        src_jdate = _market_date(src_comp.get("judgment_target_date")) or current_target_date
        actions.append({
            "ticker": ticker, "name": h.get("name") or source.get("name", ticker),
            "holding": True, "score": result["score"], "coverage_pct": result["coverage_pct"],
            "scoring_model": opportunity.get("scoring_model"),
            "judgment_date": src_jdate,
            "momentum_20d_pct": src_mom,
            "components": {"momentum_20d_pct": src_mom, "fund_flow_20d_eok": src_flow},
            "investable": src_comp.get("investable"),
            "investability_failed_reasons": src_comp.get("investability_failed_reasons") or [],
            "crisis_bypass_triggered": bool(result.get("crisis_bypass_triggered")),
            "hysteresis_applied": bool(result.get("hysteresis_applied") or opportunity.get("hysteresis_applied")),
            "w14_metrics": _w14_summary_fields(src_comp),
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
            "investor_flow": _build_etf_investor_flow_info(ticker, investor_flow_data),
            "premium_discount_pct": opportunity.get("nav_premium_used_pct"),
            "nav_price_status": opportunity.get("nav_price_status"),
            "nav_price_notice": opportunity.get("nav_price_notice"),
            "nav_premium_exclusion_reason": opportunity.get("nav_premium_exclusion_reason"),
            "nav": source.get("components", {}).get("nav"),
            "close": source.get("components", {}).get("close"),
            "close_as_of": source.get("components", {}).get("close_as_of"),
            "nav_as_of": source.get("components", {}).get("nav_as_of"),
            "observation_date": source.get("components", {}).get("observation_date"),
            "judgment_target_date": source.get("components", {}).get("judgment_target_date"),
            "market_data_freshness_status": source.get("components", {}).get("market_data_freshness_status"),
            "premium_discount_status": source.get("components", {}).get("premium_discount_status"),
            "opportunity_action": opportunity["action"],
            "opportunity_reason": opportunity["reason"],
            "holding_action": result["action"],
            "holding_action_label": action_display_label(result["action"]),
            "holding_reason": result["reason"],
            "action": result["action"], "action_label": action_display_label(result["action"]), "reason": result["reason"],
            "judgment_evidence": evidence,
            "judgment_status": evidence["judgment_status"],
            "eligible_as_current_signal": evidence["eligible_as_current_signal"],
        })

    for ticker, item in by_ticker.items():
        if ticker in held:
            continue
        prev_row = prev_by_ticker.get(ticker) or {}
        result = classify_opportunity_action(item, risk_score, prev_action=prev_row.get("opportunity_action") or prev_row.get("action"))
        # 보유 여부와 무관하게 동일한 ETF 자체 데이터로 보유 관점 판정을 함께 계산한다.
        # 사용자의 수량·평단·손익은 이 계산에 전달하지 않는다.
        holding_result = classify_holding_action(item, result, prev_holding_action=prev_row.get("holding_action"))
        opportunity = result
        evidence = build_judgment_evidence(discovery, item, opportunity, holding_result)
        item_comp = item.get("components") or {}
        item_mom = _number(item_comp.get("momentum_20d_pct"))
        item_flow = _number(item_comp.get("fund_flow_net_eok") if item_comp.get("fund_flow_net_eok") is not None else item_comp.get("supply_net_eok"))
        item_jdate = _market_date(item_comp.get("judgment_target_date")) or current_target_date
        actions.append({
            "ticker": ticker, "name": item.get("name", ticker), "holding": False,
            "score": result["score"], "coverage_pct": result["coverage_pct"],
            "scoring_model": opportunity.get("scoring_model"),
            "judgment_date": item_jdate,
            "momentum_20d_pct": item_mom,
            "components": {"momentum_20d_pct": item_mom, "fund_flow_20d_eok": item_flow},
            "investable": item_comp.get("investable"),
            "investability_failed_reasons": item_comp.get("investability_failed_reasons") or [],
            "crisis_bypass_triggered": bool(holding_result.get("crisis_bypass_triggered")),
            "hysteresis_applied": bool(result.get("hysteresis_applied")),
            "w14_metrics": _w14_summary_fields(item_comp),
            "opportunity_action": result["action"], "opportunity_reason": result["reason"],
            "holding_action": holding_result["action"],
            "holding_action_label": action_display_label(holding_result["action"]),
            "holding_reason": holding_result["reason"],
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
            "investor_flow": _build_etf_investor_flow_info(ticker, investor_flow_data),
            "premium_discount_pct": result.get("nav_premium_used_pct"),
            "nav_price_status": result.get("nav_price_status"),
            "nav_price_notice": result.get("nav_price_notice"),
            "nav_premium_exclusion_reason": result.get("nav_premium_exclusion_reason"),
            "nav": item.get("components", {}).get("nav"),
            "close": item.get("components", {}).get("close"),
            "close_as_of": item.get("components", {}).get("close_as_of"),
            "nav_as_of": item.get("components", {}).get("nav_as_of"),
            "observation_date": item.get("components", {}).get("observation_date"),
            "judgment_target_date": item.get("components", {}).get("judgment_target_date"),
            "market_data_freshness_status": item.get("components", {}).get("market_data_freshness_status"),
            "premium_discount_status": item.get("components", {}).get("premium_discount_status"),
            "action": result["action"], "action_label": action_display_label(result["action"]), "reason": result["reason"],
            "judgment_evidence": evidence,
            "judgment_status": evidence["judgment_status"],
            "eligible_as_current_signal": evidence["eligible_as_current_signal"],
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

    buy_actions = [x for x in actions if not x["holding"] and x["action"] in ("매수 검토", "매수 검토(가격 주의)")]
    holding_actions = [x for x in actions if x["holding"]]
    return {
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "engine_version": "2.0",
        "judgment_target_date": current_target_date,
        "decision_evidence_schema_version": 1,
        "decision_rule_version": DECISION_RULE_VERSION,
        "market_risk_score": risk_score,
        "market_risk_is_separate_from_opportunity": True,
        "dart_is_included_in_opportunity_score": False,
        "constituent_signals_are_supporting_evidence_only": True,
        "market_risk_is_not_an_etf_action_gate": True,
        "dart_min_coverage_pct": DART_MIN_HOLDING_COVERAGE_PCT,
        "dart_min_scored_holdings": DART_MIN_SCORED_HOLDINGS,
        "dart_max_age_days": DART_MAX_AGE_DAYS,
        "holding_status_does_not_change_opportunity_score": True,
        "portfolio_weight_never_changes_asset_action": True,
        "account_specific_data_used": False,
        "account_level_allocation_in_scope": False,
        "holding_trim_sell_requires_multiple_etf_level_weak_signals": True,
        "rules": {
            "rule_version": DECISION_RULE_VERSION,
            "opportunity_weights": OPPORTUNITY_WEIGHTS,
            "w14_opportunity_weights": W14_OPPORTUNITY_WEIGHTS,
            "buy_entry_score": W14_BUY_ENTRY_SCORE,
            "buy_exit_score": W14_BUY_EXIT_SCORE,
            "crisis_bypass_enabled": True,
            "minimum_data_coverage_pct": MIN_COVERAGE_PCT,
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
        "disclaimer": "의견은 ETF 자체 데이터 기반의 규칙형 위기·기회 판정이며 자동 주문은 수행하지 않습니다. 구성 종목 분석은 보조 근거로만 사용합니다.",
    }


def validate_discovery_for_decisions(discovery):
    """Reject unverified/legacy inputs before replacing the last saved judgement."""
    results = (discovery or {}).get("all_results") or (discovery or {}).get("top5") or []
    target = _market_date((discovery or {}).get("judgment_target_date"))
    market_as_of = _market_date((discovery or {}).get("market_data_as_of"))
    source_as_of = _market_date((discovery or {}).get("source_as_of"))
    if (discovery or {}).get("universe_status") != "simplified_screen_ready" or not results:
        raise RuntimeError("ETF 분석 유니버스가 검증되지 않았거나 결과가 없습니다.")
    if not target or market_as_of != target or source_as_of != target:
        raise RuntimeError("KRX 원천 기준일과 판단 대상 거래일이 확인되지 않거나 일치하지 않습니다.")
    if (discovery or {}).get("judgment_target_date_source") != "daily_data_pipeline.target_market_date":
        raise RuntimeError("판단 대상 거래일의 독립 출처가 확인되지 않습니다.")
    if (discovery or {}).get("market_data_source_date_status") != "normal":
        raise RuntimeError("KRX 응답 기준일 검증이 정상 상태가 아닙니다.")
    if not (discovery or {}).get("fetched_at"):
        raise RuntimeError("KRX 수집 시각이 확인되지 않습니다.")
    return target


def save_investment_actions(discovery, result, path="data/investment_actions.json"):
    """Validate provenance before atomically replacing the last valid output."""
    validate_discovery_for_decisions(discovery)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as output_file:
        json.dump(result, output_file, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)


def main():
    def load(path, default):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return default

    discovery = load("data/etf_discovery.json", {})
    # Jarvis covers the market-wide DC-eligible ETF universe, not a personal account.
    # Never read account balances, holdings quantities, purchase prices, or allocations here.
    portfolio = {}
    holdings = []
    risk = load("data/risk_score.json", {})
    dart_data = load("data/dart_smart_scores.json", {})
    disclosure_data = load("data/constituent_disclosures.json", {})
    market_data = load("data/constituent_market_signals.json", {})
    holdings_cache = load("data/etf_holdings_cache.json", {"holdings": {}})
    corp_map = load("data/dart_corp_map.json", {"mapping": {}})
    if not discovery:
        raise SystemExit("ETF 발굴 자료가 없어 투자 의견 생성을 중단합니다.")
    try:
        validate_discovery_for_decisions(discovery)
    except RuntimeError as error:
        raise SystemExit(f"최신 판단 생성 중단; 마지막 정상 판단 보존: {error}") from error
    previous_actions = load("data/investment_actions.json", {})
    investor_flow_data = load("data/krx_investor_flow.json", {})
    result = build_investment_actions(discovery, portfolio, holdings, risk, dart_data=dart_data, disclosure_data=disclosure_data, holdings_cache=holdings_cache, corp_map=corp_map, market_data=market_data, previous_actions=previous_actions, investor_flow_data=investor_flow_data)
    os.makedirs("data", exist_ok=True)
    save_investment_actions(discovery, result)
    print(json.dumps(result["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
