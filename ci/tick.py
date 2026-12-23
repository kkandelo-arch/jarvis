# D1-3 tick (158차): GitHub schedule 지연·누락(F55)을 메운다.
# 외부 스케줄러(1층) 또는 자체 schedule(2층)로 실행된다. 워크플로마다 가드의 schedule 판단
# (run_guard.evaluate)이 실행이고 정책(시간 창, 대기·실행 중 run 없음, 최소 간격, 하루 상한)을
# 만족하면 workflow_dispatch로 실행한다. dispatch된 run은 가드가 항상 실행으로 보므로 판단은 여기서 끝낸다.
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_guard as g  # noqa: E402

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import market_schedule as ms  # noqa: E402

# 키: (워크플로 파일, 창 시작, 창 끝(KST), 최소 간격(분), 하루 최대 dispatch 수)
# daily: 직전 거래일 자료는 다음 날 아침에 열림(12-16 04:41 없음, 10:08 있음)
# stock_master: 공공데이터포털은 다음 영업일 13시 이후 개방, 상한으로 헛실행 제한
# etf_ranking: 마감(15:40) 뒤 생성만 인정(B21) / etfro: 제공처 16:15 갱신 뒤
POLICY = {
    "daily": ("daily_data_pipeline.yml", "08:00", "13:00", 60, 4),
    "risk_score": ("risk_score.yml", "08:30", "15:00", 90, 2),
    "risk_monitor": ("risk_monitor.yml", "09:00", "16:30", 14, 32),
    "stock_master": ("build_stock_master_list.yml", "13:15", "20:00", 90, 3),
    "etf_ranking": ("build_etf_ranking.yml", "15:45", "19:00", 60, 3),
    "etfro": ("etfro_holdings.yml", "16:30", "20:00", 60, 3),
    "backtest": ("backtest.yml", "05:00", "23:00", 360, 1),
    "dart_corp_map": ("build_dart_corp_map.yml", "05:00", "23:00", 360, 1),
}
# system_health는 가드가 없어 거래일 11:00 뒤 run이 없을 때 한 번만
HEALTH = ("system_health.yml", "11:05", "13:00")
ACTIVE = {"queued", "in_progress", "waiting", "pending", "requested"}


def parse_kst(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(g.KST)


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_window(now, start, end):
    return minutes(start) <= now.hour * 60 + now.minute <= minutes(end)


def _times(runs):
    return [(parse_kst(x["createdAt"]), x) for x in runs]


FAILED_CONCLUSIONS = {"failure", "timed_out", "startup_failure"}


def plan(now, guard_run, runs, policy, max_consecutive_failures=2, no_progress_limit=None):
    """정책·회로차단(Circuit Breaker, B48·S7+) 평가.

    - max_consecutive_failures: 오늘 완료된 dispatch 중 최근 N건이 연속 실패면 추가 재시도 중단.
    - no_progress_limit: 오늘 성공 완료된 dispatch가 N건 이상인데도 가드가 여전히 미충족이면
      같은 원천 결측 반복(F110)으로 보고 헛실행 중단.
    """
    _, start, end, gap, cap = policy
    if not in_window(now, start, end):
        return False, f"창 밖({start}~{end})"
    if not guard_run:
        return False, "가드 판단 건너뜀"
    ts = _times(runs)
    if any(x.get("status") in ACTIVE for _, x in ts):
        return False, "대기·실행 중 run 있음"
    if ts:
        last = max(t for t, _ in ts)
        if now - last < timedelta(minutes=gap):
            return False, f"마지막 run {last:%m-%d %H:%M}, 최소 간격 {gap}분 안"
    today_dispatches = sorted(
        [(t, x) for t, x in ts if x.get("event") == "workflow_dispatch" and t.date() == now.date()],
        key=lambda item: item[0],
        reverse=True,
    )
    n = len(today_dispatches)
    if n >= cap:
        return False, f"오늘 dispatch {n}회, 상한 {cap}"
    if max_consecutive_failures and n >= max_consecutive_failures:
        recent = today_dispatches[:max_consecutive_failures]
        if all(str(x.get("conclusion") or "").lower() in FAILED_CONCLUSIONS for _, x in recent):
            return False, f"오늘 연속 실패 {max_consecutive_failures}회로 재실행 중단(회로차단)"
    if no_progress_limit is not None:
        succeeded = sum(1 for _, x in today_dispatches if str(x.get("conclusion") or "").lower() == "success")
        if succeeded >= no_progress_limit:
            return False, f"오늘 성공 실행 {succeeded}회에도 기준일 미진전(무효 재실행 차단)"
    return True, f"dispatch(오늘 {n + 1}/{cap})"


def policy_for(key, now):
    """전환일(2027-01-29) 기준으로 daily 창을 자동 전환한다 (S3-2/W5·W6)."""
    pol = POLICY[key]
    if key == "daily":
        start, end = ms.daily_tick_window(now)
        return (pol[0], start, end, pol[3], pol[4])
    return pol


def health_window_for(now):
    """전환일 기준으로 system_health 창(시작, 끝, 완료 기준 시각)을 반환한다."""
    return ms.health_tick_window(now)


def plan_health(now, is_session, runs):
    start, end, ready_after = health_window_for(now)
    if not is_session:
        return False, "거래일 아님"
    if not in_window(now, start, end):
        return False, f"창 밖({start}~{end})"
    ts = _times(runs)
    if any(x.get("status") in ACTIVE for _, x in ts):
        return False, "대기·실행 중 run 있음"
    done = [t for t, _ in ts if t.date() == now.date() and t.hour * 60 + t.minute >= minutes(ready_after)]
    if done:
        return False, f"오늘 {ready_after} 뒤 run 있음({max(done):%H:%M})"
    return True, "dispatch(오늘 1/1)"


def gh(args):
    r = subprocess.run(["gh"] + args, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300])
    return r.stdout


