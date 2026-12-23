"""D1-1 실행 가드 (146차, B16·B19·B21·B22).

schedule 이벤트만 판단한다. push(코드 변경)·workflow_dispatch(수동·복구)는 항상 실행한다.
최신 main의 출력 날짜가 대상 이상이라고 확실할 때만 건너뛰고, 판단할 수 없거나 오류면 실행한다.
"""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, time, timedelta, timezone

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import market_schedule as ms  # noqa: E402

KST = ms.KST
PUBLISH_HOUR_KST = ms.publish_hour_kst()
OPEN = time(9, 0)
CLOSE = time(15, 30)
CLOSE_DONE = time(*ms.CLOSE_DONE_HM_KST)  # 장 마감 15:30 + 여유, ETF 랭킹 cron(15:40 KST)과 같다
ETFRO_READY = time(16, 15)  # 제공처 갱신 기준 시각

FILES = {
    "daily": "data/daily_data_pipeline.json",
    "risk_score": "data/risk_score.json",
    "stock_master": "data/krx_stock_master.json",
    "etfro": "data/etfro_holdings.json",
    "etf_ranking": "data/etf_ranking.json",
    "risk_monitor": "data/risk_alerts.json",
    "backtest": "data/backtest_result.json",
    "dart_corp_map": "data/dart_corp_map.json",
}


def load_holidays(path=None):
    """market_schedule.KRX_HOLIDAYS를 반환한다 (명시된 파일에 직접 정의가 있으면 우선 읽는다)."""
    if path is None:
        return ms.KRX_HOLIDAYS
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "KRX_HOLIDAYS" for t in node.targets):
            days = {
                date.fromisoformat(n.value)
                for n in ast.walk(node.value)
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", n.value)
            }
            if days:
                return frozenset(days)
    return ms.KRX_HOLIDAYS


class Cal:
    def __init__(self, holidays):
        self.holidays = holidays

    def is_session(self, d):
        return d.weekday() < 5 and d not in self.holidays

    def prev(self, d):
        d -= timedelta(days=1)
        while not self.is_session(d):
            d -= timedelta(days=1)
        return d

    def expected_day(self, now):
        """system_health.expected_trading_day_for와 같은 기준: D는 다음 거래일 publish_hour_kst(now)부터 공개. 가드 건너뜀 판단에는 쓰지 않는다(E32), D1-2 지연 판단용."""
        today = now.date()
        hour = ms.publish_hour_kst(now)
        latest = today if self.is_session(today) and now.hour >= hour else self.prev(today)
        return self.prev(latest)

    def last_closed(self, now, ready):
        d = now.date()
        if not (self.is_session(d) and now.time() >= ready):
            d = self.prev(d)
        return d

    def intraday(self, now, end):
        return self.is_session(now.date()) and OPEN <= now.time() < end


def to_date(v):
    s = str(v or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return datetime.strptime(s, "%Y%m%d").date()
    return date.fromisoformat(s[:10])


def to_kst(v):
    dt = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"시간대 없는 시각 {v}")
    return dt.astimezone(KST)


def at(d, t):
    return datetime.combine(d, t, tzinfo=KST)


RISK_FILE = FILES["risk_score"]


def d_daily(now, cal, read):
    # F108(350차): 비거래일(주말·KRX_HOLIDAYS)에는 파일을 읽기 전에 건너뛴다. 직전 거래일 자료는 다음 거래일 공개 뒤 받는다.
    # W11 B(362차, F90·F110): KOSPI 지연만으로 무거운 전체 Daily를 재실행하지 않고 d_risk_score로 분리한다.
    if not cal.is_session(now.date()):
        return False, f"비거래일 {now:%Y-%m-%d}이라 건너뜀(F108)"
    if ms.effective_market_data_source(now) == "portal" and now.hour < ms.PORTAL_CACHE_READY_HOUR_KST:
        return False, f"포털 공개({ms.PORTAL_CACHE_READY_HOUR_KST:02d}:00 KST) 전이라 건너뜀(F5·W5)"
    d = read(FILES["daily"])
    tgt = cal.last_closed(now, CLOSE_DONE)  # E32: 마지막으로 마감한 거래일 (공개 시각 기준은 D1-2 지연 판단에만)
    dates = d["data_dates"]
    got = min(to_date(d["target_market_date"]), to_date(dates["etf_master"]), to_date(dates["etf_discovery"]))
    status = str(d.get("status") or "")
    ok = status.startswith("success") and got >= tgt
    return not ok, f"대상 {tgt}, 기준일 {got}, 상태 {status}"


def d_risk_score(now, cal, read):
    """W11 B(362차, F90·F110): 거래일에 KOSPI 기준일이 직전 마감 거래일보다 앞설 때만 risk_score.yml을 단독 재실행한다."""
    if not cal.is_session(now.date()):
        return False, f"비거래일 {now:%Y-%m-%d}이라 건너뜀(F108)"
    tgt = cal.last_closed(now, CLOSE_DONE)
    kospi = to_date(read(RISK_FILE)["market_data_as_of"])
    ok = kospi >= tgt
    return not ok, f"대상 {tgt}, KOSPI {kospi}"


