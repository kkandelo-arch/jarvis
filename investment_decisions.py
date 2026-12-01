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
CONCENTRATION_REVIEW_PCT = 50
NAV_PREMIUM_CAUTION_PCT = 1.0
NAV_PREMIUM_BLOCK_PCT = 3.0


def _number(value):
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def calculate_opportunity(item):
    """Legacy discovery schema를 호환하면서 시장위험·백테스트를 기회점수에서 제외."""
    c = item.get("components") or {}
    metrics = {
        "momentum": _number(c.get("momentum_score")) if _number(c.get("momentum_20d_pct")) is not None else None,
        "band_52w": (_number(c.get("band_score")) if _number(c.get("band_position_pct")) is not None
                     else (_number(c.get("momentum_60d_score")) if _number(c.get("momentum_60d_pct")) is not None else None)),
        "supply": _number(c.get("fund_flow_score") if c.get("fund_flow_score") is not None else c.get("supply_score"))
            if (c.get("fund_flow_net_eok") is not None or c.get("supply_net_eok") is not None) else None,
        "dart": _number(c.get("smart_score")) if c.get("smart_score_available") and _number(c.get("dart_coverage_pct")) is not None and _number(c.get("dart_coverage_pct")) >= DART_MIN_HOLDING_COVERAGE_PCT and int(c.get("dart_scored_holdings_count") or 0) >= DART_MIN_SCORED_HOLDINGS else None,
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
    """보유 여부와 무관하게 모든 ETF에 동일하게 적용하는 종목 자체의 투자 기회 판정."""
    calc = calculate_opportunity(item)
    if calc["score"] is None:
        return {**calc, "action": "판단보류", "reason": "기회지표 데이터 충족률이 기준 미달입니다."}

    c = item.get("components") or {}
    score = calc["score"]
    mom = _number(c.get("momentum_20d_pct"))
    supply = _number(c.get("fund_flow_net_eok") if c.get("fund_flow_net_eok") is not None else c.get("supply_net_eok"))
    risk = _number(market_risk_score)

    premium = _number(c.get("premium_discount_pct"))
    if risk is not None and risk >= 80:
        action = "매수 대기"
        reason = "종목 기회점수와 별개로 시장 위험도가 높아 신규 진입은 대기합니다."
        if premium is not None and premium >= NAV_PREMIUM_BLOCK_PCT:
            reason += f" NAV 대비 프리미엄도 {premium:.2f}%로 높습니다."
    elif premium is not None and premium >= NAV_PREMIUM_BLOCK_PCT:
        action = "매수 대기"
        reason = f"NAV 대비 프리미엄이 {premium:.2f}%로 높아 현재 가격의 추격매수를 보류합니다. 괴리 정상화와 원인을 확인한 뒤 재평가합니다."
    elif score >= 75 and (mom is None or mom >= 0) and (supply is None or supply > 0):
        if (risk is not None and risk >= 55) or (premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT):
            action = "분할 매수 검토"
            reason = "종목 기회 신호는 양호하지만 시장 위험 또는 NAV 괴리가 있어 분할 접근을 검토합니다."
        else:
            action = "매수 검토"
            reason = "기회점수와 가격 추세·ETF 순설정 흐름이 함께 양호합니다."
    elif score >= 60:
        action = "매수 대기"
        reason = "관심을 유지하되 추세·ETF 설정/환매 흐름의 추가 확인이 필요합니다."
    elif score >= 45:
        action = "관망"
        reason = "현재 기회 신호가 충분히 강하지 않습니다."
    else:
        action = "신규 투자 제외"
        reason = "현재 지표 조합에서 신규 투자 매력이 낮습니다."
    return {**calc, "action": action, "reason": reason}


def classify_holding_action(item, opportunity):
    """보유 판단은 종목의 논리 훼손 신호로만 결정하며 보유 비중은 참조하지 않는다."""
    if opportunity["score"] is None:
        return {**opportunity, "action": "판단보류",
                "reason": "종목 분석 데이터가 부족합니다. 자료 확보 전 매도·축소 판단을 보류합니다."}

    c = item.get("components") or {}
    score = opportunity["score"]
    mom = _number(c.get("momentum_20d_pct"))
    supply = _number(c.get("supply_net_eok"))

    # 투자 논리 훼손: 낮은 기회점수 + 중기 가격추세 급락 + 자금흐름 이탈이 동시 확인될 때만 매도 검토.
    if score < 35 and mom is not None and mom <= -10 and supply is not None and supply < 0:
        return {**opportunity, "action": "매도 검토",
                "reason": "종목 기회점수·가격 추세·자금흐름이 동시에 악화됐습니다. 투자 논리 훼손 여부를 우선 점검합니다."}
    if score < 45 and mom is not None and mom < -5 and supply is not None and supply < 0:
        return {**opportunity, "action": "비중 축소 검토",
                "reason": "종목 기회점수와 가격 추세·ETF 순환매 흐름이 함께 약화됐습니다. 악화 지속성과 회복 가능성을 확인합니다."}
    premium = _number(c.get("premium_discount_pct"))
    if premium is not None and premium >= NAV_PREMIUM_BLOCK_PCT:
        return {**opportunity, "action": "보유 유지",
                "reason": f"보유자산의 투자 논리 훼손 신호는 매도 기준에 미달하지만 NAV 대비 프리미엄이 {premium:.2f}%로 높습니다. 보유는 유지하되 추가매수는 괴리 정상화 전까지 보류합니다."}
    if score >= 75 and (mom is None or mom >= 0) and (supply is None or supply > 0):
        note = (f" NAV 프리미엄 {premium:.2f}%를 고려해 추가매수는 분할 접근이 적절합니다."
                if premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT else "")
        return {**opportunity, "action": "비중 확대 검토",
                "reason": "종목 자체의 기회 신호가 강하고 추세·ETF 순설정 흐름도 양호합니다. 추가 매수는 별도 위험한도 확인 후 검토합니다." + note}
    base_reason = "현재 종목 자체의 투자 논리가 훼손됐다는 복합 신호가 확인되지 않았습니다. 보유 비중만으로 축소하지 않습니다."
    if premium is not None and premium >= NAV_PREMIUM_CAUTION_PCT:
        base_reason += f" 다만 NAV 프리미엄 {premium:.2f}%로 추가매수 가격은 주의가 필요합니다."
    return {**opportunity, "action": "보유 유지", "reason": base_reason}


def classify_action(item, is_holding, market_risk_score):
    """하위 호환용 래퍼. 신규/보유 구분은 최종 행동에만 적용한다."""
    opportunity = classify_opportunity_action(item, market_risk_score)
    if not is_holding:
        return opportunity
    holding = classify_holding_action(item, opportunity)
    return {**holding, "opportunity_action": opportunity["action"],
            "opportunity_reason": opportunity["reason"]}

def apply_dart_scores(discovery, dart_data, now=None):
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
    for item in results:
        entry = score_map.get(str(item.get("ticker")))
        c = item.setdefault("components", {})
        valid = bool(fresh and entry and entry.get("dart_applicable") is True
            and float(entry.get("dart_applicable_weight_pct") or 0) >= 30
            and _number(entry.get("coverage_pct")) is not None
            and float(entry.get("coverage_pct")) >= DART_MIN_HOLDING_COVERAGE_PCT
            and float(entry.get("freshness_coverage_pct") or 0) >= DART_MIN_HOLDING_COVERAGE_PCT
            and int(entry.get("fresh_scored_holdings_count") or 0) >= DART_MIN_SCORED_HOLDINGS
            and int(entry.get("scored_holdings_count") or 0) >= DART_MIN_SCORED_HOLDINGS
            and _number(entry.get("smart_score")) is not None)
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
        c["dart_holdings_weight_source"] = entry.get("holdings_weight_source") if entry else None
        c["dart_holdings_weight_coverage_pct"] = entry.get("holdings_weight_coverage_pct") if entry else None
        c["dart_holdings_unweighted_count"] = entry.get("holdings_unweighted_count", 0) if entry else 0
        c["dart_holdings_unweighted_items"] = entry.get("holdings_unweighted_items", []) if entry else []
        c["dart_holdings_definition"] = entry.get("holdings_definition") if entry else None
        c["dart_as_of"] = stamp if valid else None
    return results, {"timestamp": stamp, "fresh": fresh,
        "scoring_model": (dart_data or {}).get("scoring_model"),
        "matched_etf_count": sum(1 for x in results if x.get("components", {}).get("smart_score_available"))}


def build_investment_actions(discovery, portfolio, holdings, risk, now=None, dart_data=None):
    results = discovery.get("all_results") or discovery.get("top5") or []
    results, dart_status = apply_dart_scores(discovery, dart_data or {}, now=now)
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
            "status": ("집중도 검토" if weight_pct is not None and weight_pct >= CONCENTRATION_REVIEW_PCT else "정상 범위") if weight_pct is not None else "평가 미완료",
        })

    valued_total_pct = sum(x["current_weight_pct"] for x in valued if x["current_weight_pct"] is not None)

    concentration = {
        "valuation_complete": valuation_complete,
        "total_eval_amount": round(total_value) if valuation_complete else None,
        "items": valued,
        "largest_position_pct": max((x["current_weight_pct"] for x in valued if x["current_weight_pct"] is not None), default=None),
        "target_weights": None,
        "target_weight_status": "미설정",
        "target_weight_note": "투자기간·손실감내도·현금비중·종목별 한도를 확인하지 않고 목표 비중을 임의로 만들지 않습니다.",
        "rebalance_status": ("평가 자료 부족으로 비중 판정 보류" if not valuation_complete else "비중 점검 필요" if any(x["status"] == "집중도 검토" for x in valued) else "현재 자료 기준 집중도 경보 없음"),
        "valued_weight_total_pct": round(valued_total_pct, 2),
    }

    buy_actions = [x for x in actions if not x["holding"] and x["action"] in ("매수 검토", "분할 매수 검토")]
    holding_actions = [x for x in actions if x["holding"]]
    return {
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "engine_version": "1.4",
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
            "concentration_review_threshold_pct": CONCENTRATION_REVIEW_PCT,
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
    if not discovery:
        raise SystemExit("ETF 발굴 자료가 없어 투자 의견 생성을 중단합니다.")
    result = build_investment_actions(discovery, portfolio, holdings, risk, dart_data=dart_data)
    os.makedirs("data", exist_ok=True)
    tmp = "data/investment_actions.json.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    os.replace(tmp, "data/investment_actions.json")
    print(json.dumps(result["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
