"""DC 자비스 투자 행동 판정 엔진.

시장 위험과 개별 ETF 기회 점수를 분리한다. 결측 지표는 0점으로 취급하지 않고,
가용 지표의 원래 가중치만 재정규화한다. 목표 비중은 투자자 제약조건이 없으므로 임의 생성하지 않는다.
"""
import json
import os
from datetime import datetime, timezone

OPPORTUNITY_WEIGHTS = {
    "momentum": 0.30,
    "band_52w": 0.15,
    "supply": 0.25,
    "dart": 0.20,
}
MIN_COVERAGE_PCT = 65
CONCENTRATION_REVIEW_PCT = 50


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
        "momentum": _number(c.get("momentum_score")),
        "band_52w": _number(c.get("band_score")),
        "supply": _number(c.get("supply_score")) if c.get("supply_net_eok") is not None else None,
        "dart": _number(c.get("smart_score")) if c.get("smart_score_available") else None,
    }
    available = {k: v for k, v in metrics.items() if v is not None}
    weight = sum(OPPORTUNITY_WEIGHTS[k] for k in available)
    coverage = round(weight / sum(OPPORTUNITY_WEIGHTS.values()) * 100)
    if coverage < MIN_COVERAGE_PCT or not available:
        return {
            "score": None, "coverage_pct": coverage, "status": "판단보류",
            "missing": [k for k, v in metrics.items() if v is None],
        }
    score = round(sum(available[k] * OPPORTUNITY_WEIGHTS[k] for k in available) / weight)
    return {
        "score": score, "coverage_pct": coverage,
        "status": "정상" if coverage == 100 else "부분수집",
        "missing": [k for k, v in metrics.items() if v is None],
    }


def classify_action(item, is_holding, market_risk_score):
    calc = calculate_opportunity(item)
    if calc["score"] is None:
        return {**calc, "action": "판단보류", "reason": "기회지표 데이터 충족률이 기준 미달입니다."}

    c = item.get("components") or {}
    score = calc["score"]
    mom = _number(c.get("momentum_20d_pct"))
    supply = _number(c.get("supply_net_eok"))
    risk = _number(market_risk_score)

    if is_holding:
        # 손실률만으로 매도하지 않는다. 가격추세와 수급의 동시 악화가 확인될 때만 검토.
        if score < 35 and mom is not None and mom <= -10 and supply is not None and supply < 0:
            action = "매도 검토"
            reason = "기회점수 저하와 가격 모멘텀·수급 악화가 함께 관찰됩니다. 투자 논리 훼손 여부를 확인해야 합니다."
        elif score < 45 and mom is not None and mom < -5 and supply is not None and supply < 0:
            action = "비중 축소 검토"
            reason = "기회점수와 추세·수급이 모두 약합니다. 포트폴리오 내 역할과 중복 노출을 점검해야 합니다."
        elif score >= 70 and (mom is None or mom >= 0) and (supply is None or supply >= 0):
            action = "비중 확대 검토"
            reason = "기회점수와 추세·수급이 양호합니다. 목표 위험한도 안에서만 확대를 검토합니다."
        else:
            action = "보유 유지"
            reason = "현재 자료만으로 비중 변경을 확정할 근거가 부족합니다. 손실률만으로 매도하지 않습니다."
        return {**calc, "action": action, "reason": reason}

    if risk is not None and risk >= 80:
        return {**calc, "action": "매수 대기", "reason": "시장 위험도가 높은 구간입니다. 신규 매수보다 위험 완화와 가격 안정 확인을 우선합니다."}
    if score >= 75 and (mom is None or mom >= 0) and (supply is None or supply > 0):
        if risk is not None and risk >= 55:
            return {**calc, "action": "분할 매수 검토", "reason": "개별 ETF 기회는 양호하지만 시장 위험이 높아 일괄 매수보다 분할 접근이 적절합니다."}
        return {**calc, "action": "매수 검토", "reason": "기회점수와 가격 추세·수급이 함께 양호합니다. 가격·유동성 확인 후 검토합니다."}
    if score >= 60:
        return {**calc, "action": "매수 대기", "reason": "관심을 유지하되 추세·수급의 추가 확인이 필요합니다."}
    if score >= 45:
        return {**calc, "action": "관망", "reason": "현재 기회 신호가 충분히 강하지 않습니다."}
    return {**calc, "action": "신규 투자 제외", "reason": "현재 지표 조합에서 신규 투자 매력이 낮습니다."}


def build_investment_actions(discovery, portfolio, holdings, risk, now=None):
    results = discovery.get("all_results") or discovery.get("top5") or []
    by_ticker = {str(x.get("ticker")): x for x in results if x.get("ticker")}
    held = {str(x.get("ticker")): x for x in (holdings or []) if x.get("ticker")}
    risk_score = _number((risk or {}).get("composite_score"))

    actions = []
    for ticker, h in held.items():
        source = by_ticker.get(ticker)
        if source is None:
            actions.append({
                "ticker": ticker, "name": h.get("name", ticker), "holding": True,
                "action": "판단보류", "score": None, "coverage_pct": 0,
                "reason": "보유종목의 최신 ETF 분석 결과가 없습니다. 자료 확보 전 비중 조정 의견을 내지 않습니다.",
                "current_weight_pct": None,
            })
            continue
        result = classify_action(source, True, risk_score)
        actions.append({
            "ticker": ticker, "name": h.get("name") or source.get("name", ticker),
            "holding": True, "score": result["score"], "coverage_pct": result["coverage_pct"],
            "action": result["action"], "reason": result["reason"],
        })

    for ticker, item in by_ticker.items():
        if ticker in held:
            continue
        result = classify_action(item, False, risk_score)
        actions.append({
            "ticker": ticker, "name": item.get("name", ticker), "holding": False,
            "score": result["score"], "coverage_pct": result["coverage_pct"],
            "action": result["action"], "reason": result["reason"],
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
        "engine_version": "1.0",
        "market_risk_score": risk_score,
        "market_risk_is_separate_from_opportunity": True,
        "rules": {
            "opportunity_weights": OPPORTUNITY_WEIGHTS,
            "minimum_data_coverage_pct": MIN_COVERAGE_PCT,
            "market_risk_buy_caution_threshold": 55,
            "market_risk_buy_block_threshold": 80,
            "concentration_review_threshold_pct": CONCENTRATION_REVIEW_PCT,
            "no_sell_based_on_unrealized_loss_alone": True,
        },
        "summary": {
            "new_buy_review_count": len(buy_actions),
            "holding_review_count": len(holding_actions),
            "holdings_trim_or_sell_review_count": sum(x["action"] in ("비중 축소 검토", "매도 검토") for x in holding_actions),
            "judgement_pending_count": sum(x["action"] == "판단보류" for x in actions),
        },
        "portfolio": concentration,
        "actions": actions,
        "source_timestamps": {
            "discovery": discovery.get("timestamp"),
            "portfolio": (portfolio or {}).get("timestamp"),
            "risk": (risk or {}).get("timestamp"),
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
    if not discovery:
        raise SystemExit("ETF 발굴 자료가 없어 투자 의견 생성을 중단합니다.")
    result = build_investment_actions(discovery, portfolio, holdings, risk)
    os.makedirs("data", exist_ok=True)
    tmp = "data/investment_actions.json.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    os.replace(tmp, "data/investment_actions.json")
    print(json.dumps(result["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
