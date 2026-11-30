"""
DC 자비스 - 강화 모니터링 모듈 (v1.5 - 하락위험/상승모멘텀 분리 + 52주 데이터 검증 + 검증모드 푸시 차단)
holdings.json(보유종목, 최우선) + etf_top30.json(거래대금 상위) + custom_universe.json(임의추가)을
합쳐서 1일 가격하락 위험과 상승 모멘텀을 분리하고, 250거래일 이상 자료로 52주 가격 위치를 점검
보유종목은 변동폭과 무관하게 항상 기록하고, 그 외는 3% 이상 상승모멘텀 또는 하락위험을 기록
결과는 data/risk_alerts.json 에 저장됨
"""
import json
import os
from datetime import datetime, timedelta, timezone

from pykrx import stock

from send_push import send_notification

EXCLUDE_KEYWORDS = [
    "레버리지", "인버스", "곱버스",
    "국고채", "회사채", "단기채", "머니마켓", "금리",
    "(H)",
]

TODAY = datetime.now()
FROM_52W = (TODAY - timedelta(days=380)).strftime("%Y%m%d")
TO = TODAY.strftime("%Y%m%d")

PRICE_CHANGE_LEVELS = [
    (10, "긴급"),
    (7, "경고"),
    (5, "주의"),
    (3, "정보"),
]

NOTIFY_STATE_PATH = "data/notification_state.json"
DEDUP_WINDOW_HOURS = 4
PWA_URL = "https://kkandelo-arch.github.io/jarvis/"


