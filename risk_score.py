"""
DC 자비스 - 위험도 스코어링 v1.4
개별 지표 수집 실패를 격리하고, 실제 확보된 지표의 가중치만 재정규화합니다.
데이터가 부족하면 임의의 0점으로 대체하지 않고 상태/커버리지를 명시합니다.
"""
import json
import os
import re
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests
import yfinance as yf

try:
    import market_schedule as ms
except Exception:  # pragma: no cover - fallback when standalone
    ms = None

FRED_API_KEY = os.environ.get("FRED_API_KEY")
FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"
PORTAL_INDEX_URL = "https://apis.data.go.kr/1160100/GetMarketIndexInfoService_V2/getStockMarketIndex_V2"
PORTAL_INDEX_NAMES = {"^KS11": "코스피", "^KQ11": "코스닥"}
DEFAULT_RISK_SCORE_PATH = "data/risk_score.json"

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


def _last_closed_korean_session(now=None):
    now_kst = (now or datetime.now(timezone.utc)).astimezone(KST)
    d = now_kst.date()
    holidays = ms.KRX_HOLIDAYS if ms is not None else frozenset()
    is_session = lambda day: day.weekday() < 5 and day not in holidays
    if is_session(d) and (now_kst.hour, now_kst.minute) >= CLOSE_DONE_HM_KST:
        return d
    d -= timedelta(days=1)
    while not is_session(d):
        d -= timedelta(days=1)
    return d


def _parse_iso_date(value):
    s = str(value or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    if len(s) >= 10 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s[:10]):
        return date.fromisoformat(s[:10])
    return None


def _portal_service_key():
    return (os.environ.get("DATA_GO_KR_SERVICE_KEY") or "").strip()


def fetch_portal_index_closes(ticker, now=None, lookback_days=130, session=None, timeout=20):
    """공공데이터포털 지수시세 API(F4·F57)에서 코스피/코스닥 일별 종가 DataFrame을 조회한다."""
    idx_name = PORTAL_INDEX_NAMES.get(ticker)
    key = _portal_service_key()
    if not idx_name or not key:
        return pd.DataFrame(columns=["Close"])
    now_kst = (now or datetime.now(timezone.utc)).astimezone(KST)
    begin_dt = (now_kst.date() - timedelta(days=lookback_days)).strftime("%Y%m%d")
    client = session or requests
    try:
        response = client.get(
            PORTAL_INDEX_URL,
            params={
                "serviceKey": key,
                "resultType": "json",
                "numOfRows": 120,
                "pageNo": 1,
                "idxNm": idx_name,
                "beginBasDt": begin_dt,
            },
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"data.go.kr 지수시세 요청 실패: {type(exc).__name__}") from None
    if response.status_code != 200:
        raise RuntimeError(f"data.go.kr 지수시세 HTTP {response.status_code}")
    payload = response.json()
    root = payload.get("response") or {}
    header = root.get("header") or {}
    if str(header.get("resultCode")) != "00":
        raise RuntimeError(f"data.go.kr 지수시세 오류: {header.get('resultCode')} {header.get('resultMsg')}")
    body = root.get("body") or {}
    items = (body.get("items") or {})
    rows = items.get("item", []) if isinstance(items, dict) else []
    if isinstance(rows, dict):
        rows = [rows]
    parsed = {}
    for row in rows:
        if str(row.get("idxNm") or "").strip() != idx_name:
            continue
        bas_dt = _parse_iso_date(row.get("basDt"))
        raw_clpr = str(row.get("clpr") or "").replace(",", "").strip()
        if not bas_dt or not raw_clpr:
            continue
        try:
            val = float(raw_clpr)
        except ValueError:
            continue
        if val > 0:
            parsed[bas_dt] = val
    if not parsed:
        return pd.DataFrame(columns=["Close"])
    ordered = sorted(parsed.items())
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d, _ in ordered], tz="Asia/Seoul")
    frame = pd.DataFrame({"Close": [v for _, v in ordered]}, index=idx)
    return drop_unclosed_krx_rows(frame, now=now)