def d_stock_master(now, cal, read):
    tgt = cal.last_closed(now, CLOSE_DONE)  # E32: 마지막으로 마감한 거래일 (공개 시각 기준은 D1-2 지연 판단에만)
    got = to_date(read(FILES["stock_master"])["date_used"])
    return got < tgt, f"대상 {tgt}, date_used {got}"


def d_etfro(now, cal, read):
    s = cal.last_closed(now, ETFRO_READY)
    ts = to_kst(read(FILES["etfro"])["generated_at"])
    return ts < at(s, ETFRO_READY), f"기준 {s} 16:15, 마지막 생성 {ts:%m-%d %H:%M} KST"


def d_etf_ranking(now, cal, read):
    if cal.intraday(now, CLOSE_DONE):
        return False, f"장중({now:%H:%M})이라 부분 일봉을 쓰게 돼 건너뜀(B21)"
    d = read(FILES["etf_ranking"])
    asof, ts = to_date(d["data_as_of"]), to_kst(d["timestamp"])
    need = cal.last_closed(now, CLOSE_DONE)
    complete = ts >= at(asof, CLOSE_DONE)
    ok = asof >= need and complete
    return not ok, f"대상 {need}, data_as_of {asof}, 생성 {ts:%m-%d %H:%M} KST{'' if complete else '(장중 생성)'}"


def d_risk_monitor(now, cal, read):
    if cal.intraday(now, CLOSE):
        return True, f"장중({now:%H:%M}) 감시"
    s = cal.last_closed(now, CLOSE_DONE)
    ts = to_kst(read(FILES["risk_monitor"])["timestamp"])
    return ts < at(s, CLOSE_DONE), f"마감 뒤 최종: 대상 {s}, 마지막 생성 {ts:%m-%d %H:%M} KST"


def d_backtest(now, cal, read):
    ts = to_kst(read(FILES["backtest"])["timestamp"])
    same = ts.isocalendar()[:2] == now.isocalendar()[:2]
    return not same, f"마지막 생성 {ts:%m-%d %H:%M} KST, 같은 주 {'예' if same else '아니오'}"


def d_dart_corp_map(now, cal, read):
    ts = to_kst(read(FILES["dart_corp_map"])["timestamp"])
    same = (ts.year, ts.month) == (now.year, now.month)
    return not same, f"마지막 생성 {ts:%m-%d %H:%M} KST, 같은 달 {'예' if same else '아니오'}"


DECIDERS = {
    "daily": d_daily,
    "risk_score": d_risk_score,
    "stock_master": d_stock_master,
    "etfro": d_etfro,
    "etf_ranking": d_etf_ranking,
    "risk_monitor": d_risk_monitor,
    "backtest": d_backtest,
    "dart_corp_map": d_dart_corp_map,
}


def evaluate(workflow, event, now, cal, read):
    if event != "schedule":
        return True, f"{event or '알 수 없는'} 이벤트는 항상 실행(코드 변경·수동·복구)"
    try:
        return DECIDERS[workflow](now, cal, read)
    except Exception as e:
        return True, f"판단 불가라 실행({type(e).__name__}: {e})"


def make_reader(remote):
    state = {}

    def read(path):
        if remote:
            if "ok" not in state:
                r = subprocess.run(["git", "fetch", "--depth=1", "origin", "main"], capture_output=True, text=True)
                state["ok"] = r.returncode == 0
                if not state["ok"]:
                    print("[경고] origin/main을 받지 못해 체크아웃한 파일을 읽어요")
            if state["ok"]:
                r = subprocess.run(["git", "show", f"FETCH_HEAD:{path}"], capture_output=True, text=True, encoding="utf-8")
                if r.returncode == 0:
                    return json.loads(r.stdout)
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    return read


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workflow", required=True)
    ap.add_argument("--event", default=os.environ.get("GITHUB_EVENT_NAME", ""))
    ap.add_argument("--now", default="", help="테스트용 시각(ISO, 시간대 포함)")
    a = ap.parse_args()
    try:
        now = to_kst(a.now) if a.now else datetime.now(KST)
        cal = Cal(load_holidays()) if a.event == "schedule" else None
        run, reason = evaluate(a.workflow, a.event, now, cal, make_reader(bool(os.environ.get("GITHUB_ACTIONS"))))
    except Exception as e:
        run, reason = True, f"판단 불가라 실행({type(e).__name__}: {e})"
    line = f"[가드] {a.workflow} | {a.event or '-'} | {'실행' if run else '건너뜀'} | {reason}"
    print(line)
    for key, text in (("GITHUB_OUTPUT", f"run={'true' if run else 'false'}\n"), ("GITHUB_STEP_SUMMARY", line + "\n")):
        if os.environ.get(key):
            with open(os.environ[key], "a", encoding="utf-8") as f:
                f.write(text)


if __name__ == "__main__":
    main()
