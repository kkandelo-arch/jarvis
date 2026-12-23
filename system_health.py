"""
DC 자비스 - 시스템 자가검증 (v2.3 - 거래일 판정을 30일 범위 조회로 교체, 연휴 길이 무관하게 안전)
"""
import json
import os
import time
from datetime import datetime, timezone, timedelta

import requests
from pykrx import stock

from data_freshness import build_freshness_metadata
from market_schedule import (
    CLOSE_DONE_HM_KST,
    KRX_HOLIDAYS,
    KRX_OPEN_API_LAST_DAY,
    KST,
    active_default_source,
    publish_hour_kst,
)

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
REPO = os.environ.get("GITHUB_REPOSITORY")
FORCE_ALL = os.environ.get("FORCE_ALL", "false").lower() == "true"
CHECK_ONLY = os.environ.get("CHECK_ONLY", "false").lower() == "true"

CHECKS = [
    {"file": "data/etf_master_list.json", "date_field": "date_used"},
    {"file": "data/etf_discovery.json", "date_field": "market_data_as_of"},
    {"file": "data/risk_score.json", "date_field": "market_data_as_of"},
    {"file": "data/dart_smart_scores.json", "max_age_hours": 36},
]
RECOVERY_WORKFLOW = "daily_data_pipeline.yml"
# Daily가 갱신하지 않는 파일은 오래돼도 Daily 재실행을 걸지 않아요
RECOVERY_EXEMPT_FILES = frozenset()  # W9(D2=C1): portfolio_snapshot 점검을 뺐다
KRX_REFRESH_STEP = "KRX ETF 일별매매자료 기준일 갱신"

MARKET_CLOSE_HOUR_KST = 16

# 거래일 조회 시 과거로 몇 일까지 넉넉하게 검색할지 (한국 최장 연휴도 10일을 넘긴 적 없음, 3배 여유)
CALENDAR_LOOKBACK_DAYS = 30

# KRX_HOLIDAYS는 market_schedule.py에서 단일 관리한다 (S3-2 / W5·W6).
CALENDAR_FALLBACK = False
CALENDAR_SESSIONS = []  # get_latest_trading_day가 쓴 거래일 목록 (risk_score 마감 기준 판정에 다시 쓴다)
HOLIDAY_LIST_MARGIN_DAYS = 30


def holiday_list_warning(today):
    """KRX_HOLIDAYS 마지막 날짜 30일 전부터 목록 갱신 경고 (W9, B22)."""
    return today >= max(KRX_HOLIDAYS) - timedelta(days=HOLIDAY_LIST_MARGIN_DAYS)


def _to_date(x):
    """pandas Timestamp든 datetime.date든 date로 통일"""
    return x.date() if hasattr(x, "date") else x


def _is_weekday_session(d):
    """평일이면서 KRX_HOLIDAYS에 없는 날"""
    return d.weekday() < 5 and d not in KRX_HOLIDAYS


def _previous_weekday_session(from_date):
    """from_date 이전의 평일 거래일 (주말·KRX_HOLIDAYS 제외)"""
    d = from_date - timedelta(days=1)
    while not _is_weekday_session(d):
        d -= timedelta(days=1)
    return d


# KRX Open API publishes session D on the next KST morning
# (observed: not yet at 06:49, available by 10:18). Keep a margin and align with the 11:00 health check.
# Raise to 14 if the source moves to data.go.kr (updated after 13:00 on the next business day).
PUBLISH_HOUR_KST = publish_hour_kst()


def _sessions_with_today(sessions, today):
    """Known sessions up to today. Today is treated as a session on weekdays (KRX_HOLIDAYS excluded)."""
    known = {_to_date(d) for d in sessions if _to_date(d) <= today and _to_date(d) not in KRX_HOLIDAYS}
    if _is_weekday_session(today):
        known.add(today)
    return sorted(known)


