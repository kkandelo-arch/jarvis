"""
DC 자비스 - 장중 급변동 / 1년 가격대 리밸런싱 모니터링 (공식 API + 변동성 정규화 + 쉬운 알림)
- 비공식 pykrx 제거: 공식 krx_openapi.fetch_etf_daily_trade + .cache/etf_market_history 재사용
- 60거래일 변동성 정규화 급변동 포착 + 3개월 고점 대비 낙폭 + 52주(252거래일) 가격대 판정
- 이모지 없이 직관적인 한글 대괄호 태그와 쉬운 설명으로 푸시 알림 발송
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

import krx_openapi
from send_push import send_notification

PWA_URL = "https://kkandelo-arch.github.io/jarvis/"
BAND_DAYS = 252
VOL_WINDOW = 60
DRAWDOWN_WINDOW = 60
MARKET_HISTORY_CACHE_DIR = Path(".cache/etf_market_history")
NOTIFY_STATE_PATH = Path("data/notification_state.json")
RISK_ALERTS_PATH = Path("data/risk_alerts.json")
PORTFOLIO_PATH = Path("data/my_portfolio.json")
DISCOVERY_PATH = Path("data/etf_discovery.json")

EXCLUDED_KEYWORDS = ("레버리지", "인버스", "선물", "2X", "곱버스", "리츠", "REIT", "ETN")
LEVEL_RANK = {"주의": 1, "경고": 2, "긴급": 3}


def safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        enc = sys.stdout.encoding or "utf-8"
        print(str(text).encode(enc, errors="replace").decode(enc, errors="replace"))


def band_position(closes):
    """52주(252거래일) 종가 밴드 내 현재 위치(%)를 계산한다."""
    valid = closes.dropna()
    days = len(valid)
    if days < BAND_DAYS:
        return None, days
    window = valid.tail(BAND_DAYS)
    low = float(window.min())
    high = float(window.max())
    if high <= low:
        return None, BAND_DAYS
    current = float(window.iloc[-1])
    return round((current - low) / (high - low) * 100, 1), BAND_DAYS


def band_zone_label(position):
    if position is None:
        return None
    if position <= 10.0:
        return "바닥 근처"
    if position <= 30.0:
        return "낮은 편"
    if position < 70.0:
        return "중간대"
    if position < 90.0:
        return "높은 편"
    return "최고가 근처"


def is_excluded_etf(name):
    upper = str(name or "").upper()
    return any(kw.upper() in upper for kw in EXCLUDED_KEYWORDS)


def _market_session(now_utc=None):
    now_utc = now_utc or datetime.now(timezone.utc)
    kst = now_utc + timedelta(hours=9)
    if kst.weekday() < 5:
        hhmm = kst.hour * 100 + kst.minute
        if 900 <= hhmm <= 1540:
            return "intraday_provisional"
    return "regular_close"


def _recent_weekdays(end_date, lookback_days):
    days = []
    cur = end_date
    start = end_date - timedelta(days=lookback_days)
    while cur >= start:
        if cur.weekday() < 5:
            days.append(cur.strftime("%Y%m%d"))
        cur -= timedelta(days=1)
    days.reverse()
    return days


def _extract_ticker_close(row):
    if not isinstance(row, dict):
        return None, None
    ticker = (
        row.get("ISU_SRT_CD")
        or row.get("srtnCd")
        or row.get("ticker")
        or row.get("isu_srt_cd")
    )
    if ticker is None:
        return None, None
    ticker = str(ticker).strip()
    if ticker.startswith("A") and len(ticker) == 7:
        ticker = ticker[1:]
    raw_close = (
        row.get("TDD_CLSPRC")
        or row.get("clpr")
        or row.get("close")
        or row.get("종가")
    )
    if raw_close in (None, "", "-"):
        return ticker, None
    try:
        val = float(str(raw_close).replace(",", "").strip())
        if val <= 0:
            return ticker, None
        return ticker, val
    except (ValueError, TypeError):
        return ticker, None


def _normalize_cached_rows(raw_rows):
    if isinstance(raw_rows, list):
        return raw_rows
    if isinstance(raw_rows, dict):
        normalized = []
        for code, val in raw_rows.items():
            ticker = str(code).strip().zfill(6)
            if isinstance(val, dict):
                row = dict(val)
                row.setdefault("ISU_SRT_CD", ticker)
                normalized.append(row)
            else:
                normalized.append({"ISU_SRT_CD": ticker, "close": val})
        return normalized
    return None


def _load_cached_rows(date_str, cache_dir):
    path = Path(cache_dir) / f"{date_str}.json"
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            if payload.get("success") is False:
                return None
            for key in ("rows", "data"):
                normalized = _normalize_cached_rows(payload.get(key))
                if normalized is not None:
                    return normalized
        elif isinstance(payload, list):
            return payload
    except Exception:
        return None
    return None


def _save_cached_rows(date_str, rows, cache_dir):
    try:
        cdir = Path(cache_dir)
        cdir.mkdir(parents=True, exist_ok=True)
        path = cdir / f"{date_str}.json"
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
                # etf_discovery의 rich 메타 캐시(success/fetched_at)는 축약 포맷으로 덮어쓰지 않는다.
                if isinstance(existing, dict) and ("success" in existing or "fetched_at" in existing):
                    return
            except Exception:
                pass
        tmp_path = cdir / f"{date_str}.json.tmp.{os.getpid()}"
        tmp_path.write_text(
            json.dumps({"date": date_str, "rows": rows}, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(tmp_path, path)
    except Exception:
        pass


def load_etf_close_series(
    tickers,
    end_date=None,
    lookback_days=400,
    cache_dir=MARKET_HISTORY_CACHE_DIR,
    fetcher=None,
    max_api_fetches=15,
):
    """공식 KRX Open API/공공데이터포털 일별 시세와 로컬 캐시로 ETF 종가 시리즈를 일괄 로드한다."""
    wanted = {str(t).strip() for t in tickers if str(t).strip()}
    if not wanted:
        return {}

    end_dt = end_date or (datetime.now(timezone.utc) + timedelta(hours=9)).date()
    fetch_fn = fetcher or krx_openapi.fetch_etf_daily_trade
    dates = _recent_weekdays(end_dt, lookback_days)

    per_ticker = {t: [] for t in wanted}
    api_calls = 0

    for idx, date_str in enumerate(dates):
        rows = _load_cached_rows(date_str, cache_dir)
        cache_path = Path(cache_dir) / f"{date_str}.json"
        has_rich_cache = False
        if rows is None and cache_path.exists():
            try:
                payload = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    if "fetched_at" in payload or "success" in payload:
                        has_rich_cache = True
                    cached_rows = payload.get("rows")
                    if payload.get("success") is False:
                        rows = []
                    elif isinstance(cached_rows, dict):
                        rows = [
                            {"ticker": str(k), **v}
                            for k, v in cached_rows.items()
                            if isinstance(v, dict)
                        ]
            except Exception:
                rows = None
        if rows is None:
            is_recent_tail = idx >= max(0, len(dates) - max_api_fetches)
            if not is_recent_tail or api_calls >= max_api_fetches:
                continue
            api_calls += 1
            try:
                fetched = fetch_fn(date_str)
            except Exception as err:
                safe_print(f"[경고] {date_str} 공식 ETF 시세 조회 실패: {err}")
                continue
            if isinstance(fetched, pd.DataFrame):
                if krx_openapi.etf_daily_frame_problem(fetched, requested_date=date_str):
                    continue
                rows = [
                    {"ticker": str(ticker), **row_dict}
                    for ticker, row_dict in fetched.to_dict(orient="index").items()
                ]
            else:
                rows = fetched
            if isinstance(rows, list) and rows and not has_rich_cache and not cache_path.exists():
                _save_cached_rows(date_str, rows, cache_dir)
        if not isinstance(rows, list):
            continue
        for row in rows:
            t, close_val = _extract_ticker_close(row)
            if t in wanted and close_val is not None:
                per_ticker[t].append((date_str, close_val))

    result = {}
    for t, pairs in per_ticker.items():
        if not pairs:
            continue
        pairs.sort(key=lambda item: item[0])
        df = pd.DataFrame(
            {"종가": [p[1] for p in pairs]},
            index=[p[0] for p in pairs],
        )
        result[t] = df
    return result


def fetch_realtime_price(ticker):
    """장중 현재가(네이버 금융 모바일 API)를 조회한다. 실패 시 None을 반환한다."""
    url = f"https://m.stock.naver.com/api/stock/{ticker}/basic"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        raw = data.get("closePrice") or data.get("currentPrice")
        if raw in (None, ""):
            return None
        val = float(str(raw).replace(",", "").strip())
        return val if val > 0 else None
    except Exception:
        return None


def classify_daily_move(change_pct, closes):
    """60거래일 변동성 정규화(2.5/3.5/4.5배)와 고정 기준(3/5/7%)을 함께 적용한다."""
    abs_chg = abs(float(change_pct))
    daily_vol = None
    sigma = None

    if closes is not None:
        valid = closes.dropna()
        returns = valid.pct_change().dropna().tail(VOL_WINDOW) * 100.0
        if len(returns) >= 20:
            std = float(returns.std())
            if std >= 0.25:
                daily_vol = round(std, 2)
                sigma = round(abs_chg / std, 1)

    if abs_chg >= 7.0 or (sigma is not None and sigma >= 4.5 and abs_chg >= 2.5):
        return "긴급", sigma, daily_vol
    if abs_chg >= 5.0 or (sigma is not None and sigma >= 3.5 and abs_chg >= 1.8):
        return "경고", sigma, daily_vol
    if abs_chg >= 3.0 or (sigma is not None and sigma >= 2.5 and abs_chg >= 1.2):
        return "주의", sigma, daily_vol
    return None, sigma, daily_vol


def drawdown_60d(closes, current_price):
    valid = closes.dropna().tail(DRAWDOWN_WINDOW)
    if len(valid) < 5:
        return None
    peak = max(float(valid.max()), float(current_price))
    if peak <= 0:
        return None
    return round((float(current_price) - peak) / peak * 100.0, 1)


def format_price_alert_push(alert, market_session):
    is_holding = alert.get("origin") == "보유종목"
    owner = "내 ETF" if is_holding else "관심 ETF"
    name = alert["name"]
    chg = float(alert["change_pct"])
    level = alert["level"]
    is_drop = chg < 0

    if is_drop:
        tag = {"긴급": "긴급 급락", "경고": "급락 경고", "주의": "하락 주의"}.get(level, "하락 주의")
        dir_word = "하락"
    else:
        tag = {"긴급": "긴급 급등", "경고": "급등 경고", "주의": "상승 주의"}.get(level, "상승 주의")
        dir_word = "상승"

    title = f"[{tag}] {owner} | {name} ({chg:+.1f}%)"

    session_label = "장중" if market_session == "intraday_provisional" else "장마감"
    sigma = alert.get("vol_sigma")
    if sigma is not None:
        line1 = f"오늘 {chg:+.1f}% {dir_word} (평소 움직임의 {sigma:.1f}배 | {session_label})"
    else:
        line1 = f"오늘 {chg:+.1f}% {dir_word} ({session_label})"

    meta_parts = []
    dd = alert.get("drawdown_60d_pct")
    if dd is not None:
        meta_parts.append(f"최근 3개월 고점보다 {dd:+.1f}%")
    zone = alert.get("band_zone")
    if zone:
        meta_parts.append(f"1년 가격대 {zone}")

    if is_holding and is_drop:
        if level in ("긴급", "경고"):
            guide = "확인: 악재가 있는지 확인하고, 일부 줄이거나 팔지 고민해 보세요"
        else:
            guide = "확인: 잠깐 흔들리는 건지, 하락 시작인지 대시보드에서 확인해 보세요"
    elif is_holding and not is_drop:
        guide = "확인: 단기 과열인지 보고, 수익이 충분하면 일부 챙길지 고민해 보세요"
    elif not is_holding and is_drop:
        guide = "확인: 갑자기 빠진 이유부터 확인하세요 (섣부른 저가매수 주의)"
    else:
        guide = "확인: 거래가 몰리며 급등 중입니다 (추격 매수 주의)"

    lines = [line1]
    if meta_parts:
        lines.append(" | ".join(meta_parts))
    lines.append(guide)
    return title, "\n".join(lines)


def format_rebal_alert_push(alert):
    is_holding = alert.get("origin") == "보유종목"
    owner = "내 ETF" if is_holding else "관심 ETF"
    name = alert["name"]
    pos = float(alert["band_position_pct"])

    if pos <= 5.0:
        pct_int = max(1, int(round(pos)))
        title = f"[1년 바닥 부근] {owner} | {name}"
        body = (
            f"현재 가격이 지난 1년 중 가장 낮은 구간(하위 {pct_int}%)까지 내려왔습니다\n"
            "확인: 싸 보인다고 바로 사지 말고, 더 떨어질 위험이 없는지 먼저 확인하세요"
        )
        return title, body

    top_pct = max(1, int(round(100.0 - pos)))
    title = f"[1년 최고가 부근] {owner} | {name}"
    if is_holding:
        guide = "확인: 수익이 많이 쌓였다면 일부 수익 챙기기(리밸런싱)를 고민해 볼 때입니다"
    else:
        guide = "확인: 1년 최고가 부근이라 지금 새로 들어가기엔 부담이 큽니다"
    body = (
        f"현재 가격이 지난 1년 중 가장 높은 구간(상위 {top_pct}%)에 있습니다\n"
        f"{guide}"
    )
    return title, body


def load_notify_state():
    if not NOTIFY_STATE_PATH.exists():
        return {}
    try:
        return json.loads(NOTIFY_STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_notify_state(state):
    NOTIFY_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    NOTIFY_STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def should_notify(state, key, level):
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).strftime("%Y-%m-%d")
    prev = state.get(key)
    if not isinstance(prev, dict):
        return True
    if prev.get("date") != today:
        return True
    prev_rank = LEVEL_RANK.get(prev.get("level"), 0)
    curr_rank = LEVEL_RANK.get(level, 0)
    return curr_rank > prev_rank


def mark_notified(state, key, level):
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).strftime("%Y-%m-%d")
    state[key] = {"date": today, "level": level}


def build_monitor_universe():
    universe = []
    seen = set()

    if PORTFOLIO_PATH.exists():
        try:
            pf = json.loads(PORTFOLIO_PATH.read_text(encoding="utf-8"))
            items = pf.get("holdings", []) if isinstance(pf, dict) else (pf if isinstance(pf, list) else [])
            for item in items:
                ticker = str(item.get("ticker", "")).strip()
                name = str(item.get("name", ticker)).strip()
                if ticker and ticker not in seen:
                    seen.add(ticker)
                    universe.append((ticker, name, "보유종목"))
        except Exception as err:
            safe_print(f"[경고] 보유종목 로드 실패: {err}")

    if DISCOVERY_PATH.exists():
        try:
            disc = json.loads(DISCOVERY_PATH.read_text(encoding="utf-8"))
            for item in (disc.get("candidates") or [])[:20]:
                ticker = str(item.get("ticker", "")).strip()
                name = str(item.get("name", ticker)).strip()
                if ticker and ticker not in seen:
                    seen.add(ticker)
                    universe.append((ticker, name, "발굴상위"))
        except Exception as err:
            safe_print(f"[경고] 발굴종목 로드 실패: {err}")

    return universe


def main():
    raw_universe = build_monitor_universe()
    targets = [(t, n, o) for (t, n, o) in raw_universe if not is_excluded_etf(n)]
    target_count = len(targets)
    safe_print(f"[디버그] 총 모니터링 대상 {target_count}개")

    market_session = _market_session()
    series_map = {}
    bulk_error = None
    if target_count > 0:
        try:
            series_map = load_etf_close_series([t for t, _, _ in targets]) or {}
        except Exception as err:
            bulk_error = err
            safe_print(f"[경고] 공식 ETF 시세 일괄 조회 실패: {err}")

    alerts = []
    skipped = []
    short_band = []
    checked = 0

    for ticker, name, origin in targets:
        try:
            df = series_map.get(ticker)
            if df is None or "종가" not in df.columns or len(df["종가"].dropna()) < 2:
                reason = f"{type(bulk_error).__name__}: {str(bulk_error)[:120]}" if bulk_error else "공식 시세 데이터 부족"
                safe_print(f"[경고] {name}({ticker}) 공식 시세 없음, 스킵")
                skipped.append({"ticker": ticker, "name": name, "origin": origin, "reason": reason})
                continue

            closes = df["종가"].dropna().astype(float)
            prev_close = float(closes.iloc[-2])
            last_close = float(closes.iloc[-1])

            realtime = fetch_realtime_price(ticker) if market_session == "intraday_provisional" else None
            if realtime is not None:
                base_price = last_close
                current_price = float(realtime)
            else:
                base_price = prev_close
                current_price = last_close

            if base_price <= 0:
                skipped.append({"ticker": ticker, "name": name, "origin": origin, "reason": "기준가 0 이하"})
                continue

            checked += 1
            change_pct = round((current_price - base_price) / base_price * 100.0, 2)
            pos, band_days = band_position(closes)
            if pos is None:
                short_band.append({"ticker": ticker, "name": name, "days": band_days})
            zone = band_zone_label(pos)
            dd60 = drawdown_60d(closes, current_price)

            level, sigma, daily_vol = classify_daily_move(change_pct, closes)
            if level is not None and (origin == "보유종목" or level in ("긴급", "경고")):
                alert = {
                    "ticker": ticker,
                    "name": name,
                    "origin": origin,
                    "type": "가격변동",
                    "level": level,
                    "change_pct": change_pct,
                    "current_price": round(current_price, 2),
                    "vol_sigma": sigma,
                    "daily_vol_pct": daily_vol,
                    "drawdown_60d_pct": dd60,
                    "band_position_pct": pos,
                    "band_zone": zone,
                }
                push_title, push_body = format_price_alert_push(alert, market_session)
                alert["push_title"] = push_title
                alert["message"] = push_body
                alerts.append(alert)

            if origin == "보유종목" and (pos is not None and (pos <= 5.0 or pos >= 95.0)):
                rebal = {
                    "ticker": ticker,
                    "name": name,
                    "origin": origin,
                    "type": "리밸런싱검토",
                    "level": "주의",
                    "band_position_pct": round(pos, 1),
                    "band_days": band_days,
                    "band_zone": zone,
                }
                push_title, push_body = format_rebal_alert_push(rebal)
                rebal["push_title"] = push_title
                rebal["message"] = push_body
                alerts.append(rebal)
        except Exception as err:
            safe_print(f"[경고] {name}({ticker}) 모니터링 중 오류, 스킵: {err}")
            skipped.append({"ticker": ticker, "name": name, "origin": origin, "reason": f"{type(err).__name__}: {str(err)[:120]}"})

    if target_count and checked == 0:
        reason = f"모니터링 대상 {target_count}개 모두 시세 조회 실패"
        try:
            state = load_notify_state()
            if should_notify(state, "system_risk_monitor_failure", "경고"):
                if send_notification(
                    title="[시스템 오류] DC 자비스 시세 조회 실패",
                    body=f"{reason} - 이전 점검 결과를 유지했습니다.",
                    url=PWA_URL,
                ):
                    mark_notified(state, "system_risk_monitor_failure", "경고")
                    save_notify_state(state)
        except Exception as notify_err:
            safe_print(f"[경고] 실패 알림 발송 중 오류: {notify_err}")
        raise SystemExit(f"[오류] {reason} - data/risk_alerts.json은 덮어쓰지 않습니다")

    holding_skipped = [s["name"] for s in skipped if s["origin"] == "보유종목"]
    if holding_skipped:
        safe_print(f"[경고] 보유종목 시세 조회 실패: {', '.join(holding_skipped)}")

    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "market_session": market_session,
        "target_count": target_count,
        "checked_count": checked,
        "skipped_count": len(skipped),
        "band_short_history": short_band,
        "skipped": skipped,
        "alert_count": len(alerts),
        "alerts": alerts,
    }

    RISK_ALERTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RISK_ALERTS_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    safe_print(json.dumps(output, ensure_ascii=False, indent=2))

    notify_state = load_notify_state()
    sent_count = 0

    urgent_price = [
        a for a in alerts
        if a["type"] == "가격변동" and (
            (a["origin"] == "보유종목" and a["level"] in ("긴급", "경고", "주의"))
            or (a["origin"] != "보유종목" and a["level"] in ("긴급", "경고"))
        )
    ]
    for a in urgent_price:
        key = f"{a['ticker']}_가격변동"
        if not should_notify(notify_state, key, a["level"]):
            continue
        ok = send_notification(
            title=a["push_title"],
            body=a["message"],
            url=PWA_URL,
        )
        if ok:
            mark_notified(notify_state, key, a["level"])
            sent_count += 1

    rebal_holding = [a for a in alerts if a["type"] == "리밸런싱검토" and a["origin"] == "보유종목"]
    for a in rebal_holding:
        key = f"{a['ticker']}_리밸런싱검토"
        if not should_notify(notify_state, key, a["level"]):
            continue
        ok = send_notification(
            title=a["push_title"],
            body=a["message"],
            url=PWA_URL,
        )
        if ok:
            mark_notified(notify_state, key, a["level"])
            sent_count += 1

    save_notify_state(notify_state)
    safe_print(f"[디버그] 알림 {sent_count}건 발송 (중복방지로 생략된 건 제외)")


if __name__ == "__main__":
    main()
