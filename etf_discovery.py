"""
DC 자비스 - ETF 발굴 엔진 v3.0
시장 위험도와 ETF 자체의 매수기회를 완전히 분리한다.
데이터 누락은 0점으로 처리하지 않고, 가용 지표만 재정규화하며 커버리지로 판단 가능 여부를 통제한다.
백테스트는 검증 상태로만 표시하고 현재 점수에 곱하지 않는다.
"""
import json
import os
from datetime import datetime, timedelta, timezone

from pykrx import stock
from send_push import send_notification

EXCLUDE_KEYWORDS = ["레버리지", "인버스", "곱버스", "국고채", "국채", "미국채", "회사채", "단기채", "종합채권", "채권형", "머니마켓", "금리", "(H)", "커버드콜"]
BASE_WEIGHTS = {"momentum_20d": 0.30, "trend_60d": 0.25, "supply_flow": 0.35, "volume": 0.10}
MIN_COVERAGE_FOR_DECISION = 0.65
TODAY = datetime.now()
FROM_1Y = (TODAY - timedelta(days=380)).strftime("%Y%m%d")
FROM_20D = (TODAY - timedelta(days=40)).strftime("%Y%m%d")
TO = TODAY.strftime("%Y%m%d")


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        print(f"[경고] {path} 로드 실패: {exc}")
        return default


def load_universe():
    universe, seen = [], set()
    ranking = read_json("data/etf_top30.json", {})
    for item in ranking.get("top30", []):
        ticker = item.get("ticker")
        if ticker and ticker not in seen:
            universe.append((ticker, item.get("name", ticker), "기본 감시 · " + item.get("category", "분류대기")))
            seen.add(ticker)
    custom = read_json("data/custom_universe.json", [])
    for item in custom if isinstance(custom, list) else []:
        ticker = item.get("ticker")
        if ticker and ticker not in seen:
            universe.append((ticker, item.get("name", ticker), "사용자추가"))
            seen.add(ticker)
    print(f"[정보] 발굴 대상 {len(universe)}개")
    return universe


def load_market_risk():
    data = read_json("data/risk_score.json", {})
    score = data.get("composite_score")
    return {
        "score": score if isinstance(score, (int, float)) else None,
        "level": data.get("level", "데이터부족"),
        "timestamp": data.get("timestamp"),
        "coverage_pct": data.get("coverage_pct"),
    }


def load_backtest_validation():
    bt = read_json("data/backtest_result.json", {})
    result = {}
    for item in bt.get("per_etf", []):
        group = item.get("buy_signal_group", {})
        count, win_rate = group.get("count", 0), group.get("win_rate_pct")
        if count >= 30 and win_rate is not None:
            label = "표본충분"
        elif count > 0 and win_rate is not None:
            label = "표본제한"
        elif item.get("total_test_points", 0) >= 30:
            label = "매수신호표본없음"
        else:
            label = "검증전"
        result[item.get("ticker")] = {
            "label": label, "sample_count": count, "win_rate_pct": win_rate,
            "method": bt.get("method"),
            "compatibility": "참고용(현행 기회점수 모델과 상이)",
        }
    return result


def load_smart_scores():
    data = read_json("data/dart_smart_scores.json", {})
    result = {}
    for item in data.get("results", []):
        ticker = item.get("ticker")
        if not ticker:
            continue
        result[ticker] = {
            "smart_score": item.get("smart_score"),
            "weighted_avg_growth_pct": item.get("weighted_avg_growth_pct"),
            "oldest_financial_data_as_of": item.get("oldest_financial_data_as_of"),
            "analysis_status": item.get("analysis_status"),
            "analysis_reason": item.get("analysis_reason"),
            "financial_data_as_of": item.get("financial_data_as_of"),
            "report_periods": item.get("report_periods", []),
            "analysis_scope": item.get("analysis_scope"),
            "holdings_total_count": item.get("holdings_total_count"),
            "top_n_holdings_count": item.get("top_n_holdings_count"),
            "top_n_weight_coverage_pct": item.get("top_n_weight_coverage_pct"),
            "mapped_weight_coverage_pct": item.get("mapped_weight_coverage_pct"),
            "financial_data_weight_coverage_pct": item.get("financial_data_weight_coverage_pct"),
            "growth_comparable_weight_coverage_pct": item.get("growth_comparable_weight_coverage_pct"),
            "scored_weight_coverage_pct": item.get("scored_weight_coverage_pct"),
            "score_capped": item.get("score_capped"),
            "holdings_date": item.get("holdings_date"),
        }
    return result