def expected_trading_day_for(now_kst, sessions, publish_hour=None):
    """Latest session whose data should already be published at now_kst.

    Session D counts as published from publish_hour KST on the next session after D.
    """
    now_kst = now_kst.astimezone(KST)
    if publish_hour is None:
        publish_hour = publish_hour_kst(now_kst)
    today = now_kst.date()
    days = _sessions_with_today(sessions, today)
    expected = None
    for session, next_session in zip(days, days[1:]):
        if next_session < today or (next_session == today and now_kst.hour >= publish_hour):
            expected = session
    return expected


# CLOSE_DONE_HM_KST는 market_schedule.py에서 단일 관리한다.


def last_closed_trading_day_for(now_kst, sessions, close_done=CLOSE_DONE_HM_KST):
    """now_kst 시점에 장이 끝난 가장 최근 거래일 (ci/run_guard.py last_closed와 같은 기준, E32)."""
    now_kst = now_kst.astimezone(KST)
    today = now_kst.date()
    closed = [d for d in _sessions_with_today(sessions, today)
              if d < today or (now_kst.hour, now_kst.minute) >= close_done]
    return closed[-1] if closed else None


def get_latest_trading_day(now=None):
    """공개 시각(다음 거래일 PUBLISH_HOUR_KST시)이 지난 가장 최근 거래일을 반환한다."""
    now = (now or datetime.now(KST)).astimezone(KST)
    today = now.date()
    start = today - timedelta(days=CALENDAR_LOOKBACK_DAYS)
    sessions = []
    try:
        raw_days = stock.get_previous_business_days(fromdate=start.strftime("%Y%m%d"), todate=today.strftime("%Y%m%d"))
        sessions = [_to_date(d) for d in raw_days]
        print(f"[디버그] 최근 {CALENDAR_LOOKBACK_DAYS}일 내 거래일 개수: {len(sessions)}, 마지막: {max(sessions) if sessions else None}")
    except Exception as e:
        print(f"[경고] 거래일 조회 실패, 평일 달력으로 대체: {e}")
    if not sessions:
        global CALENDAR_FALLBACK
        CALENDAR_FALLBACK = True
        sessions = [start + timedelta(days=i) for i in range(CALENDAR_LOOKBACK_DAYS + 1)
                    if _is_weekday_session(start + timedelta(days=i))]
    global CALENDAR_SESSIONS
    CALENDAR_SESSIONS = list(sessions)
    hour = publish_hour_kst(now)
    expected = expected_trading_day_for(now, sessions, publish_hour=hour)
    if expected is None:
        print("[경고] 공개 기준을 충족한 거래일을 찾지 못함, 어제 날짜로 대체")
        expected = today - timedelta(days=1)
    print(f"[디버그] 기대 거래일: {expected} (현재 {now:%Y-%m-%d %H:%M} KST, 기준: 다음 거래일 {hour}시 공개)")
    return expected


def get_previous_trading_day(from_date):
    """from_date보다 이전의 가장 최근 거래일을 반환한다."""
    try:
        fromdate = (from_date - timedelta(days=CALENDAR_LOOKBACK_DAYS)).strftime("%Y%m%d")
        todate = (from_date - timedelta(days=1)).strftime("%Y%m%d")
        raw_days = stock.get_previous_business_days(fromdate=fromdate, todate=todate)
        days = sorted(_to_date(d) for d in raw_days)
        print(f"[디버그] {from_date} 이전 거래일 후보: {days[-3:] if days else '없음'}")
        if days:
            return max(days)
        print("[경고] 검색 범위 내 직전 거래일을 찾지 못함, 평일 달력으로 대체")
    except Exception as e:
        print(f"[경고] 직전 거래일 조회 실패: {e}")
    global CALENDAR_FALLBACK
    CALENDAR_FALLBACK = True
    return _previous_weekday_session(from_date)


