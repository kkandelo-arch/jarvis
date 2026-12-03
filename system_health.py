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

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
REPO = os.environ.get("GITHUB_REPOSITORY")
FORCE_ALL = os.environ.get("FORCE_ALL", "false").lower() == "true"
CHECK_ONLY = os.environ.get("CHECK_ONLY", "false").lower() == "true"

CHECKS = [
    {"file": "data/etf_master_list.json", "date_field": "date_used"},
    {"file": "data/etf_discovery.json", "date_field": "market_data_as_of"},
    {"file": "data/portfolio_snapshot.json", "date_field": "market_data_as_of"},
    {"file": "data/risk_score.json", "date_field": "market_data_as_of"},
    {"file": "data/dart_smart_scores.json", "max_age_hours": 36},
]
RECOVERY_WORKFLOW = "daily_data_pipeline.yml"

KST = timezone(timedelta(hours=9))
MARKET_CLOSE_HOUR_KST = 16

# 거래일 조회 시 과거로 몇 일까지 넉넉하게 검색할지 (한국 최장 연휴도 10일을 넘긴 적 없음, 3배 여유)
CALENDAR_LOOKBACK_DAYS = 30


def _to_date(x):
    """pandas Timestamp든 datetime.date든 date로 통일"""
    return x.date() if hasattr(x, "date") else x


def get_latest_trading_day():
    """KRX 일별 API의 다음 날 반영 주기를 고려해 오늘 이전 최근 거래일을 반환한다."""
    now = datetime.now(KST)
    today = now.date()
    # KRX ETF daily API finalizes the just-ended session on the next KST morning.
    # Treat the latest completed/published session as the last trading day before today.
    cutoff = today - timedelta(days=1)
    try:
        fromdate = (cutoff - timedelta(days=CALENDAR_LOOKBACK_DAYS)).strftime("%Y%m%d")
        todate = cutoff.strftime("%Y%m%d")
        raw_days = stock.get_previous_business_days(fromdate=fromdate, todate=todate)
        days = sorted(_to_date(d) for d in raw_days)
        print(f"[디버그] 최근 {CALENDAR_LOOKBACK_DAYS}일 내 거래일 개수: {len(days)}, 마지막: {days[-1] if days else None}")
        past_or_today = [d for d in days if d <= cutoff]
        if past_or_today:
            return max(past_or_today)
        print("[경고] 검색 범위 내 완료 거래일을 찾지 못함, 기준일 대체")
    except Exception as e:
        print(f"[경고] 거래일 조회 실패, 완료 기준일로 대체: {e}")
    return cutoff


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
        print("[경고] 검색 범위 내 직전 거래일을 찾지 못함, 하루 전 날짜로 대체")
    except Exception as e:
        print(f"[경고] 직전 거래일 조회 실패: {e}")
    return from_date - timedelta(days=1)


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


def main():
    now_kst = datetime.now(KST)
    expected_trading_day = get_latest_trading_day()
    previous_trading_day = get_previous_trading_day(expected_trading_day)
    print(f"[디버그] 기대 거래일: {expected_trading_day}, 직전 거래일: {previous_trading_day}, 현재(KST): {now_kst}")
    print(f"[디버그] FORCE_ALL={FORCE_ALL}")

    results = []
    any_stale = False

    for check in CHECKS:
        path = check["file"]
        ts = None
        market_value = None
        freshness = {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            ts = get_timestamp(data)
            freshness = build_freshness_metadata(data, now=datetime.now(timezone.utc), max_age_hours=check.get("max_age_hours"))
            if check.get("date_field"):
                market_value = data.get(check["date_field"])
                if path == "data/etf_discovery.json":
                    status = evaluate_discovery_freshness(data, expected_trading_day)
                elif path == "data/portfolio_snapshot.json" and int(data.get("holdings_count") or 0) == 0:
                    status = "정상"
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
        if FORCE_ALL or status in ("오래됨", "파일없음") or status.startswith("확인불가"):
            any_stale = True
        results.append(result)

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
        "force_all": FORCE_ALL,
        "any_stale": any_stale,
        "checks": results,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/system_health.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