def score_return(value, low=-10.0, high=10.0):
    if value is None:
        return None
    return round(max(0, min(100, (value - low) / (high - low) * 100)))


def score_supply_flow(ticker, ohlcv):
    """순매수액을 ETF 거래대금으로 나눠 규모 차이를 보정한다."""
    try:
        df = stock.get_etf_trading_volume_and_value(FROM_20D, TO, ticker, "거래대금", "순매수")
        if df is None or df.empty:
            return None, None, "데이터없음", None, None
        inst_col = next((c for c in ["기관합계", "기관"] if c in df.columns), None)
        foreign_col = next((c for c in ["외국인합계", "외국인"] if c in df.columns), None)
        if not inst_col and not foreign_col:
            return None, None, "컬럼확인필요", None, None
        inst = float(df[inst_col].fillna(0).sum()) if inst_col else None
        foreign = float(df[foreign_col].fillna(0).sum()) if foreign_col else None
        traded = float(ohlcv["거래대금"].dropna().tail(20).sum()) if "거래대금" in ohlcv.columns else 0.0
        if traded <= 0:
            return None, None, "거래대금분모없음", inst, foreign
        net = (inst or 0.0) + (foreign or 0.0)
        ratio_pct = net / traded * 100
        score = round(max(0, min(100, 50 + ratio_pct * 12.5)))
        leader = "기관" if abs(inst or 0.0) >= abs(foreign or 0.0) else "외국인"
        return round(ratio_pct, 3), score, leader, round(inst, 0) if inst is not None else None, round(foreign, 0) if foreign is not None else None
    except Exception as exc:
        print(f"[경고] {ticker} 수급 조회 실패: {exc}")
        return None, None, "조회실패", None, None


def evaluate_volume(ohlcv, momentum_pct):
    # 최근 5거래일과 그 직전 20거래일을 겹치지 않게 비교한다.
    if "거래량" not in ohlcv.columns:
        return None, None, "데이터부족"
    volumes = ohlcv["거래량"].dropna()
    if len(volumes) < 25:
        return None, None, "데이터부족"
    base = float(volumes.iloc[-25:-5].mean())
    recent = float(volumes.iloc[-5:].mean())
    if base <= 0:
        return None, None, "데이터부족"
    ratio = recent / base
    # 거래량 급증은 가격 방향에 따라 매수·매도 압력으로 구분한다.
    direction = 1 if momentum_pct is not None and momentum_pct > 0 else -1 if momentum_pct is not None and momentum_pct < 0 else 0
    score = round(max(0, min(100, 50 + (ratio - 1) * 25 * direction)))
    label = "급증" if ratio >= 1.5 else "증가" if ratio >= 1.15 else "보통" if ratio >= 0.8 else "감소"
    return round(ratio, 2), score, label


def make_reason(components, coverage, decision):
    parts = []
    mom = components.get("momentum_20d_pct")
    trend = components.get("trend_60d_pct")
    flow = components.get("supply_flow_ratio_pct")
    if mom is not None:
        parts.append(f"20일 {mom:+.1f}%")
    if trend is not None:
        parts.append(f"60일 {trend:+.1f}%")
    if flow is not None:
        parts.append(f"기관·외국인 순매수/거래대금 {flow:+.2f}%")
    if components.get("volume_ratio_5d_20d") is not None:
        parts.append(f"거래량 배율 {components['volume_ratio_5d_20d']:.2f}")
    parts.append(f"지표 충족률 {coverage}%")
    if decision == "판단보류":
        parts.append("필수 데이터 부족")
    return " · ".join(parts)