def get_timestamp(data):
    ts = data.get("timestamp")
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def trigger_workflow(workflow_file):
    if not GITHUB_TOKEN or not REPO:
        print(f"[경고] GITHUB_TOKEN/REPO 정보 없음, {workflow_file} 자동 재실행 불가")
        return False
    url = f"https://api.github.com/repos/{REPO}/actions/workflows/{workflow_file}/dispatches"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    try:
        resp = requests.post(url, headers=headers, json={"ref": "main"}, timeout=15)
        if resp.status_code == 204:
            print(f"[디버그] {workflow_file} 재실행 요청 성공")
            return True
        print(f"[경고] {workflow_file} 재실행 요청 실패: {resp.status_code} {resp.text}")
        return False
    except Exception as e:
        print(f"[경고] {workflow_file} 재실행 요청 중 오류: {e}")
        return False


def parse_market_date(value):
    if value in (None, ""):
        return None
    raw = str(value).strip()
    try:
        if len(raw) == 8 and raw.isdigit():
            return datetime.strptime(raw, "%Y%m%d").date()
        return datetime.fromisoformat(raw[:10]).date()
    except ValueError:
        return None


def evaluate_market_freshness(value, expected_trading_day):
    market_date = parse_market_date(value)
    if market_date is None:
        return "확인불가(시장 기준일 없음)"
    return "정상" if market_date >= expected_trading_day else "오래됨"

RISK_SCORE_LAG_STATUS = "지연(마감 거래일 미반영)"
RISK_SCORE_INTRADAY_STATUS = "장중 값(마감 거래일 뒤 기준일)"  # W13: 경고만, any_stale 조건(오래됨·파일없음·확인불가) 밖이라 재실행 안 함


def evaluate_risk_score_freshness(value, expected_trading_day, last_closed_at_generation):
    """risk_score(Yahoo 출처) 판정 (D5).

    공개 기준(expected_trading_day)보다 늦으면 "오래됨"이라 Daily를 다시 돌린다.
    공개 기준은 맞지만 파일을 만든 시각에 이미 마감한 거래일이 빠졌으면 "지연"으로 경고만 한다(재실행 안 함, E32).
    """
    status = evaluate_market_freshness(value, expected_trading_day)
    if status == "정상" and last_closed_at_generation and parse_market_date(value) < last_closed_at_generation:
        return RISK_SCORE_LAG_STATUS
    if status == "정상" and last_closed_at_generation and parse_market_date(value) > last_closed_at_generation:
        return RISK_SCORE_INTRADAY_STATUS  # W13: 마감 전 장중 행(F72), 경고만
    return status


def evaluate_discovery_freshness(data, expected_trading_day):
    """A not-yet-ready ETF analysis universe is informational, not a stale market feed."""
    if data.get("universe_status") != "simplified_screen_ready":
        return "분석 유니버스 확인 필요"
    return evaluate_market_freshness(data.get("market_data_as_of"), expected_trading_day)


def evaluate_freshness(file_ts_utc, expected_trading_day, previous_trading_day, now_kst):
    if file_ts_utc is None:
        return "확인불가(timestamp 없음)"
    file_date = file_ts_utc.astimezone(KST).date()
    if file_date >= expected_trading_day:
        return "정상"
    if file_date == previous_trading_day and now_kst.hour < MARKET_CLOSE_HOUR_KST:
        return "정상(직전 거래일 기준, 오늘 장마감 전)"
    return "오래됨"


def _first_source_date(discovery, master):
    """Use market/source dates only; never infer a source date from a timestamp."""
    candidates = (
        (discovery, "source_as_of"),
        (discovery, "market_data_as_of"),
        (discovery, "date_used"),
        (master, "date_used"),
    )
    for payload, field in candidates:
        value = payload.get(field)
        parsed = parse_market_date(value)
        if parsed is not None:
            return parsed.isoformat(), field
    return None, None


