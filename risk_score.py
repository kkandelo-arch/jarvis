"""
DC 자비스 - 위험도 스코어링 v1.4
개별 지표 수집 실패를 격리하고, 실제 확보된 지표의 가중치만 재정규화합니다.
데이터가 부족하면 임의의 0점으로 대체하지 않고 상태/커버리지를 명시합니다.
"""
import json
import os
from datetime import datetime, timedelta, timezone

import requests
import yfinance as yf

FRED_API_KEY = os.environ.get("FRED_API_KEY")
FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"

WEIGHTS = {
    "vix": 0.30,
    "high_yield_spread": 0.30,
    "yield_curve_10y2y": 0.20,
    "kospi_drawdown_pct": 0.20,
}
MIN_COVERAGE = 0.50


def get_fred_latest(series_id):
    if not FRED_API_KEY:
        raise RuntimeError("FRED_API_KEY 환경변수가 설정되지 않았습니다.")
    params = {
        "series_id": series_id,
        "api_key": FRED_API_KEY,
        "file_type": "json",
        "sort_order": "desc",
        "limit": 10,
    }
    response = requests.get(FRED_BASE, params=params, timeout=20)
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        # 인증정보가 포함될 수 있는 URL/query 및 응답 원문은 로그에 남기지 않습니다.
        raise RuntimeError(f"FRED {series_id} HTTP {response.status_code}") from exc
    observations = response.json().get("observations", [])
    for obs in observations:
        value = obs.get("value")
        if value not in (None, "", "."):
            return {"value": float(value), "date": obs.get("date")}
    raise ValueError(f"FRED {series_id}: 유효한 관측값이 없습니다.")


KST = timezone(timedelta(hours=9))
CLOSE_DONE_HM_KST = (15, 40)  # ci/run_guard.py CLOSE_DONE, system_health.py CLOSE_DONE_HM_KST와 같다 (W13)
KRX_INDEX_TICKERS = frozenset({"^KS11", "^KQ11"})  # 마감 전 행을 빼는 한국 지수 (미국 지수·VIX·환율은 그대로)


def drop_unclosed_krx_rows(history, now=None):
    """한국 지수 일봉에서 아직 마감하지 않은 행을 뺀다 (W13, F72).

    KST 날짜로 오늘보다 앞선 행은 둔다. 오늘 행은 15:40(장 마감 15:30 + 여유) 뒤에만 둔다.
    장중 일봉의 오늘 행은 요청 시점까지의 미완성 봉이라 종가로 쓰지 않는다(B29). 미래 날짜 행도 뺀다.
    """
    if history is None or len(history) == 0:
        return history
    now_kst = (now or datetime.now(timezone.utc)).astimezone(KST)
    today = now_kst.date()
    closed_today = (now_kst.hour, now_kst.minute) >= CLOSE_DONE_HM_KST
    index = history.index
    if getattr(index, "tz", None) is not None:
        index = index.tz_convert(KST)
    keep = [day < today or (day == today and closed_today) for day in index.date]
    return history.loc[keep]


def _closed_history(ticker, now=None, **kwargs):
    """Yahoo 일봉 조회. 한국 지수는 마감한 행만 돌려준다 (W13)."""
    history = yf.Ticker(ticker).history(**kwargs)
    if ticker in KRX_INDEX_TICKERS:
        return drop_unclosed_krx_rows(history, now)
    return history


def get_yahoo_latest(ticker):
    history = _closed_history(ticker, period="1mo")
    closes = history["Close"].dropna()
    if closes.empty:
        raise ValueError(f"{ticker}: 유효한 종가가 없습니다.")
    return {"value": float(closes.iloc[-1]), "date": str(closes.index[-1].date())}


def score_vix(vix):
    if vix < 15:
        return 10
    if vix < 25:
        return 35
    if vix < 35:
        return 70
    return 100


def score_hy_spread(spread):
    if spread < 3.5:
        return 10
    if spread < 5:
        return 40
    if spread < 7:
        return 70
    return 100


def score_yield_curve(spread_10y2y):
    if spread_10y2y < 0:
        return 80
    if spread_10y2y < 0.5:
        return 40
    return 10


def score_kospi_drawdown():
    history = _closed_history("^KS11", period="2mo")
    closes = history["Close"].dropna()
    if len(closes) < 5:
        raise ValueError("코스피 유효 종가가 5개 미만입니다.")
    window = closes.tail(20)
    median = window.median()
    cleaned = window[(window >= median * 0.8) & (window <= median * 1.2)]
    if cleaned.empty:
        raise ValueError("코스피 이상치 제거 후 유효 데이터가 없습니다.")
    high20 = cleaned.max()
    last = float(closes.iloc[-1])
    drawdown = (last / float(high20) - 1) * 100
    if drawdown > -2:
        score = 10
    elif drawdown > -5:
        score = 40
    elif drawdown > -10:
        score = 70
    else:
        score = 100
    return {
        "value": round(drawdown, 2),
        "score": score,
        "date": str(closes.index[-1].date()),
    }


MARKET_INDEX_TICKERS = {
    "kospi": ("^KS11", "코스피"),
    "kosdaq": ("^KQ11", "코스닥"),
    "sp500": ("^GSPC", "S&P500"),
    "nasdaq": ("^IXIC", "나스닥"),
    "dow": ("^DJI", "다우"),
    "usdkrw": ("KRW=X", "원달러환율"),
}


