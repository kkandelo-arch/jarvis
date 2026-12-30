"""DC 자비스 운영 이상 적시 알림 (S7+, F111·B48·목적 9장).

Google SRE Workbook 증상 기반 알림 및 Alert Fatigue 방지 원칙(B48):
- 자동 복구 가능한 일시 지연('지연(...)')은 알리지 않는다.
- 자가복구 불가능하거나 확인이 필요한 증상 3가지만 중복 방지해 알린다:
  1) Daily 파이프라인 최종 실패 (daily-failure)
  2) 공개 시각 이후 지속되는 stale/파일없음/확인불가 (health-check)
  3) KRX_HOLIDAYS 만료 30일 전 경고 (7일 쿨다운)
- 알림 발송/읽기 오류가 파이프라인·자가검증을 중단시키지 않도록 항상 종료 코드 0을 반환한다(E32).
"""
import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

import market_schedule as ms

DAILY_STATUS_PATH = "data/daily_data_pipeline.json"
HEALTH_PATH = "data/system_health.json"
STATE_PATH = "data/ops_alert_state.json"
DASHBOARD_URL = "https://kkandelo-arch.github.io/jarvis/"
GITHUB_SECRETS_URL = "https://github.com/kkandelo-arch/jarvis/settings/secrets/actions"
STATE_RULE = "증상 기반 운영 이상 알림: 일반 증상 KST 하루 1회·같은 서명 재발송 없음, 휴장일 만료 7일 쿨다운 (S7+, B48)"
HOLIDAY_COOLDOWN_DAYS = 7
ACTIONABLE_STALE_PREFIXES = ("오래됨", "파일없음", "확인불가", "확인 불가")


def _load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else default
    except Exception:
        return default


def save_state(path, state):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def _now_kst(now=None):
    if now is None:
        return datetime.now(ms.KST)
    if isinstance(now, str):
        dt = datetime.fromisoformat(now.strip().replace("Z", "+00:00"))
        return dt.astimezone(ms.KST)
    return now.astimezone(ms.KST)


def _is_actionable_status(status):
    text = str(status or "").strip()
    if not text or text.startswith("정상") or text.startswith("지연"):
        return False
    return any(text.startswith(p) for p in ACTIONABLE_STALE_PREFIXES)


def _should_send(state, alert_key, signature, today_kst, cooldown_days=1):
    sent = ((state or {}).get("by_key") or {}).get(alert_key) or {}
    last_date_raw = sent.get("kst_date")
    last_sig = sent.get("signature")
    if not last_date_raw:
        return True
    try:
        last_date = date.fromisoformat(str(last_date_raw)[:10])
    except ValueError:
        return True
    elapsed = (today_kst - last_date).days
    if cooldown_days <= 1:
        return not (elapsed == 0 and last_sig == signature)
    return not (0 <= elapsed < cooldown_days and last_sig == signature)


def diagnose_auth_secret(error_text):
    """오류 메시지에서 만료/차단된 외부 API 키 또는 계정 Secret 이름을 자동 추정한다."""
    raw = str(error_text or "")
    low = raw.lower()
    if not raw.strip():
        return None
    auth_markers = (
        "401", "403", "unauthorized", "forbidden", "invalid key", "invalid_key",
        "service_key_is_not_registered", "service access denied", "unregistered",
        "limited_number_of_service_requests", "api key", "apikey", "인증", "비밀번호", "로그인 실패",
    )
    if not any(m in low for m in auth_markers):
        return None
    if any(k in low for k in ("data.go.kr", "공공데이터", "service_key", "servicekey", "portal")):
        return {
            "secret": "DATA_GO_KR_SERVICE_KEY",
            "label": "공공데이터포털 API 키",
            "url": GITHUB_SECRETS_URL,
        }
    if any(k in low for k in ("dart", "opendart", "금융감독원")):
        return {
            "secret": "DART_API_KEY",
            "label": "DART 전자공시 API 키",
            "url": GITHUB_SECRETS_URL,
        }
    if "fred" in low:
        return {
            "secret": "FRED_API_KEY",
            "label": "FRED 거시경제 API 키",
            "url": GITHUB_SECRETS_URL,
        }
    if any(k in low for k in ("krx", "data.krx.co.kr", "로그인")):
        return {
            "secret": "KRX_ID / KRX_PW / KRX_API_KEY",
            "label": "KRX 로그인·API 인증정보",
            "url": GITHUB_SECRETS_URL,
        }
    return {
        "secret": "GitHub Actions Secrets",
        "label": "외부 데이터 API 인증키",
        "url": GITHUB_SECRETS_URL,
    }


def build_daily_failure_alerts(daily_doc, pipeline_outcome, state, now=None):
    now_kst = _now_kst(now)
    today = now_kst.date()
    outcome = str(pipeline_outcome or "").strip().lower()
    doc_status = str((daily_doc or {}).get("status") or "").strip().lower()
    if outcome == "success" and doc_status != "failed":
        return []
    step = (daily_doc or {}).get("current_step") or "단계 미확인"
    err = (daily_doc or {}).get("error") or f"pipeline outcome={outcome or 'unknown'}"
    target = (daily_doc or {}).get("target_market_date") or "미확인"
    sig = f"{today.isoformat()}|{outcome or doc_status}|{step}"
    if not _should_send(state, "daily_pipeline_failed", sig, today, cooldown_days=1):
        return []
    title = f"🚨 DC 자비스 운영 이상 · Daily 파이프라인 실패 ({today.isoformat()})"
    auth_diag = diagnose_auth_secret(f"{step} {err}")
    action_line = (
        f"조치: {auth_diag['label']}({auth_diag['secret']}) 만료/인증 오류 의심 → {auth_diag['url']} 에서 키 갱신"
        if auth_diag
        else "조치: GitHub Actions Daily 로그를 확인하세요."
    )
    body = (
        f"증상: Daily 파이프라인이 완료되지 못했습니다 (상태: {outcome or doc_status})\n"
        f"중단 단계: {step} | 대상 거래일: {target}\n"
        f"원인: {str(err)[:160]}\n"
        f"{action_line}"
    )
    return [{
        "key": "daily_pipeline_failed",
        "signature": sig,
        "title": title,
        "body": body,
    }]