def _count_value(value):
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        result = int(value)
    except (TypeError, ValueError):
        return None
    return result if result >= 0 else None


def _latest_krx_attempt(pipeline):
    """Describe the most recent KRX daily-feed step independently of saved success."""
    current_step = pipeline.get("current_step")
    completed_steps = pipeline.get("completed_steps") or []
    pipeline_status = pipeline.get("status")
    if current_step == KRX_REFRESH_STEP and pipeline_status == "failed":
        return {
            "status": "failed",
            "at": pipeline.get("failed_at"),
            "step": current_step,
            "error": pipeline.get("error"),
        }
    if current_step == KRX_REFRESH_STEP and pipeline_status in ("running", "in_progress"):
        return {"status": "in_progress", "at": None, "step": current_step, "error": None}
    if KRX_REFRESH_STEP in completed_steps:
        return {"status": "success", "at": None, "step": KRX_REFRESH_STEP, "error": None}
    return {"status": "확인 불가", "at": None, "step": current_step, "error": None}


def build_krx_market_checks(discovery, master, pipeline, expected_trading_day,
                            previous_trading_day, now=None):
    """Build separate price/NAV checks while retaining source success and latest attempt."""
    discovery = discovery if isinstance(discovery, dict) else {}
    master = master if isinstance(master, dict) else {}
    pipeline = pipeline if isinstance(pipeline, dict) else {}
    source_as_of, source_date_field = _first_source_date(discovery, master)
    fetched_at_value = discovery.get("fetched_at")
    freshness = build_freshness_metadata(
        {"source_as_of": source_as_of, "fetched_at": fetched_at_value},
        now=now or datetime.now(timezone.utc),
    )
    source_date_status = discovery.get("market_data_source_date_status")
    if source_date_status not in (None, "", "normal"):
        market_date_status = "확인 불가"
    else:
        market_date_status = evaluate_market_freshness(source_as_of, expected_trading_day)
    fetched_at = freshness.get("fetched_at")
    fetched_dt = datetime.fromisoformat(fetched_at) if fetched_at else None
    latest_attempt = _latest_krx_attempt(pipeline)

    definitions = (
        ("KRX 가격(종가)", "market_data_valid_close_ticker_count", "market_data_close_status"),
        ("KRX NAV", "market_data_valid_nav_ticker_count", "market_data_nav_status"),
    )
    checks = []
    for label, count_field, status_field in definitions:
        valid_count = _count_value(discovery.get(count_field))
        quality_status = discovery.get(status_field)
        if quality_status in (None, ""):
            quality_status = "확인 불가"
        if quality_status == "normal":
            status = market_date_status if fetched_at else "확인 불가"
        else:
            status = quality_status

        checks.append({
            "file": "data/etf_discovery.json",
            "data_type": label,
            "last_updated_utc": fetched_dt.isoformat() if fetched_dt else None,
            "last_updated_kst": fetched_dt.astimezone(KST).isoformat() if fetched_dt else None,
            "data_as_of": source_as_of,
            **freshness,
            "date_field": source_date_field,
            "expected_trading_day": expected_trading_day.isoformat(),
            "previous_trading_day": previous_trading_day.isoformat(),
            "valid_ticker_count": valid_count,
            "total_ticker_count": _count_value(discovery.get("market_data_total_ticker_count")),
            "quality_status": quality_status,
            "market_data_source_date_status": source_date_status or "확인 불가",
            "latest_attempt": dict(latest_attempt),
            "status": status,
        })
    return checks