def merge_korean_index_history(yahoo_history, portal_history):
    """Yahoo 일봉에 공공데이터포털 확정 종가를 날짜 기준으로 보완 병합한다 (S7+ / R16)."""
    def _to_date_map(frame):
        out = {}
        if frame is None or len(frame) == 0 or "Close" not in frame.columns:
            return out
        series = frame["Close"].dropna()
        idx = series.index
        if getattr(idx, "tz", None) is not None:
            idx = idx.tz_convert(KST)
        for ts, val in zip(idx, series.values):
            out[ts.date()] = float(val)
        return out

    ymap = _to_date_map(yahoo_history)
    pmap = _to_date_map(portal_history)
    if not pmap:
        return yahoo_history, False
    yahoo_max = max(ymap) if ymap else None
    merged = dict(ymap)
    used_portal = False
    for d, val in pmap.items():
        if d not in merged:
            merged[d] = val
            used_portal = True
        elif yahoo_max is not None and d > yahoo_max:
            merged[d] = val
            used_portal = True
    if not used_portal:
        return yahoo_history, False
    ordered = sorted(merged.items())
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d, _ in ordered], tz="Asia/Seoul")
    return pd.DataFrame({"Close": [v for _, v in ordered]}, index=idx), True


def _closed_history(ticker, now=None, **kwargs):
    """Yahoo 일봉 조회. 한국 지수는 마감한 행만 돌려준다 (W13)."""
    history = yf.Ticker(ticker).history(**kwargs)
    if ticker in KRX_INDEX_TICKERS:
        return drop_unclosed_krx_rows(history, now)
    return history


def _closed_history_with_portal_fallback(ticker, now=None, **kwargs):
    """한국 지수 조회 시 Yahoo 결측·지연이면 승인된 공공데이터포털 지수시세로 교차 보완한다 (S7+ / F57 / R16)."""
    yahoo_err = None
    try:
        history = _closed_history(ticker, now=now, **kwargs)
    except Exception as exc:
        yahoo_err = exc
        history = pd.DataFrame(columns=["Close"])

    if ticker not in PORTAL_INDEX_NAMES:
        if yahoo_err is not None:
            raise yahoo_err
        return history, False

    closes = history["Close"].dropna() if (history is not None and "Close" in history.columns) else pd.Series(dtype=float)
    last_date = None
    if not closes.empty:
        idx = closes.index
        if getattr(idx, "tz", None) is not None:
            idx = idx.tz_convert(KST)
        last_date = idx[-1].date()
    target_session = _last_closed_korean_session(now=now)
    needs_portal = closes.empty or (last_date is not None and last_date < target_session)

    if needs_portal and _portal_service_key():
        try:
            portal_frame = fetch_portal_index_closes(ticker, now=now)
            merged, used_portal = merge_korean_index_history(history, portal_frame)
            if used_portal:
                print(f"[정보] {ticker} Yahoo 기준일({last_date}) 지연·결측 → 공공데이터포털 지수시세로 보완")
                return merged, True
        except Exception as exc:
            # R16: 대체 경로 실패는 원래 결과보다 나빠지면 안 된다.
            print(f"[경고] {ticker} 공공데이터포털 지수시세 보완 실패(Yahoo 결과 유지): {type(exc).__name__}: {str(exc)[:180]}")

    if yahoo_err is not None and (history is None or len(history) == 0):
        raise yahoo_err
    return history, False


def get_yahoo_latest(ticker):
    history = _closed_history(ticker, period="1mo")
    closes = history["Close"].dropna()
    if closes.empty:
        raise ValueError(f"{ticker}: 유효한 종가가 없습니다.")
    return {"value": float(closes.iloc[-1]), "date": str(closes.index[-1].date())}


def _piecewise_linear(value, points):
    """구간별 선형 보간으로 계단식 점수 절벽을 제거한다 (B52)."""
    val = float(value)
    if val <= points[0][0]:
        return round(points[0][1])
    for idx in range(1, len(points)):
        x0, y0 = points[idx - 1]
        x1, y1 = points[idx]
        if val <= x1:
            ratio = (val - x0) / (x1 - x0) if x1 != x0 else 0.0
            return round(y0 + ratio * (y1 - y0))
    return round(points[-1][1])


