"""
DC 자비스 - ETF 백테스팅 v3.0 (비공식 pykrx 제거 · 공식 KRX/포털 API 및 캐시 재사용)
W14-3(7년 비교 실측) 검증 지표인 위험조정 모멘텀 + 추세 점수를 기준으로
주요 DC ETF의 과거 20거래일 선행 수익률 유효성을 검증합니다.
전 종목 수집 실패 시 기존 data/backtest_result.json을 덮어쓰지 않고 보존합니다.
"""
import json
from json_io import atomic_write_json
from market_schedule import is_trading_day
import math
import os
from datetime import datetime, timedelta, timezone

import pandas as pd

import krx_openapi
from json_io import sanitize_json_value

KST = timezone(timedelta(hours=9))
DEFAULT_OUTPUT_PATH = "data/backtest_result.json"
DEFAULT_CACHE_DIR = ".cache/etf_market_history"
DEFAULT_MASTER_PATH = "data/dc_etf_universe.json"
DEFAULT_LOOKBACK_DAYS = 730
DEFAULT_MIN_POINTS = 320

FALLBACK_TICKERS = [
    ("069500", "KODEX 200"),
    ("360750", "TIGER 미국S&P500"),
    ("133690", "TIGER 미국나스닥100"),
    ("148070", "KOSEF 국고채10년"),
    ("305080", "TIGER 미국채10년선물"),
    ("132030", "KODEX 골드선물(H)"),
]


