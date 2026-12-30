"""DC 자비스 보유 ETF 판정 알림 (이모지 없는 쉬운 말투 + 동일 지수 중복 제외).

- data/holdings.json에서는 티커만 읽는다. 수량·평단·매수일·비중은 판정과 알림 선택에 쓰지 않는다.
- 판정은 data/investment_actions.json의 holding_action을 그대로 쓴다.
- 판단 기준일이 바뀐 거래일마다 보유 종목별 1건을 보낸다(보유 유지 포함). 같은 기준일이면 다시 보내지 않는다.
- 직전에 보낸 판정과 다르면 제목에 변경 표시와 본문에 이전->지금 판정을 함께 보여준다.
- 비중 축소 검토·매도 검토일 때만 갈아탈 후보 최대 3개(보유 종목 제외, 동일 기초지수 중복 제외)를 붙인다.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

HOLDINGS_PATH = "data/holdings.json"
ACTIONS_PATH = "data/investment_actions.json"
STATE_PATH = "data/holding_alert_state.json"
DASHBOARD_URL = "https://kkandelo-arch.github.io/jarvis/"
RULE = "판단 기준일마다 보유 종목별 1건, 같은 기준일 재발송 없음 (W12-a, 326차)"
REPLACE_RULE = "비중 축소·매도 검토 시 매수후보 중 상위 3개(보유·동일 기초지수 중복 제외)"

ACTION_TAG = {
    "매도 검토": "매도 검토",
    "비중 축소 검토": "비중 축소 검토",
    "보유 유지": "보유 유지",
    "비중 확대 검토": "비중 확대 검토",
    "데이터 부족": "확인 필요(자료 부족)",
}
REPLACE_ACTIONS = {"비중 축소 검토", "매도 검토"}
REPLACE_CANDIDATE_ACTIONS = {"매수 검토", "매수 검토(가격 주의)", "분할 매수 검토", "소액 분할 매수"}

_BRAND_RE = re.compile(
    r"^(?:KODEX|TIGER|KBSTAR|RISE|ACE|SOL|HANARO|KOSEF|KIWOOM|PLUS|ARIRANG|TIMEFOLIO|WOORI|WON|KINDEX|SMART|FOCUS|파워|마이다스|에셋플러스|히어로즈|하나|1Q|KoAct)\s+",
    re.IGNORECASE,
)
_PAREN_TAG_RE = re.compile(r"\((?:합성|H|UH|TR|PR|액티브|환헤지|환노출)\)", re.IGNORECASE)
_TR_PR_SUFFIX_RE = re.compile(r"(?<=[\s0-9])(?:TR|PR)(?=$|[\s(])", re.IGNORECASE)


def _safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(str(text).encode(enc, errors="replace").decode(enc, errors="replace"))


def _load(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def held_tickers(holdings):
    """보유 목록에서 티커만 추출한다. 수량·평단·매수일·비중은 읽지 않는다."""
    out, seen = [], set()
    for row in holdings or []:
        t = str((row or {}).get("ticker") or "").strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _exposure_key(item):
    """같은 기초지수 ETF 중복 추천을 막기 위한 정규화 키."""
    for field in ("underlying_index", "benchmark_name", "index_name"):
        val = str((item or {}).get(field) or "").strip()
        if val:
            return re.sub(r"\s+", "", val).lower()
    name = str((item or {}).get("name") or "").strip()
    if not name:
        return str((item or {}).get("ticker") or "")
    key = _BRAND_RE.sub("", name)
    key = _PAREN_TAG_RE.sub("", key)
    key = _TR_PR_SUFFIX_RE.sub("", key)
    key = re.sub(r"[\s\-_/]+", "", key).lower()
    return key or name.lower()


def replacement_candidates(actions, exclude_tickers, limit=3):
    """비중 축소·매도 검토 종목에 붙일 갈아탈 후보(보유·동일 기초지수 중복 제외)."""
    excluded = set(exclude_tickers or [])
    pool = [
        a for a in (actions or [])
        if str(a.get("ticker") or "") not in excluded
        and a.get("action") in REPLACE_CANDIDATE_ACTIONS
        and a.get("investable") is not False
        and _num(a.get("score")) is not None
    ]
    pool.sort(key=lambda a: (a.get("action") == "매수 검토", _num(a.get("score")) or -1.0, str(a.get("ticker") or "")), reverse=True)
    picked = []
    seen_exposure = set()
    for item in pool:
        ekey = _exposure_key(item)
        if ekey in seen_exposure:
            continue
        seen_exposure.add(ekey)
        picked.append(item)
        if len(picked) >= limit:
            break
    return picked


def _metric_part(label, value, unit, signed=True):
    n = _num(value)
    if n is None:
        return f"{label} 확인 불가"
    return f"{label} {n:+.1f}{unit}" if signed else f"{label} {n:.0f}{unit}"


def _item_judgment_date(item, doc=None):
    for v in (
        (item or {}).get("judgment_date"),
        (item or {}).get("judgment_target_date"),
        (((item or {}).get("judgment_evidence") or {}).get("market_data") or {}).get("target_date"),
        (doc or {}).get("judgment_target_date"),
    ):
        s = str(v or "").strip()
        if s:
            return s
    return ""


def _item_momentum_20d(item):
    comp = (item or {}).get("components") or {}
    ev_metrics = (((item or {}).get("judgment_evidence") or {}).get("metrics") or {})
    for v in (
        comp.get("momentum_20d_pct"),
        (item or {}).get("momentum_20d_pct"),
        (ev_metrics.get("momentum_20d") or {}).get("value"),
    ):
        n = _num(v)
        if n is not None:
            return n
    return None


def _item_fund_flow_eok(item):
    comp = (item or {}).get("components") or {}
    ev_metrics = (((item or {}).get("judgment_evidence") or {}).get("metrics") or {})
    for v in (
        comp.get("fund_flow_20d_eok"),
        comp.get("fund_flow_net_eok"),
        (item or {}).get("fund_flow_net_eok"),
        (ev_metrics.get("fund_flow_20d") or {}).get("value"),
    ):
        n = _num(v)
        if n is not None:
            return n
    return None


def format_alert(item, prev_action=None, candidates=None, doc=None):
    """이모지 없는 쉬운 말투의 보유 ETF 정기 판정 알림 제목·본문."""
    name = item.get("name") or item.get("ticker")
    action = item.get("holding_action") or "데이터 부족"
    tag = ACTION_TAG.get(action, action)
    changed = bool(prev_action and prev_action != action)
    if changed:
        title = f"[{tag}로 변경] 내 ETF | {name}"
    else:
        title = f"[{tag}] 내 ETF | {name}"

    mom_20d = _item_momentum_20d(item)
    flow_eok = _item_fund_flow_eok(item)
    jdate = _item_judgment_date(item, doc)

    missing = []
    if _num(item.get("score")) is None:
        missing.append("종합점수")
    if mom_20d is None:
        missing.append("최근 1개월 수익률")
    if flow_eok is None:
        missing.append("자금 흐름")

    lines = []
    if changed:
        lines.append(f"판정 변경: {prev_action} -> {action}")

    lines.append(
        " | ".join([
            _metric_part("종합", item.get("score"), "점", signed=False),
            _metric_part("최근 1개월", mom_20d, "%", signed=True),
            _metric_part("자금", flow_eok, "억", signed=True),
        ])
    )
    if missing:
        lines.append("빠진 자료: " + ", ".join(missing))

    reason = item.get("holding_reason") or item.get("reason") or "상세 내용은 대시보드에서 확인하세요."
    lines.append(f"이유: {reason}")

    if item.get("crisis_bypass_triggered"):
        lines.append("긴급 점검: 큰 폭 하락으로 자금 유입 여부와 무관하게 위험 신호가 켜졌습니다.")

    nav_notice = str(item.get("nav_price_notice") or "").strip()
    if "주의" in nav_notice or "차단" in nav_notice:
        lines.append("주의: 시장가가 실제가치(NAV)보다 비쌉니다. 추격 매수에 주의하세요.")

    if action in REPLACE_ACTIONS:
        if candidates:
            parts = []
            for i, c in enumerate(candidates, start=1):
                c_score = _num(c.get("score"))
                score_txt = "-" if c_score is None else f"{c_score:.0f}점"
                parts.append(f"{i}) {c.get('name')}({score_txt})")
            lines.append("갈아탈 후보: " + "  ".join(parts))
        else:
            lines.append("갈아탈 후보: 지금은 조건에 맞는 마땅한 ETF가 없습니다")

    lines.append(f"기준일 {jdate or '확인 불가'}")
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
        date = _item_judgment_date(item, doc)
        prev = sent.get(ticker) or {}
        if date and prev.get("judgment_date") == date:
            continue
        action = item.get("holding_action") or "데이터 부족"
        cands = replacement_candidates(actions, tickers) if action in REPLACE_ACTIONS else []
        title, body = format_alert(item, prev.get("holding_action"), cands, doc=doc)
        alerts.append({
            "ticker": ticker,
            "name": item.get("name"),
            "judgment_date": date,
            "holding_action": action,
            "title": title,
            "body": body,
        })
    return alerts, warnings


def run(doc, tickers, state, send, now=None):
    new_state = {"rule": RULE, "replace_rule": REPLACE_RULE, "by_ticker": dict((state or {}).get("by_ticker") or {})}
    alerts, warnings = build_alerts(doc, tickers, state)
    results = []
    for alert in alerts:
        ok = bool(send(title=alert["title"], body=alert["body"], url=DASHBOARD_URL))
        results.append((alert, ok))
        if ok:
            new_state["by_ticker"][alert["ticker"]] = {
                "judgment_date": alert["judgment_date"],
                "holding_action": alert["holding_action"],
                "sent_at": (now or datetime.now(timezone.utc)).isoformat(),
            }
    return new_state, results, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description="DC 자비스 보유 ETF 판정 알림")
    parser.add_argument("--dry-run", action="store_true", help="발송과 상태 저장 없이 보낼 내용만 출력")
    args = parser.parse_args(argv)
    try:
        tickers = held_tickers(_load(HOLDINGS_PATH, []))
        doc = _load(ACTIONS_PATH, {})
        state = _load(STATE_PATH, {})
        if args.dry_run:
            alerts, warnings = build_alerts(doc, tickers, state)
            for alert in alerts:
                _safe_print(f"=== {alert['title']} ===\n{alert['body']}\n")
            _safe_print(f"[보유알림 dry-run] 보유 {len(tickers)}건 | 발송예정 {len(alerts)}건 | 경고 {len(warnings)}건")
            return 0
        from send_push import send_notification
        new_state, results, warnings = run(doc, tickers, state, send_notification)
        sent_ok = sum(1 for _, ok in results if ok)
        if sent_ok or not os.path.exists(STATE_PATH):
            _save(STATE_PATH, new_state)
        for w in warnings:
            _safe_print(f"[보유알림 경고] {w}")
        _safe_print(f"[보유알림] 보유 {len(tickers)}건 | 대상 {len(results)}건 | 성공 {sent_ok}건 | 경고 {len(warnings)}건")
    except Exception as exc:
        _safe_print(f"[보유알림 오류] 알림 실패로 파이프라인을 중단하지 않음: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