def classify_opportunity(score, coverage):
    if coverage < MIN_COVERAGE_FOR_DECISION:
        return "판단보류"
    if score >= 75:
        return "매수기회"
    if score >= 60:
        return "관심"
    if score >= 45:
        return "관망"
    return "기회부족"


def main():
    market_risk = load_market_risk()
    validation_map = load_backtest_validation()
    smart_map = load_smart_scores()
    universe = load_universe()
    if not universe:
        raise SystemExit("[중단] 발굴 대상이 없습니다. 기존 결과 보존.")

    results = []
    for ticker, name, origin in universe:
        if any(word in name for word in EXCLUDE_KEYWORDS):
            continue
        try:
            ohlcv = stock.get_etf_ohlcv_by_date(FROM_1Y, TO, ticker)
            if ohlcv is None or ohlcv.empty:
                results.append({
                    "ticker": ticker, "name": name, "origin": origin,
                    "decision": "판단보류", "opportunity_score": None, "coverage_pct": 0,
                    "reason": "시세 데이터 없음", "components": {},
                    "backtest_validation": validation_map.get(ticker, {"label": "검증전", "sample_count": 0}),
                })
                continue

            closes = ohlcv["종가"].dropna()
            mom = (float(closes.iloc[-1]) / float(closes.iloc[-21]) - 1) * 100 if len(closes) >= 21 else None
            trend = (float(closes.iloc[-1]) / float(closes.iloc[-61]) - 1) * 100 if len(closes) >= 61 else None
            mom_score = score_return(mom)
            trend_score = score_return(trend)
            flow_raw, flow_score, leader, institution_net, foreign_net = score_supply_flow(ticker, ohlcv)
            vol_ratio, vol_score, vol_label = evaluate_volume(ohlcv, mom)

            components = {
                "momentum_20d_pct": round(mom, 2) if mom is not None else None,
                "momentum_20d_score": mom_score,
                "trend_60d_pct": round(trend, 2) if trend is not None else None,
                "trend_60d_score": trend_score,
                "supply_flow_ratio_pct": flow_raw,
                "supply_flow_score": flow_score,
                "institution_net_buy_value": institution_net,
                "foreign_net_buy_value": foreign_net,
                "volume_ratio_5d_20d": vol_ratio,
                "volume_score": vol_score,
                "volume_evaluation": vol_label,
                "band_position_pct": round((float(closes.iloc[-1]) - float(closes.tail(250).min())) /
                    (float(closes.tail(250).max()) - float(closes.tail(250).min())) * 100, 1)
                    if len(closes) >= 250 and float(closes.tail(250).max()) != float(closes.tail(250).min()) else None,
                "dart_smart_score_reference": smart_map.get(ticker, {}).get("smart_score"),
                "dart_weighted_avg_growth_pct": smart_map.get(ticker, {}).get("weighted_avg_growth_pct"),
                "dart_oldest_financial_data_as_of": smart_map.get(ticker, {}).get("oldest_financial_data_as_of"),
                "dart_analysis_status": smart_map.get(ticker, {}).get("analysis_status", "DART 결과 미확보"),
                "dart_analysis_reason": smart_map.get(ticker, {}).get("analysis_reason"),
                "dart_financial_data_as_of": smart_map.get(ticker, {}).get("financial_data_as_of"),
                "dart_financial_report_periods": smart_map.get(ticker, {}).get("report_periods", []),
                "dart_analysis_scope": smart_map.get(ticker, {}).get("analysis_scope"),
                "dart_holdings_total_count": smart_map.get(ticker, {}).get("holdings_total_count"),
                "dart_top_n_holdings_count": smart_map.get(ticker, {}).get("top_n_holdings_count"),
                "dart_top_n_weight_coverage_pct": smart_map.get(ticker, {}).get("top_n_weight_coverage_pct"),
                "dart_mapped_weight_coverage_pct": smart_map.get(ticker, {}).get("mapped_weight_coverage_pct"),
                "dart_financial_data_weight_coverage_pct": smart_map.get(ticker, {}).get("financial_data_weight_coverage_pct"),
                "dart_growth_comparable_weight_coverage_pct": smart_map.get(ticker, {}).get("growth_comparable_weight_coverage_pct"),
                "dart_scored_weight_coverage_pct": smart_map.get(ticker, {}).get("scored_weight_coverage_pct"),
                "dart_score_capped": smart_map.get(ticker, {}).get("score_capped"),
                "dart_holdings_date": smart_map.get(ticker, {}).get("holdings_date"),
                "dart_score_used": False,
            }

            available = {
                "momentum_20d": mom_score,
                "trend_60d": trend_score,
                "supply_flow": flow_score,
                "volume": vol_score,
            }
            valid_weight = sum(BASE_WEIGHTS[k] for k, v in available.items() if v is not None)
            coverage = round(valid_weight * 100)
            if valid_weight > 0:
                score = round(sum(BASE_WEIGHTS[k] * v for k, v in available.items() if v is not None) / valid_weight)
            else:
                score = None
            decision = classify_opportunity(score, valid_weight) if score is not None else "판단보류"
            validation = validation_map.get(ticker, {"label": "검증전", "sample_count": 0, "win_rate_pct": None})
            result = {
                "ticker": ticker, "name": name, "origin": origin,
                "decision": decision, "opportunity_score": score, "adjusted_score": score,
                "coverage_pct": coverage, "available_weight": round(valid_weight, 2),
                "reason": make_reason(components, coverage, decision),
                "market_risk": market_risk,
                "backtest_validation": validation,
                "components": components,
                "leading_actor": leader,
                "volume_evaluation": vol_label or "데이터부족",
                "stars": max(1, min(5, round(score / 20))) if score is not None else 0,
            }
            results.append(result)
            print(f"[발굴] {name} {decision} 점수={score} 커버리지={coverage}%")
        except Exception as exc:
            print(f"[경고] {name}({ticker}) 처리 실패: {exc}")
            results.append({
                "ticker": ticker, "name": name, "origin": origin, "decision": "판단보류",
                "opportunity_score": None, "adjusted_score": None, "coverage_pct": 0,
                "reason": f"분석 오류: {type(exc).__name__}", "components": {},
                "backtest_validation": validation_map.get(ticker, {"label": "검증전", "sample_count": 0}),
            })

    if not results:
        raise SystemExit("[중단] 발굴 결과가 없습니다. 기존 결과 보존.")
    order = {"매수기회": 0, "관심": 1, "관망": 2, "판단보류": 3, "기회부족": 4}
    results.sort(key=lambda x: (order.get(x["decision"], 9), -(x["opportunity_score"] or -1)))
    candidates = [r for r in results if r["decision"] == "매수기회"]
    output = {
        "version": "3.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scanned_count": len(results),
        "market_risk": market_risk,
        "ranking_basis": "ETF 자체의 추세·수급·거래량 기반 기회점수. 시장 위험도와 독립 산출.",
        "universe_note": "기본 30개는 거래대금과 기초노출 분산으로 구성한 감시대상이며 매수추천 순위가 아님. 동일 지수·테마 중복은 제한.",
        "weights": BASE_WEIGHTS,
        "minimum_coverage_pct": int(MIN_COVERAGE_FOR_DECISION * 100),
        "note": "백테스트는 검증상태로만 표시하며 점수에 곱하지 않음. DART 스마트점수는 ETF 구성종목 연결이 검증되지 않아 점수에 반영하지 않음.",
        "decision_counts": {k: sum(1 for r in results if r["decision"] == k) for k in ["매수기회", "관심", "관망", "판단보류", "기회부족"]},
        "top5": results[:5],
        "all_results": results,
    }
    os.makedirs("data", exist_ok=True)
    with open("data/etf_discovery.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    # DART workflow에서 화면 데이터만 재생성할 때 중복 푸시를 보내지 않도록 제어한다.
    disable_push = os.environ.get("DISABLE_PUSH_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}
    if not disable_push:
        for r in candidates[:5]:
            send_notification(
                title=f"🎯 DC 자비스 매수기회 · {r['name']}",
                body=f"기회점수 {r['opportunity_score']} · 시장위험 {market_risk['level']}\n{r['reason']}",
                url="https://kkandelo-arch.github.io/jarvis/",
            )


if __name__ == "__main__":
    main()