def score_vix(vix):
    return _piecewise_linear(vix, [
        (12.0, 5.0),
        (15.0, 15.0),
        (20.0, 30.0),
        (25.0, 50.0),
        (30.0, 72.0),
        (35.0, 88.0),
        (45.0, 100.0),
    ])


def score_hy_spread(spread):
    return _piecewise_linear(spread, [
        (3.0, 5.0),
        (3.5, 15.0),
        (4.5, 38.0),
        (5.5, 62.0),
        (7.0, 85.0),
        (9.0, 100.0),
    ])


def score_yield_curve(spread_10y2y):
    # 역전(-)이 깊을수록 고위험, 양(+)으로 충분히 정상화되면 저위험
    return _piecewise_linear(spread_10y2y, [
        (-1.0, 100.0),
        (-0.5, 90.0),
        (0.0, 75.0),
        (0.25, 48.0),
        (0.5, 25.0),
        (1.0, 10.0),
    ])


def score_kospi_drawdown_value(drawdown_pct):
    # 60거래일(약 3개월) 고점 대비 낙폭(%) 연속 점수화
    return _piecewise_linear(drawdown_pct, [
        (-20.0, 100.0),
        (-15.0, 90.0),
        (-10.0, 72.0),
        (-5.0, 42.0),
        (-2.0, 18.0),
        (0.0, 8.0),
    ])


def score_kospi_drawdown(now=None):
    history, used_portal = _closed_history_with_portal_fallback("^KS11", now=now, period="4mo")
    closes = history["Close"].dropna()
    if len(closes) < 5:
        raise ValueError("코스피 유효 종가가 5개 미만입니다.")
    window = closes.tail(60)
    median = window.median()
    cleaned = window[(window >= median * 0.75) & (window <= median * 1.25)]
    if cleaned.empty:
        raise ValueError("코스피 이상치 제거 후 유효 데이터가 없습니다.")
    high60 = cleaned.max()
    last = float(closes.iloc[-1])
    drawdown = (last / float(high60) - 1) * 100
    score = score_kospi_drawdown_value(drawdown)
    return {
        "value": round(drawdown, 2),
        "score": score,
        "date": str(closes.index[-1].date()),
        "window_days": int(len(window)),
        "source": "data.go.kr Market Index API (Yahoo fallback)" if used_portal else "Yahoo Finance",
    }


MARKET_INDEX_TICKERS = {
    "kospi": ("^KS11", "코스피"),
    "kosdaq": ("^KQ11", "코스닥"),
    "sp500": ("^GSPC", "S&P500"),
    "nasdaq": ("^IXIC", "나스닥"),
    "dow": ("^DJI", "다우"),
    "usdkrw": ("KRW=X", "원달러환율"),
}


def get_daily_change(ticker_symbol, now=None):
    try:
        history, used_portal = _closed_history_with_portal_fallback(ticker_symbol, now=now, period="1mo")
        closes = history["Close"].dropna()
        if len(closes) < 2:
            raise ValueError("종가 데이터 2개 미만")
        recent = closes.tail(10)
        median = recent.median()
        cleaned = recent[(recent >= median * 0.75) & (recent <= median * 1.25)]
        if len(cleaned) < 2:
            cleaned = recent
        last, prev = float(cleaned.iloc[-1]), float(cleaned.iloc[-2])
        result = {
            "value": round(last, 2),
            "change_pct": round((last / prev - 1) * 100, 2),
            "as_of": str(cleaned.index[-1].date()),
        }
        if used_portal:
            result["source"] = "data.go.kr Market Index API (Yahoo fallback)"
        return result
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


COMPONENT_DISPLAY_META = {
    "vix": ("VIX 공포지수", lambda v: f"{v:.1f}"),
    "high_yield_spread": ("하이일드 스프레드", lambda v: f"{v:.2f}%p"),
    "yield_curve_10y2y": ("미 장단기 금리차(10Y-2Y)", lambda v: f"{v:+.2f}%p"),
    "kospi_drawdown_pct": ("코스피 60일 고점대비", lambda v: f"{v:+.1f}%"),
}

