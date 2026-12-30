"""
DC 자비스 - Web Push 알림 발송 공용 모듈
다른 스크립트에서 import해서 send_notification()을 호출하거나,
커맨드라인에서 --title/--body/--url/--ttl 인자로 직접 실행 가능.
"""
import argparse
import json
import os
import sys

try:
    from pywebpush import webpush, WebPushException
except ImportError:  # pragma: no cover - 테스트·최소 환경 방어
    webpush = None

    class WebPushException(Exception):
        def __init__(self, message="", response=None):
            super().__init__(message)
            self.response = response


DEFAULT_SUBSCRIPTION_FILE = "data/push_subscription.json"
SUBSCRIPTION_FILE = DEFAULT_SUBSCRIPTION_FILE
DEFAULT_PUSH_STATUS_FILE = "data/push_status.json"
PUSH_STATUS_FILE = DEFAULT_PUSH_STATUS_FILE
# RFC 8030 / B41: pywebpush 기본값 ttl=0(now-or-never)이면 수신 기기가 절전·오프라인일 때
# 알림이 저장되지 않고 즉시 버려진다. 24시간(86400초) 보존으로 적시 전달을 보장한다.
DEFAULT_TTL_SECONDS = 86400
DEFAULT_TIMEOUT_SECONDS = 15


def _load_subscription():
    if not os.path.exists(SUBSCRIPTION_FILE):
        print(f"[알림 건너뜀] {SUBSCRIPTION_FILE} 없음 — 아직 구독 전")
        return None
    try:
        with open(SUBSCRIPTION_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
        if not content:
            print(f"[알림 건너뜀] {SUBSCRIPTION_FILE} 비어있음")
            return None
        return json.loads(content)
    except Exception as e:
        print(f"[경고] {SUBSCRIPTION_FILE} 파싱 실패: {e}")
        return None


def _normalize_ttl(ttl):
    if ttl is None:
        return DEFAULT_TTL_SECONDS
    try:
        return max(0, int(ttl))
    except (TypeError, ValueError):
        return DEFAULT_TTL_SECONDS


def _normalize_timeout(timeout):
    if timeout is None:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        return max(1, int(timeout))
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT_SECONDS


def _record_push_status(status, http_status=None, detail=None, endpoint=None):
    """최근 푸시 발송/만료 상태를 기록한다. (단위테스트가 임시 SUBSCRIPTION_FILE을 쓸 때는 저장소 파일을 오염시키지 않음)"""
    if (
        os.path.abspath(SUBSCRIPTION_FILE) != os.path.abspath(DEFAULT_SUBSCRIPTION_FILE)
        and os.path.abspath(PUSH_STATUS_FILE) == os.path.abspath(DEFAULT_PUSH_STATUS_FILE)
    ):
        return
    try:
        from datetime import datetime, timezone
        now_iso = datetime.now(timezone.utc).isoformat()
        existing = {}
        if os.path.exists(PUSH_STATUS_FILE):
            try:
                with open(PUSH_STATUS_FILE, "r", encoding="utf-8") as f:
                    existing = json.load(f) or {}
            except Exception:
                existing = {}
        endpoint_hint = ""
        if endpoint:
            s = str(endpoint)
            endpoint_hint = s[:36] + "..." + s[-10:] if len(s) > 50 else s
        payload = {
            "status": status,
            "http_status": http_status,
            "detail": str(detail or "")[:200],
            "updated_at": now_iso,
            "last_ok_at": now_iso if status == "ok" else existing.get("last_ok_at"),
            "expired_at": now_iso if status == "expired" else (None if status == "ok" else existing.get("expired_at")),
            "endpoint_hint": endpoint_hint or existing.get("endpoint_hint"),
        }
        folder = os.path.dirname(PUSH_STATUS_FILE)
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = PUSH_STATUS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, PUSH_STATUS_FILE)
    except Exception:
        pass


def send_notification(
    title,
    body,
    url=None,
    icon=None,
    ttl=DEFAULT_TTL_SECONDS,
    timeout=DEFAULT_TIMEOUT_SECONDS,
):
    """
    알림 1건 발송. 실패해도 예외를 던지지 않고 False를 반환한다.
    (알림 발송 실패로 다른 워크플로 전체가 죽지 않도록 하기 위함)
    """
    subscription = _load_subscription()
    if subscription is None:
        return False

    private_key = os.environ.get("VAPID_PRIVATE_KEY")
    subject = os.environ.get("VAPID_SUBJECT")
    if not private_key or not subject:
        print("[경고] VAPID_PRIVATE_KEY 또는 VAPID_SUBJECT 환경변수 없음")
        return False

    if webpush is None:
        print("[알림 발송 실패] pywebpush 모듈이 설치되어 있지 않음")
        return False

    payload = {
        "title": title,
        "body": body,
        "url": url or "https://github.com/kkandelo-arch/jarvis",
    }
    if icon:
        payload["icon"] = icon

    effective_ttl = _normalize_ttl(ttl)
    effective_timeout = _normalize_timeout(timeout)

    try:
        webpush(
            subscription_info=subscription,
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=private_key,
            vapid_claims={"sub": subject},
            ttl=effective_ttl,
            timeout=effective_timeout,
        )
        _record_push_status("ok", http_status=201, detail=title, endpoint=subscription.get("endpoint"))
        print(f"[알림 발송 성공] {title} - {body}")
        return True
    except WebPushException as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        if status in (404, 410):
            _record_push_status("expired", http_status=status, detail="구독 만료/취소됨 · 대시보드에서 재구독 필요", endpoint=subscription.get("endpoint"))
            print(
                f"[알림 발송 실패] 구독이 만료/취소됨 (status={status}). "
                f"docs/index.html 페이지에서 재구독 필요."
            )
        else:
            _record_push_status("error", http_status=status, detail=str(e), endpoint=subscription.get("endpoint"))
            print(f"[알림 발송 실패] {e}")
        return False
    except Exception as e:
        print(f"[알림 발송 실패] 예상치 못한 오류: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="DC 자비스 푸시 알림 발송")
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", required=True)
    parser.add_argument("--url", default=None)
    parser.add_argument("--icon", default=None)
    parser.add_argument("--ttl", type=int, default=DEFAULT_TTL_SECONDS)
    args = parser.parse_args()

    ok = send_notification(
        args.title,
        args.body,
        url=args.url,
        icon=args.icon,
        ttl=args.ttl,
    )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
