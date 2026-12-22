"""DC 자비스 보유 ETF 판정 알림 (W12-a, 326차 사용자 동의 3개).

- data/holdings.json에서는 티커만 읽는다. 수량·평단·매수일·비중은 판정과 알림 선택에 쓰지 않는다.
- 판정은 data/investment_actions.json의 holding_action(investment_decisions.classify_holding_action, 지금 규칙)을 그대로 쓴다.
- 판단 기준일이 바뀐 거래일마다 보유 종목별 1건을 보낸다(보유 유지 포함). 같은 기준일이면 다시 보내지 않는다.
- 직전에 보낸 판정과 다르면 제목에 '변경: 이전 → 지금'을 붙인다.
- 비중 축소 검토·매도 검토면 대체 후보 3개를 함께 보인다(W14 승인 전 현 규칙).
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

HOLDINGS_PATH = "data/holdings.json"
ACTIONS_PATH = "data/investment_actions.json"
STATE_PATH = "data/holding_alert_state.json"
DASHBOARD_URL = "https://kkandelo-arch.github.io/jarvis/"
BUY_ACTIONS = ("매수 검토", "분할 매수 검토")
TRIM_SELL_ACTIONS = ("비중 축소 검토", "매도 검토")
CANDIDATE_COUNT = 3
STATE_RULE = "판단 기준일마다 보유 종목별 1건, 같은 기준일 재발송 없음 (W12-a, 326차)"
ICONS = {"매도 검토": "🔴", "비중 축소 검토": "🟠", "보유 유지": "⚪", "비중 확대 검토": "🔵", "판단보류": "⚫"}
# investment_decisions.classify_holding_action(358~389줄) 조건을 알림 문구로 옮긴 것. 여기서 판정하지 않는다.
CRITERIA = {
    "매도 검토": "기회점수 35 미만 · 20일 수익률 -10% 이하 · ETF 자금 유출 (셋 다)",
    "비중 축소 검토": "기회점수 45 미만 · 20일 수익률 -5% 미만 · ETF 자금 유출 (셋 다)",
    "비중 확대 검토": "기회점수 75 이상 · 20일 수익률 0 이상 · ETF 자금 유입",
    "보유 유지": "축소·매도 조건이 함께 충족되지 않음, 또는 NAV 프리미엄 3% 이상",
    "판단보류": "ETF 자체 자료 부족",
}
MISSING_LABELS = {"band_252d_position": "52주 위치", "momentum_60d_alternative": "60일 추세", "trend_score_input": "추세 점수"}
CIRCLED = "①②③④⑤"


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _metric(item, key):
    found = ((item.get("judgment_evidence") or {}).get("metrics") or {}).get(key)
    return found if isinstance(found, dict) else {}


def _momentum(item):
    return _num(_metric(item, "momentum_20d").get("value"))


def _coverage(item):
    value = _num(_metric(item, "opportunity_score").get("coverage_pct"))
    return value if value is not None else _num(item.get("coverage_pct"))


def _judgment_date(item):
    return str(item.get("judgment_target_date") or item.get("close_as_of") or "")


def _fmt(value, unit):
    return "자료 없음" if value is None else f"{value:+.2f}{unit}"


def _load(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save_state(path, state):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(temp, path)


def held_tickers(holdings):
    """보유 목록에서 티커만 꺼낸다. 수량·평단·매수일·비중은 읽지 않는다."""
    rows = holdings if isinstance(holdings, list) else (holdings or {}).get("holdings") or []
    tickers = []
    for row in rows:
        ticker = str(row.get("ticker") or "").strip() if isinstance(row, dict) else ""
        if ticker and ticker not in tickers:
            tickers.append(ticker)
    return tickers


def replacement_candidates(actions, held, count=CANDIDATE_COUNT):
    """매수 검토·분할 매수 검토 중 충족률 100, 보유 제외. 기회점수 → 20일 수익률 → 티커 순."""
    held = set(held)
    pool = [a for a in actions
            if str(a.get("ticker")) not in held and a.get("action") in BUY_ACTIONS and _coverage(a) == 100]

    def key(a):
        score = _num(a.get("score"))
        mom = _momentum(a)
        return (-(score if score is not None else float("-inf")),
                -(mom if mom is not None else float("-inf")),
                str(a.get("ticker")))

    return sorted(pool, key=key)[:count]


def build_message(item, previous_action, candidates):
    action = item.get("holding_action") or "판단보류"
    name = item.get("name") or item.get("ticker")
    title = f"{ICONS.get(action, '⚫')} DC 자비스 보유 · {action} · {name}"
    if previous_action and previous_action != action:
        title += f" (변경: {previous_action} → {action})"
    score = _num(item.get("score"))
    score_text = "자료 없음" if score is None else f"{score:.0f}"
    lines = [
        f"근거: 기회점수 {score_text} · 20일 수익률 {_fmt(_momentum(item), '%')} · "
        f"20일 ETF 자금 {_fmt(_num(item.get('fund_flow_net_eok')), '억')}(설정·환매 추정)",
        f"판정 기준: {CRITERIA.get(action, '-')}",
    ]
    if item.get("holding_reason"):
        lines.append(f"사유: {item.get('holding_reason')}")
    lines.append(f"판단 기준일 {_judgment_date(item) or '확인 안 됨'}")
    missing = [label for key, label in MISSING_LABELS.items() if _num(_metric(item, key).get("value")) is None]
    if missing:
        lines.append("⚠️ 자료 없음: " + "·".join(missing) + " → 대시보드에서 확인")
    if action in TRIM_SELL_ACTIONS:
        if candidates:
            parts = []
            for i, c in enumerate(candidates):
                c_score = _num(c.get("score"))
                parts.append(f"{CIRCLED[i]} {c.get('name')} {c.get('action')} {'-' if c_score is None else f'{c_score:.0f}'}")
            lines.append("대체 후보(W14 승인 전 현 규칙): " + " ".join(parts))
        else:
            lines.append("대체 후보(W14 승인 전 현 규칙): 조건에 맞는 ETF 없음")
    return title, "\n".join(lines)


def build_alerts(doc, tickers, state):
    actions = (doc or {}).get("actions") or []
    by_ticker = {str(a.get("ticker")): a for a in actions}
    sent = (state or {}).get("by_ticker") or {}
    alerts, warnings = [], []
    for ticker in tickers:
        item = by_ticker.get(ticker)
        if item is None:
            warnings.append(f"{ticker}: 판단 자료에 없음")
            continue
        date = _judgment_date(item)
        if not date:
            warnings.append(f"{ticker}: 판단 기준일 없음")
            continue
        previous = sent.get(ticker) or {}
        if previous.get("judgment_date") == date:
            continue
        action = item.get("holding_action") or "판단보류"
        candidates = replacement_candidates(actions, tickers) if action in TRIM_SELL_ACTIONS else []
        title, body = build_message(item, previous.get("holding_action"), candidates)
        alerts.append({"ticker": ticker, "judgment_date": date, "holding_action": action, "title": title, "body": body})
    return alerts, warnings


def run(doc, tickers, state, send, now=None):
    new_state = {"rule": STATE_RULE, "by_ticker": dict((state or {}).get("by_ticker") or {})}
    alerts, warnings = build_alerts(doc, tickers, state)
    results = []
    for alert in alerts:
        ok = bool(send(title=alert["title"], body=alert["body"], url=DASHBOARD_URL))
        results.append((alert, ok))
        if ok:  # 실패하면 상태를 바꾸지 않아 다음 실행에서 다시 시도한다.
            new_state["by_ticker"][alert["ticker"]] = {
                "judgment_date": alert["judgment_date"],
                "holding_action": alert["holding_action"],
                "sent_at": (now or datetime.now(timezone.utc)).isoformat(),
            }
    return new_state, results, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description="DC 자비스 보유 ETF 판정 알림 (W12-a)")
    parser.add_argument("--dry-run", action="store_true", help="발송과 상태 저장 없이 보낼 내용만 출력")
    args = parser.parse_args(argv)
    try:
        tickers = held_tickers(_load(HOLDINGS_PATH, []))
        doc = _load(ACTIONS_PATH, {})
        state = _load(STATE_PATH, {})
        if args.dry_run:
            alerts, warnings = build_alerts(doc, tickers, state)
            for alert in alerts:
                print(alert["title"])
                print(alert["body"])
            for warning in warnings:
                print(f"[보유 알림 경고] {warning}")
            return 0
        from send_push import send_notification
        new_state, results, warnings = run(doc, tickers, state, send_notification)
        sent = sum(1 for _, ok in results if ok)
        print(f"[보유 알림] 보유 {len(tickers)}개 | 발송 대상 {len(results)}개 | 성공 {sent}개 | 실패 {len(results) - sent}개")
        for warning in warnings:
            print(f"[보유 알림 경고] {warning}")
        if new_state != state or not os.path.exists(STATE_PATH):
            save_state(STATE_PATH, new_state)
    except Exception as error:  # 알림 문제가 Daily 판단·자가검증을 막지 않게 한다.
        print(f"[보유 알림 건너뜀] {type(error).__name__}: {str(error)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())