def build_health_alerts(health_doc, state, now=None):
    now_kst = _now_kst(now)
    today = now_kst.date()
    alerts = []
    if not isinstance(health_doc, dict) or not health_doc:
        return alerts

    publish_hour = ms.publish_hour_kst(now_kst)
    # 1) 공개 시각 이후에도 지속되는 stale/누락 (일시 지연 '지연(...)'은 제외)
    if health_doc.get("any_stale") and now_kst.hour >= publish_hour:
        bad = []
        for item in health_doc.get("checks") or []:
            st = item.get("status")
            if _is_actionable_status(st):
                label = item.get("data_type") or item.get("file") or "항목"
                as_of = item.get("data_as_of") or "없음"
                bad.append(f"{label}({st}, 기준일 {as_of})")
        if bad:
            expected = health_doc.get("expected_trading_day") or "미확인"
            sig = f"{expected}|{'|'.join(sorted(bad))}"
            if _should_send(state, "persistent_stale", sig, today, cooldown_days=1):
                title = f"⚠️ DC 자비스 운영 이상 · 최신 데이터 미갱신 ({expected})"
                body = (
                    f"증상: 공개 시각({publish_hour:02d}:00 KST) 이후에도 최신화되지 않은 자료가 있습니다.\n"
                    f"대상: {', '.join(bad[:4])}\n"
                    f"기대 거래일: {expected} | 확인 시각: {now_kst:%Y-%m-%d %H:%M} KST"
                )
                alerts.append({
                    "key": "persistent_stale",
                    "signature": sig,
                    "title": title,
                    "body": body,
                })

    # 2) KRX 휴장일 목록 만료 30일 전 경고 (7일 쿨다운)
    if health_doc.get("holiday_list_warning"):
        until = str(health_doc.get("holiday_list_until") or "미확인")
        sig = f"holiday_until|{until}"
        if _should_send(state, "holiday_list_expiring", sig, today, cooldown_days=HOLIDAY_COOLDOWN_DAYS):
            title = f"📅 DC 자비스 운영 안내 · KRX 휴장일 목록 만료 임박 ({until})"
            body = (
                f"증상: market_schedule.py KRX_HOLIDAYS가 {until}까지만 등록되어 있습니다.\n"
                f"조치: 다음 연도/분기 KRX 공식 휴장일을 market_schedule.py에 추가하세요."
            )
            alerts.append({
                "key": "holiday_list_expiring",
                "signature": sig,
                "title": title,
                "body": body,
            })

    return alerts


def run_alerts(alerts, state, send, now=None):
    now_kst = _now_kst(now)
    new_state = {
        "rule": STATE_RULE,
        "by_key": {k: dict(v) for k, v in ((state or {}).get("by_key") or {}).items()},
    }
    results = []
    for alert in alerts:
        ok = bool(send(title=alert["title"], body=alert["body"], url=DASHBOARD_URL))
        results.append((alert, ok))
        if ok:
            new_state["by_key"][alert["key"]] = {
                "kst_date": now_kst.date().isoformat(),
                "signature": alert["signature"],
                "sent_at": now_kst.astimezone(timezone.utc).isoformat(),
            }
    return new_state, results


def main(argv=None):
    parser = argparse.ArgumentParser(description="DC 자비스 운영 이상 적시 알림 (S7+)")
    parser.add_argument("--mode", choices=("daily-failure", "health-check"), required=True)
    parser.add_argument("--pipeline-outcome", default="")
    parser.add_argument("--now", default="", help="테스트용 시각(ISO, 시간대 포함)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        now_kst = _now_kst(args.now or None)
        state = _load_json(STATE_PATH, {})
        if args.mode == "daily-failure":
            alerts = build_daily_failure_alerts(_load_json(DAILY_STATUS_PATH, {}), args.pipeline_outcome, state, now=now_kst)
        else:
            alerts = build_health_alerts(_load_json(HEALTH_PATH, {}), state, now=now_kst)

        if args.dry_run:
            for alert in alerts:
                print(alert["title"])
                print(alert["body"])
            print(f"[운영 알림 미리보기] 대상 {len(alerts)}건")
            return 0

        if not alerts:
            print(f"[운영 알림] 모드={args.mode} | 발송 대상 0건")
            return 0

        from send_push import send_notification
        new_state, results = run_alerts(alerts, state, send_notification, now=now_kst)
        sent = sum(1 for _, ok in results if ok)
        print(f"[운영 알림] 모드={args.mode} | 발송 대상 {len(results)}건 | 성공 {sent}건 | 실패 {len(results) - sent}건")
        if new_state != state or not os.path.exists(STATE_PATH):
            save_state(STATE_PATH, new_state)
    except Exception as exc:  # E32: 알림 오류가 파이프라인·자가검증을 중단시키지 않음
        print(f"[운영 알림 건너뜀] {type(exc).__name__}: {str(exc)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