def get_daily_change(ticker_symbol):
    try:
        history = _closed_history(ticker_symbol, period="1mo")
        closes = history["Close"].dropna()
        if len(closes) < 2:
            raise ValueError("종가 데이터 2개 미만")
        recent = closes.tail(10)
        median = recent.median()
        cleaned = recent[(recent >= median * 0.75) & (recent <= median * 1.25)]
        if len(cleaned) < 2:
            cleaned = recent
        last, prev = float(cleaned.iloc[-1]), float(cleaned.iloc[-2])
        return {
            "value": round(last, 2),
            "change_pct": round((last / prev - 1) * 100, 2),
            "as_of": str(cleaned.index[-1].date()),
        }
    except Exception as exc:
        print(f"[경고] {ticker_symbol} 지수 조회 실패: {type(exc).__name__}: {exc}")
        return None


def get_market_indices():
    indices = {}
    for key, (symbol, label) in MARKET_INDEX_TICKERS.items():
        result = get_daily_change(symbol)
        indices[key] = {"label": label, **result} if result else {
            "label": label, "value": None, "change_pct": None, "as_of": None
        }
    return indices


def collect_component(name, collector, scorer, as_of_label):
    try:
        sample = collector()
        raw = sample["value"]
        score = scorer(raw)
        return {
            "raw": round(raw, 2),
            "score": score,
            "as_of": sample.get("date") or as_of_label,
            "status": "정상",
            "error": None,
        }
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        print(f"[경고] {name} 수집 실패: {message}")
        return {
            "raw": None,
            "score": None,
            "as_of": None,
            "status": "수집실패",
            "error": message[:180],
        }


def build_risk_result(components, market_indices=None, now=None):
    available_weight = sum(
        WEIGHTS[key] for key, item in components.items()
        if item.get("score") is not None and item.get("raw") is not None
    )
    coverage_pct = round(available_weight * 100)
    if available_weight < MIN_COVERAGE:
        raise ValueError(
            f"위험도 산출 보류: 지표 가용 가중치 {coverage_pct}% "
            f"(최소 {round(MIN_COVERAGE * 100)}% 필요)"
        )
    weighted = sum(
        item["score"] * WEIGHTS[key]
        for key, item in components.items()
        if item.get("score") is not None and item.get("raw") is not None
    )
    composite = round(weighted / available_weight)
    level = "안정" if composite < 30 else "주의" if composite < 55 else "경고" if composite < 80 else "위험"
    market_data_as_of = (components.get("kospi_drawdown_pct") or {}).get("as_of")
    if not market_data_as_of and market_indices:
        market_data_as_of = (market_indices.get("kospi") or {}).get("as_of")
    return {
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "market_data_as_of": market_data_as_of,
        "market_data_source": "Yahoo Finance KOSPI index history; FRED for macro components",
        "composite_score": composite,
        "level": level,
        "coverage_pct": coverage_pct,
        "available_weight": round(available_weight, 2),
        "weights_used": {
            key: round(WEIGHTS[key] / available_weight, 4)
            for key, item in components.items()
            if item.get("score") is not None and item.get("raw") is not None
        },
        "components": components,
        "market_indices": market_indices or {},
        "data_quality": {
            "status": "정상" if coverage_pct == 100 else "부분수집",
            "available_count": sum(1 for item in components.values() if item.get("score") is not None),
            "total_count": len(WEIGHTS),
            "missing": [key for key, item in components.items() if item.get("score") is None],
            "rule": "가용 지표의 원래 가중치 합으로 재정규화; 가용 가중치 50% 미만이면 산출 보류",
        },
    }


def main():
    components = {}
    # VIX는 FRED를 우선 사용하고, FRED 접근 실패 시 Yahoo Finance 값을 대체 소스로 사용합니다.
    vix = collect_component("VIX", lambda: get_fred_latest("VIXCLS"), score_vix, "FRED")
    if vix["score"] is None:
        vix = collect_component("VIX(Yahoo 대체)", lambda: get_yahoo_latest("^VIX"), score_vix, "Yahoo Finance")
        if vix["score"] is not None:
            vix["source"] = "Yahoo Finance (FRED 대체)"
    components["vix"] = vix
    components["high_yield_spread"] = collect_component(
        "하이일드 스프레드", lambda: get_fred_latest("BAMLH0A0HYM2"), score_hy_spread, "FRED"
    )
    components["yield_curve_10y2y"] = collect_component(
        "10년-2년 금리차", lambda: get_fred_latest("T10Y2Y"), score_yield_curve, "FRED"
    )
    try:
        dd = score_kospi_drawdown()
        components["kospi_drawdown_pct"] = {
            "raw": dd["value"], "score": dd["score"], "as_of": dd["date"],
            "status": "정상", "error": None,
        }
    except Exception as exc:
        print(f"[경고] 코스피 낙폭 수집 실패: {type(exc).__name__}: {exc}")
        components["kospi_drawdown_pct"] = {
            "raw": None, "score": None, "as_of": None, "status": "수집실패",
            "error": f"{type(exc).__name__}: {exc}"[:180],
        }

    market_indices = get_market_indices()
    result = build_risk_result(components, market_indices)

    os.makedirs("data", exist_ok=True)
    path = "data/risk_score.json"
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