RISK_LEVEL_META = {
    "안정": ("🟢 안정", "거시 스트레스 낮음 · 정상 기준에 따라 보유·매수후보 점검"),
    "주의": ("🟡 주의", "일부 지표 변동성 확대 · 고위험 테마 신규 진입 신중"),
    "경고": ("🟠 경고", "스트레스 심화 · 보유 ETF 위험 점검 및 분할 접근"),
    "위험": ("🔴 위험", "복합 위기 구간 · 방어 비중 점검 및 매도/축소 신호 우선 확인"),
}


def build_risk_result(components, market_indices=None, now=None):
    available_items = [
        (key, item)
        for key, item in components.items()
        if key in WEIGHTS and item.get("score") is not None and item.get("raw") is not None
    ]
    available_weight = sum(WEIGHTS[key] for key, _ in available_items)
    coverage_pct = round(available_weight * 100)
    if available_weight < MIN_COVERAGE:
        raise ValueError(
            f"위험도 산출 보류: 지표 가용 가중치 {coverage_pct}% "
            f"(최소 {round(MIN_COVERAGE * 100)}% 필요)"
        )
    weighted = sum(item["score"] * WEIGHTS[key] for key, item in available_items)
    base_composite = round(weighted / available_weight)

    # CISS 개념 적용(B52): 2개 이상 지표가 동시에 고스트레스(>=75점)면 복합 위기 가산
    high_stress_count = sum(1 for _, item in available_items if item["score"] >= 75)
    synergy_bonus = 10 if high_stress_count >= 3 else (5 if high_stress_count == 2 else 0)
    composite = min(100, base_composite + synergy_bonus)

    level = "안정" if composite < 30 else "주의" if composite < 55 else "경고" if composite < 80 else "위험"
    level_badge, action_guide = RISK_LEVEL_META[level]

    ranked_drivers = sorted(available_items, key=lambda pair: (-pair[1]["score"], -WEIGHTS[pair[0]]))
    top_drivers = []
    for key, item in ranked_drivers[:2]:
        label, fmt = COMPONENT_DISPLAY_META.get(key, (key, lambda v: str(v)))
        display_val = fmt(float(item["raw"]))
        top_drivers.append({
            "key": key,
            "label": label,
            "raw": item["raw"],
            "display": display_val,
            "score": item["score"],
        })
    driver_text = ", ".join(f"{d['label']} {d['display']}({d['score']}점)" for d in top_drivers)
    synergy_note = f" · 복합위기 +{synergy_bonus}점" if synergy_bonus > 0 else ""
    summary_text = f"{level_badge}({composite}점{synergy_note}) · 주요 원인: {driver_text}" if driver_text else f"{level_badge}({composite}점)"

    market_data_as_of = (components.get("kospi_drawdown_pct") or {}).get("as_of")
    if not market_data_as_of and market_indices:
        market_data_as_of = (market_indices.get("kospi") or {}).get("as_of")
    kospi_src = (components.get("kospi_drawdown_pct") or {}).get("source") or ""
    if "data.go.kr" in kospi_src:
        source_label = "Yahoo Finance + data.go.kr Market Index API (KOSPI fallback); FRED for macro components"
    else:
        source_label = "Yahoo Finance KOSPI index history; FRED for macro components"
    return {
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "market_data_as_of": market_data_as_of,
        "market_data_source": source_label,
        "composite_score": composite,
        "base_composite_score": base_composite,
        "synergy_bonus": synergy_bonus,
        "high_stress_count": high_stress_count,
        "level": level,
        "level_badge": level_badge,
        "summary_text": summary_text,
        "action_guide": action_guide,
        "top_drivers": top_drivers,
        "coverage_pct": coverage_pct,
        "available_weight": round(available_weight, 2),
        "weights_used": {
            key: round(WEIGHTS[key] / available_weight, 4)
            for key, _ in available_items
        },
        "components": components,
        "market_indices": market_indices or {},
        "data_quality": {
            "status": "정상" if coverage_pct == 100 else "부분수집",
            "available_count": len(available_items),
            "total_count": len(WEIGHTS),
            "missing": [key for key, item in components.items() if item.get("score") is None],
            "rule": "가용 지표의 원래 가중치 합으로 재정규화 + 동시 고스트레스(>=75점) 2개(+5)/3개+(+10) 복합 가산; 가용 가중치 50% 미만이면 산출 보류",
        },
    }