def runs_of(repo, wf):
    return json.loads(gh(["run", "list", "--repo", repo, "--workflow", wf, "--limit", "40",
                          "--json", "status,event,createdAt,conclusion"]) or "[]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", default="", help="테스트용 시각(ISO, 시간대 포함)")
    a = ap.parse_args()
    lines = []

    def out(s):
        lines.append(s)
        print(s)

    errors = 0
    now = parse_kst(a.now) if a.now else datetime.now(g.KST)
    out(f"[tick] {now:%Y-%m-%d %H:%M} KST | {'미리보기' if a.dry_run else '실행'} | {a.repo}")
    try:
        if not a.repo:
            raise RuntimeError("repo 정보 없음")
        cal = g.Cal(g.load_holidays())
        read = g.make_reader(bool(os.environ.get("GITHUB_ACTIONS")))
    except Exception as e:
        out(f"[tick] 준비 실패 | {type(e).__name__}: {e}")
        sys.exit(1)
    for key, pol in list(POLICY.items()) + [("system_health", None)]:
        guard = "-"
        try:
            if pol is None:
                wf = HEALTH[0]
                h_start, h_end, _ = health_window_for(now)
                if in_window(now, h_start, h_end):
                    go, why = plan_health(now, cal.is_session(now.date()), runs_of(a.repo, wf))
                else:
                    go, why = False, f"창 밖({h_start}~{h_end})"
            else:
                eff_pol = policy_for(key, now)
                wf = eff_pol[0]
                if not in_window(now, eff_pol[1], eff_pol[2]):
                    go, why = False, f"창 밖({eff_pol[1]}~{eff_pol[2]})"
                else:
                    run, reason = g.evaluate(key, "schedule", now, cal, read)
                    guard = ("실행" if run else "건너뜀") + f"({reason})"
                    no_prog = 2 if key in ("daily", "risk_score") else None
                    if key == "risk_score" and now.hour < ms.PORTAL_CACHE_READY_HOUR_KST:
                        no_prog = 1  # 오전 1회 미진전 시 13시 공공데이터포털 공개 후 2차 시도까지 대기
                    go, why = plan(now, run, runs_of(a.repo, wf) if run else [], eff_pol, no_progress_limit=no_prog)
            if go and not a.dry_run:
                gh(["workflow", "run", wf, "--repo", a.repo, "--ref", "main"])
                why += " 요청 완료"
            elif go:
                why += " 예정(미리보기)"
            out(f"[tick] {key} | {'dispatch' if go else '안 함'} | {why} | 가드 {guard}")
        except Exception as e:
            errors += 1
            out(f"[tick] {key} | 오류 | {type(e).__name__}: {e}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()