def _read_optional_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def main():
    now_kst = datetime.now(KST)
    expected_trading_day = get_latest_trading_day()
    previous_trading_day = get_previous_trading_day(expected_trading_day)
    holiday_warning = holiday_list_warning(now_kst.date())
    if holiday_warning:
        print(f"[경고] KRX_HOLIDAYS 목록이 {max(KRX_HOLIDAYS)}까지만 있습니다. 다음 휴장일을 추가하세요")
    print(f"[디버그] 기대 거래일: {expected_trading_day}, 직전 거래일: {previous_trading_day}, 현재(KST): {now_kst}")
    print(f"[디버그] FORCE_ALL={FORCE_ALL}")

    results = []
    any_stale = False
    loaded_payloads = {}

    for check in CHECKS:
        path = check["file"]
        ts = None
        market_value = None
        freshness = {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            loaded_payloads[path] = data
            ts = get_timestamp(data)
            freshness = build_freshness_metadata(data, now=datetime.now(timezone.utc), max_age_hours=check.get("max_age_hours"))
            if check.get("date_field"):
                market_value = data.get(check["date_field"])
                if path == "data/etf_discovery.json":
                    status = evaluate_discovery_freshness(data, expected_trading_day)
                elif path == "data/risk_score.json":
                    made = last_closed_trading_day_for(ts.astimezone(KST), CALENDAR_SESSIONS) if ts else None
                    status = evaluate_risk_score_freshness(market_value, expected_trading_day, made)
                else:
                    status = evaluate_market_freshness(market_value, expected_trading_day)
            elif check.get("max_age_hours") is not None:
                age_hours = ((datetime.now(timezone.utc) - ts).total_seconds() / 3600) if ts else None
                status = "정상" if age_hours is not None and 0 <= age_hours <= check["max_age_hours"] else "오래됨"
            else:
                status = evaluate_freshness(ts, expected_trading_day, previous_trading_day, now_kst)
        except Exception as e:
            print(f"[경고] {path} 읽기 실패: {e}")
            status = "파일없음"

        result = {
            "file": path,
            "last_updated_utc": ts.isoformat() if ts else None,
            "last_updated_kst": ts.astimezone(KST).isoformat() if ts else None,
            "data_as_of": market_value,
            **freshness,
            "date_field": check.get("date_field"),
            "expected_trading_day": expected_trading_day.isoformat(),
            "previous_trading_day": previous_trading_day.isoformat(),
            "status": status,
        }
        print(f"[디버그] {path}: {status} (data_as_of={market_value})")
        if FORCE_ALL or (path not in RECOVERY_EXEMPT_FILES and (status in ("오래됨", "파일없음") or status.startswith("확인불가"))):
            any_stale = True
        results.append(result)

    krx_checks = build_krx_market_checks(
        loaded_payloads.get("data/etf_discovery.json", {}),
        loaded_payloads.get("data/etf_master_list.json", {}),
        _read_optional_json("data/daily_data_pipeline.json"),
        expected_trading_day,
        previous_trading_day,
        now=datetime.now(timezone.utc),
    )
    results.extend(krx_checks)
    if any(item["status"] == "오래됨" or item["status"].startswith("확인 불가") for item in krx_checks):
        any_stale = True

    if any_stale or FORCE_ALL:
        triggered = False if CHECK_ONLY else trigger_workflow(RECOVERY_WORKFLOW)
        for result in results:
            if result["status"] != "정상" or FORCE_ALL:
                result["retrigger_requested"] = triggered
                result["retrigger_reason"] = "강제 전체갱신" if FORCE_ALL else "시장 데이터 기준일/수집상태 미충족"
    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "expected_trading_day": expected_trading_day.isoformat(),
        "previous_trading_day": previous_trading_day.isoformat(),
        "holiday_list_until": max(KRX_HOLIDAYS).isoformat(),
        "holiday_list_warning": holiday_warning,
        "force_all": FORCE_ALL,
        "calendar_source": "weekday_fallback" if CALENDAR_FALLBACK else "krx",
        "publish_hour_kst": publish_hour_kst(now_kst),
        "market_data_default_source": active_default_source(now_kst),
        "krx_open_api_last_day": KRX_OPEN_API_LAST_DAY.isoformat(),
        "any_stale": any_stale,
        "checks": results,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/system_health.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