def load_existing_risk_score(path=DEFAULT_RISK_SCORE_PATH):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def preserve_newer_kospi_snapshot(new_result, previous_result, now=None):
    """기준일 회귀 차단(Monotonic Watermark, S7+ / F110 / B48).

    이미 확보된 정상 KOSPI·지수 스냅샷보다 새 수집 기준일이 과거이거나 결측이면
    과거 값으로 덮어쓰지 않고 직전 정상 스냅샷을 유지하며 사유를 기록한다.
    """
    if not isinstance(previous_result, dict):
        return new_result

    prev_comps = previous_result.get("components") or {}
    new_comps = dict(new_result.get("components") or {})
    prev_indices = previous_result.get("market_indices") or {}
    new_indices = {k: dict(v) for k, v in (new_result.get("market_indices") or {}).items()}

    prev_kospi = prev_comps.get("kospi_drawdown_pct") or {}
    new_kospi = new_comps.get("kospi_drawdown_pct") or {}
    prev_date = _parse_iso_date(prev_kospi.get("as_of") or previous_result.get("market_data_as_of"))
    new_date = _parse_iso_date(new_kospi.get("as_of") or new_result.get("market_data_as_of"))

    guarded = False
    reasons = []

    if prev_date and prev_kospi.get("score") is not None and prev_kospi.get("raw") is not None:
        if new_date is None or new_date < prev_date:
            preserved = dict(prev_kospi)
            preserved["preserved_from_previous"] = True
            preserved["regression_guard_note"] = (
                f"새 수집 기준일({new_date.isoformat() if new_date else '없음'})이 "
                f"기존({prev_date.isoformat()})보다 앞서 직전 정상값 유지"
            )
            new_comps["kospi_drawdown_pct"] = preserved
            guarded = True
            reasons.append(f"kospi_drawdown_pct({prev_date.isoformat()} 유지, 새 수집 {new_date.isoformat() if new_date else '없음'})")

    # 개별 시장 지수(kospi/kosdaq 등)도 기준일 회귀 차단
    for key, prev_item in prev_indices.items():
        if not isinstance(prev_item, dict) or prev_item.get("value") is None:
            continue
        p_dt = _parse_iso_date(prev_item.get("as_of"))
        n_item = new_indices.get(key) or {}
        n_dt = _parse_iso_date(n_item.get("as_of"))
        if p_dt and (n_dt is None or n_dt < p_dt or n_item.get("value") is None):
            kept = dict(prev_item)
            kept["preserved_from_previous"] = True
            new_indices[key] = kept
            guarded = True
            reasons.append(f"market_indices.{key}({p_dt.isoformat()} 유지)")

    if not guarded:
        return new_result

    ts_raw = new_result.get("timestamp")
    now_dt = now
    if now_dt is None and ts_raw:
        try:
            now_dt = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
        except ValueError:
            now_dt = None
    rebuilt = build_risk_result(new_comps, new_indices, now=now_dt)
    rebuilt["regression_guard_applied"] = True
    rebuilt["regression_guard_reason"] = "; ".join(reasons)
    return rebuilt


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
        if dd.get("source") and dd["source"] != "Yahoo Finance":
            components["kospi_drawdown_pct"]["source"] = dd["source"]
    except Exception as exc:
        print(f"[경고] 코스피 낙폭 수집 실패: {type(exc).__name__}: {exc}")
        components["kospi_drawdown_pct"] = {
            "raw": None, "score": None, "as_of": None, "status": "수집실패",
            "error": f"{type(exc).__name__}: {exc}"[:180],
        }

    market_indices = get_market_indices()
    result = build_risk_result(components, market_indices)

    os.makedirs("data", exist_ok=True)
    path = DEFAULT_RISK_SCORE_PATH
    previous = load_existing_risk_score(path)
    result = preserve_newer_kospi_snapshot(result, previous)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