def load_notify_state():
    try:
        with open(NOTIFY_STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_notify_state(state):
    with open(NOTIFY_STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def should_notify(state, key, level):
    """같은 종목+같은 유형의 알림이 등급 변화 없이 DEDUP_WINDOW_HOURS 이내 재발생하면 재발송 생략"""
    entry = state.get(key)
    now = datetime.now(timezone.utc)
    if not entry:
        return True
    if entry.get("last_level") != level:
        return True
    try:
        last_sent = datetime.fromisoformat(entry["last_sent"])
    except Exception:
        return True
    return (now - last_sent) > timedelta(hours=DEDUP_WINDOW_HOURS)


def mark_notified(state, key, level):
    state[key] = {"last_level": level, "last_sent": datetime.now(timezone.utc).isoformat()}


def load_universe():
    universe = []
    existing = set()

    # 보유종목은 최우선으로 감시 대상에 편입 (top30/custom 여부와 무관하게 항상 감시)
    try:
        with open("data/holdings.json", "r", encoding="utf-8") as f:
            holdings = json.load(f)
        for item in holdings:
            ticker = item.get("ticker")
            name = item.get("name", ticker)
            if ticker and ticker not in existing:
                universe.append((ticker, name, "보유종목"))
                existing.add(ticker)
        print(f"[디버그] 보유종목 {len(existing)}개 감시목록에 최우선 편입")
    except Exception as e:
        print(f"[경고] holdings.json 로드 실패(없어도 정상 동작): {e}")

    try:
        with open("data/etf_top30.json", "r", encoding="utf-8") as f:
            ranking = json.load(f)
        added = 0
        for item in ranking.get("top30", []):
            ticker = item["ticker"]
            if ticker not in existing:
                universe.append((ticker, item["name"], "기본(거래대금상위)"))
                existing.add(ticker)
                added += 1
        print(f"[디버그] 랭킹 기반 기본목록 {added}개 추가 (보유종목과 중복 제외)")
    except Exception as e:
        print(f"[경고] etf_top30.json 로드 실패: {e}")

    try:
        with open("data/custom_universe.json", "r", encoding="utf-8") as f:
            custom = json.load(f)
        for item in custom:
            ticker = item.get("ticker")
            name = item.get("name", ticker)
            if ticker and ticker not in existing:
                universe.append((ticker, name, "사용자추가"))
                existing.add(ticker)
    except Exception as e:
        print(f"[경고] custom_universe.json 로드 실패(없어도 정상 동작): {e}")

    print(f"[디버그] 최종 감시 대상 총 {len(universe)}개 (보유종목 포함)")
    return universe


def price_change_level(pct):
    # 상승폭은 위험등급이 아니다. 하락폭에 대해서만 위험등급을 부여한다.
    if pct >= 0:
        return None
    decline_pct = abs(pct)
    for threshold, label in PRICE_CHANGE_LEVELS:
        if decline_pct >= threshold:
            return label
    return None


def main():
    universe = load_universe()
    print(f"[디버그] 총 모니터링 대상 {len(universe)}개")
    alerts = []
    checked = 0

    for ticker, name, origin in universe:
        if any(kw in name for kw in EXCLUDE_KEYWORDS):
            continue

        try:
            ohlcv = stock.get_etf_ohlcv_by_date(FROM_52W, TO, ticker)
            closes = ohlcv["종가"].dropna()
            if len(closes) < 2:
                print(f"[경고] {name}({ticker}) 데이터 부족, 스킵")
                continue

            checked += 1
            last = closes.iloc[-1]
            prev = closes.iloc[-2]
            change_pct = round((last / prev - 1) * 100, 2)
            is_holding = origin == "보유종목"

            level = price_change_level(change_pct)
            if change_pct >= 3:
                # 상승 모멘텀은 별도 관찰 신호이며 위험경보나 매수추천으로 취급하지 않는다.
                alerts.append(
                    {
                        "ticker": ticker,
                        "name": name,
                        "origin": origin,
                        "type": "상승모멘텀",
                        "level": "정보",
                        "change_pct": change_pct,
                        "message": f"{name} 1일 상승 {change_pct}% · 상승 관찰 신호이며 매수기회 판정은 별도 확인",
                    }
                )
            elif change_pct < 0 and (level or is_holding):
                display_level = level or "정상"
                alerts.append(
                    {
                        "ticker": ticker,
                        "name": name,
                        "origin": origin,
                        "type": "가격하락위험",
                        "level": display_level,
                        "change_pct": change_pct,
                        "message": f"{name} 1일 하락 {abs(change_pct)}%",
                    }
                )
            elif is_holding:
                alerts.append(
                    {
                        "ticker": ticker,
                        "name": name,
                        "origin": origin,
                        "type": "보유가격현황",
                        "level": "정상",
                        "change_pct": change_pct,
                        "message": f"{name} 1일 변동 {change_pct:+.2f}%",
                    }
                )

            # 52주 밴드는 최소 250거래일 자료가 확보된 ETF에 대해서만 계산한다.
            window = closes.tail(250)
            high52, low52 = (window.max(), window.min()) if len(closes) >= 250 else (None, None)
            if high52 is not None and low52 is not None and high52 != low52:
                position = (last - low52) / (high52 - low52) * 100
                if position >= 95:
                    action = "보유비중·변동성 점검" if is_holding else "추격매수 유의"
                    alerts.append(
                        {
                            "ticker": ticker,
                            "name": name,
                            "origin": origin,
                            "type": "리밸런싱검토",
                            "level": "주의",
                            "band_position_pct": round(position, 1),
                            "message": f"{name} 52주 밴드 상단 근접({round(position,1)}%) - {action} (자동 매도·매수 신호 아님)",
                        }
                    )
                elif position <= 5:
                    alerts.append(
                        {
                            "ticker": ticker,
                            "name": name,
                            "origin": origin,
                            "type": "가격위치참고",
                            "level": "정보",
                            "band_position_pct": round(position, 1),
                            "message": f"{name} 52주 밴드 하단 근접({round(position,1)}%) · 가격위치 참고이며 저평가·매수 신호는 아님",
                        }
                    )

        except Exception as e:
            print(f"[경고] {name}({ticker}) 모니터링 중 오류, 스킵: {e}")
            continue

    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checked_count": checked,
        "alert_count": len(alerts),
        "alerts": alerts,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/risk_alerts.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(json.dumps(output, ensure_ascii=False, indent=2))

        # 데이터 검증용 push 실행에서는 실제 사용자 푸시를 발송하지 않는다.
    if os.environ.get("DISABLE_PUSH_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}:
        print("[알림 건너뜀] 검증 실행이므로 푸시 알림을 발송하지 않습니다.")
        return

    # ===== 알림 발송 (건별 개별 발송 + 중복 발송 방지) =====
    notify_state = load_notify_state()
    sent_count = 0

    # 1) 가격하락 위험만 푸시 발송. 상승 모멘텀은 위험경보로 발송하지 않는다.
    urgent_price = [
        a for a in alerts
        if a["type"] == "가격하락위험" and (
            (a["origin"] == "보유종목" and a["level"] in ("긴급", "경고", "주의"))
            or (a["origin"] != "보유종목" and a["level"] in ("긴급", "경고"))
        )
    ]
    for a in urgent_price:
        key = f"{a['ticker']}_가격변동"
        if not should_notify(notify_state, key, a["level"]):
            continue
        icon = "🚨" if a["level"] == "긴급" else "⚠️"
        ok = send_notification(
            title=f"{icon} DC 자비스 {a['level']} · {a['name']}",
            body=a["message"],
            url=PWA_URL,
        )
        if ok:
            mark_notified(notify_state, key, a["level"])
            sent_count += 1

    # 2) 리밸런싱검토: 보유종목만 발송 (미보유는 앱에서 확인, 알림 피로 방지)
    rebal_holding = [a for a in alerts if a["type"] == "리밸런싱검토" and a["origin"] == "보유종목"]
    for a in rebal_holding:
        key = f"{a['ticker']}_리밸런싱검토"
        if not should_notify(notify_state, key, a["level"]):
            continue
        ok = send_notification(
            title=f"📐 DC 자비스 리밸런싱 검토 · {a['name']}",
            body=a["message"].replace(f"{a['name']} ", ""),
            url=PWA_URL,
        )
        if ok:
            mark_notified(notify_state, key, a["level"])
            sent_count += 1

    save_notify_state(notify_state)
    print(f"[디버그] 알림 {sent_count}건 발송 (중복방지로 생략된 건 제외)")


if __name__ == "__main__":
    main()