def load_target_tickers(master_path=DEFAULT_MASTER_PATH, limit=30):
    """DC 유니버스 상위 대표 종목을 읽고 없으면 기본 대표 6종목을 돌려준다."""
    try:
        with open(master_path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        items = doc.get("etfs") or doc.get("items") or (doc if isinstance(doc, list) else [])
        picked = []
        seen = set()
        for row in items:
            if not isinstance(row, dict):
                continue
            t = str(row.get("ticker") or "").strip().zfill(6)
            if not t.isdigit() or len(t) != 6 or t in seen:
                continue
            if row.get("dc_eligible") is False:
                continue
            seen.add(t)
            picked.append((t, str(row.get("name") or t)))
            if len(picked) >= limit:
                break
        if picked:
            return picked
    except Exception:
        pass
    return list(FALLBACK_TICKERS)


def _load_closes_from_cache(tickers, cache_dir=DEFAULT_CACHE_DIR, max_days=800):
    wanted = {str(t).zfill(6) for t in tickers}
    series_map = {t: {} for t in wanted}
    if not cache_dir or not os.path.isdir(cache_dir):
        return series_map
    files = sorted(
        f for f in os.listdir(cache_dir)
        if f.endswith(".json") and len(f) >= 13 and f[:8].isdigit()
    )[-max_days:]
    for fname in files:
        day_key = fname[:8]
        fpath = os.path.join(cache_dir, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                payload = json.load(f)
            rows = payload.get("rows") if isinstance(payload, dict) else payload
            if not isinstance(rows, dict):
                continue
            for t in wanted:
                rec = rows.get(t)
                if isinstance(rec, dict):
                    val = rec.get("close") if rec.get("close") is not None else rec.get("종가")
                    if val is not None and float(val) > 0:
                        series_map[t][day_key] = float(val)
        except Exception:
            continue
    return series_map


def _save_day_closes_to_cache(cache_dir, bas_dd, df):
    """공식 API 일별 조회 결과의 유효 종가를 일별 캐시 파일로 저장해 다음 백테스트에서 재사용한다."""
    if not cache_dir or df is None or len(df) == 0 or "종가" not in df.columns:
        return
    rows = {}
    for idx, raw_val in df["종가"].items():
        code = str(idx).strip().zfill(6)
        if not code.isdigit() or len(code) != 6:
            continue
        if isinstance(raw_val, pd.Series):
            raw_val = raw_val.iloc[0]
        try:
            val = float(raw_val)
        except (TypeError, ValueError):
            continue
        if val > 0 and not math.isnan(val):
            rows[code] = {"close": val}
    if not rows:
        return
    try:
        os.makedirs(cache_dir, exist_ok=True)
        fpath = os.path.join(cache_dir, f"{bas_dd}.json")
        if os.path.exists(fpath):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    existing = json.load(f)
                # etf_discovery가 저장한 rich 메타 캐시(success/fetched_at 포함)는 축약본으로 덮어쓰지 않는다.
                if isinstance(existing, dict) and ("success" in existing or "fetched_at" in existing):
                    return
                prev_rows = existing.get("rows") if isinstance(existing, dict) else {}
                if isinstance(prev_rows, dict):
                    merged = dict(prev_rows)
                    merged.update(rows)
                    rows = merged
            except Exception:
                pass
        tmp_path = f"{fpath}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(sanitize_json_value({"bas_dd": bas_dd, "rows": rows}), f, ensure_ascii=False, allow_nan=False)
        os.replace(tmp_path, fpath)
    except Exception:
        pass


def _business_dates_back(lookback_days=DEFAULT_LOOKBACK_DAYS, now=None):
    base = (now or datetime.now(KST)).date()
    out = []
    for offset in range(lookback_days, -1, -1):
        d = base - timedelta(days=offset)
        if is_trading_day(d):
            out.append(d.strftime("%Y%m%d"))
    return out


def fetch_close_series_map(
    tickers,
    cache_dir=DEFAULT_CACHE_DIR,
    lookback_days=DEFAULT_LOOKBACK_DAYS,
    min_points=DEFAULT_MIN_POINTS,
    now=None,
):
    """공식 일별 캐시(.cache/etf_market_history)를 우선 사용하고 부족 시 공식 API(krx_openapi.fetch_etf_daily_trade)로 날짜별 일괄 보완 후 캐시에 저장한다."""
    wanted = [str(t).zfill(6) for t in tickers]
    series_map = _load_closes_from_cache(wanted, cache_dir=cache_dir)

    sufficient = all(len(series_map.get(t, {})) >= min_points for t in wanted)
    if not sufficient:
        existing_days = set()
        for day_dict in series_map.values():
            existing_days.update(day_dict.keys())
        for bas_dd in _business_dates_back(lookback_days=lookback_days, now=now):
            if bas_dd in existing_days:
                continue
            try:
                df = krx_openapi.fetch_etf_daily_trade(bas_dd)
            except Exception:
                continue
            if df is None or len(df) == 0 or "종가" not in df.columns:
                continue
            if krx_openapi.etf_daily_frame_problem(df, requested_date=bas_dd):
                continue
            _existing_cache_path = os.path.join(cache_dir, f"{bas_dd}.json")
            _preserve_rich = False
            if os.path.isfile(_existing_cache_path):
                try:
                    with open(_existing_cache_path, "r", encoding="utf-8") as _cf:
                        _existing_payload = json.load(_cf)
                    if isinstance(_existing_payload, dict) and (
                        "fetched_at" in _existing_payload or "success" in _existing_payload
                    ):
                        _preserve_rich = True
                except Exception:
                    pass
            if not _preserve_rich:
                _save_day_closes_to_cache(cache_dir, bas_dd, df)
            for t in wanted:
                if t in df.index:
                    raw_val = df.loc[t, "종가"]
                    if isinstance(raw_val, pd.Series):
                        raw_val = raw_val.iloc[0]
                    try:
                        val = float(raw_val)
                    except (TypeError, ValueError):
                        continue
                    if val > 0 and not math.isnan(val):
                        series_map[t][bas_dd] = val

    out = {}
    for t in wanted:
        ordered = sorted(series_map.get(t, {}).items())
        if ordered:
            idx = pd.to_datetime([d for d, _ in ordered], format="%Y%m%d")
            out[t] = pd.Series([v for _, v in ordered], index=idx, dtype=float)
        else:
            out[t] = pd.Series(dtype=float)
    return out


def score_risk_adjusted_momentum(closes):
    """W14-3 검증 지표(위험조정 6M-1M 모멘텀 + 60일 추세) 기반 0~100 점수."""
    if closes is None or len(closes) < 65:
        return None
    c = closes.dropna().astype(float)
    if len(c) < 65:
        return None
    rets = c.pct_change().dropna()
    vol = float(rets.tail(60).std()) * math.sqrt(252) if len(rets) >= 20 else 0.0
    vol = max(vol, 0.08)

    p_now = float(c.iloc[-1])
    p_21 = float(c.iloc[-22]) if len(c) >= 22 else float(c.iloc[0])
    p_base = float(c.iloc[-126]) if len(c) >= 126 else float(c.iloc[0])
    if p_base <= 0 or p_21 <= 0:
        return None
    mom_ex_1m = (p_21 / p_base) - 1.0
    risk_adj = mom_ex_1m / vol

    ma60 = float(c.tail(60).mean())
    trend_gap = (p_now / ma60 - 1.0) if ma60 > 0 else 0.0

    mom_score = max(0.0, min(100.0, 50.0 + risk_adj * 25.0))
    trend_score = max(0.0, min(100.0, 50.0 + trend_gap * 300.0))
    return round(mom_score * 0.65 + trend_score * 0.35, 2)


def evaluate_ticker_series(ticker, name, closes, horizon=20, buy_threshold=65.0):
    """종목 시계열에서 매수 신호 발생 후 horizon 거래일 수익률 통계를 계산한다."""
    if closes is None or len(closes) < 85 + horizon:
        return None
    c = closes.dropna().astype(float)
    if len(c) < 85 + horizon:
        return None
    signals = []
    for i in range(65, len(c) - horizon, 5):
        score = score_risk_adjusted_momentum(c.iloc[: i + 1])
        if score is None:
            continue
        if score >= buy_threshold:
            fwd = (float(c.iloc[i + horizon]) / float(c.iloc[i]) - 1.0) * 100.0
            signals.append(fwd)
    if not signals:
        return {
            "ticker": ticker,
            "name": name,
            "signals": 0,
            "win_rate": None,
            "avg_return_pct": None,
            "confidence": "표본부족",
        }
    wins = sum(1 for r in signals if r > 0)
    win_rate = round((wins / len(signals)) * 100.0, 1)
    avg_ret = round(sum(signals) / len(signals), 2)
    if len(signals) < 5:
        confidence = "표본부족"
    elif win_rate >= 60.0 and avg_ret > 0:
        confidence = "높음"
    elif win_rate >= 48.0 and avg_ret >= 0:
        confidence = "보통"
    else:
        confidence = "낮음"
    return {
        "ticker": ticker,
        "name": name,
        "signals": len(signals),
        "win_rate": win_rate,
        "avg_return_pct": avg_ret,
        "confidence": confidence,
    }


def run_backtest(
    output_path=DEFAULT_OUTPUT_PATH,
    cache_dir=DEFAULT_CACHE_DIR,
    tickers=None,
    now=None,
):
    print("=== DC 자비스 백테스팅 시작 (v3.0 공식 API/캐시 · W14-3 위험조정 모멘텀) ===")
    target_pairs = tickers if tickers is not None else load_target_tickers()
    ticker_codes = [t for t, _ in target_pairs]
    series_map = fetch_close_series_map(ticker_codes, cache_dir=cache_dir, now=now)

    results = {}
    valid_count = 0
    for ticker, name in target_pairs:
        res = evaluate_ticker_series(ticker, name, series_map.get(str(ticker).zfill(6)))
        if res is not None:
            results[ticker] = res
            if res["signals"] > 0:
                valid_count += 1

    if valid_count == 0:
        print("[경고] 유효한 백테스트 표본이 0건입니다. 기존 backtest_result.json을 보존합니다.")
        return None

    payload = {
        "updated_at": (now or datetime.now(KST)).isoformat(),
        "version": "3.0-official-api",
        "method": "W14-3 위험조정 모멘텀(6M-1M/변동성) + 60일 추세 (20거래일 선행 검증)",
        "data_source": krx_openapi.describe_active_etf_market_source(),
        "valid_ticker_count": valid_count,
        "results": results,
    }
    atomic_write_json(output_path, payload)
    print(f"[완료] {output_path} 저장 ({valid_count}개 유효 종목)")
    return payload


if __name__ == "__main__":
    run_backtest()
