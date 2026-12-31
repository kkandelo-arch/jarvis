"""Single source of truth for KRX/data.go.kr schedule, cutover date, and holidays.

Standard-library only so lightweight scripts (ci/run_guard.py, ci/tick.py) can
import this module without importing pykrx, pandas, or requests (S3-2 / W5·W6).
"""
import os
from datetime import date, datetime, time as dt_time, timedelta, timezone

KST = timezone(timedelta(hours=9))

# F3·B45: KRX Open API ends 2027-01-29 (exact cutoff hour unknown, switch at 00:00 KST).
KRX_OPEN_API_LAST_DAY = date(2027, 1, 29)
KRX_OPEN_API_LAST_DAY_STR = "20270129"

# F5·F37·B6: system_health expected_trading_day publish margin hour (KST).
KRX_PUBLISH_HOUR_KST = 11
PORTAL_PUBLISH_HOUR_KST = 14

# B46·F5: earliest KST hour on the next trading day when day-D data is considered finalized.
# KRX Open API updates at 08:00 KST (preserves 09:37 Daily cache); portal updates after 13:00 KST.
KRX_CACHE_READY_HOUR_KST = 8
PORTAL_CACHE_READY_HOUR_KST = 13

# Market close 15:30 + 10 min margin (shared by system_health and ci/run_guard).
CLOSE_DONE_HM_KST = (15, 40)

# KRX weekday holidays (extend before 2027-01-10 warning threshold).
# 2026 잔여 + 2027년 KRX 증권시장 평일 휴장일 16거래일 전체 (B49: 우주항공청 2027년 월력요항·KRX 기준)
KRX_HOLIDAYS = frozenset(
    {
        date(2026, 12, 25),  # 성탄절
        date(2026, 12, 31),  # 2026 연말 휴장일
        date(2027, 1, 1),    # 신정
        date(2027, 2, 8),    # 설날 연휴
        date(2027, 2, 9),    # 설날 대체공휴일
        date(2027, 3, 1),    # 삼일절
        date(2027, 5, 3),    # 노동절 대체공휴일
        date(2027, 5, 5),    # 어린이날
        date(2027, 5, 13),   # 부처님오신날
        date(2027, 7, 19),   # 제헌절 대체공휴일
        date(2027, 8, 16),   # 광복절 대체공휴일
        date(2027, 9, 14),   # 추석 연휴
        date(2027, 9, 15),   # 추석
        date(2027, 9, 16),   # 추석 연휴
        date(2027, 10, 4),   # 개천절 대체공휴일
        date(2027, 10, 11),  # 한글날 대체공휴일
        date(2027, 12, 27),  # 성탄절 대체공휴일
        date(2027, 12, 31),  # 2027 연말 휴장일
    }
)


def to_kst(now=None):
    """Return a timezone-aware KST datetime."""
    if now is None:
        return datetime.now(KST)
    if isinstance(now, date) and not isinstance(now, datetime):
        return datetime.combine(now, dt_time(0, 0), tzinfo=KST)
    if now.tzinfo is None:
        return now.replace(tzinfo=KST)
    return now.astimezone(KST)


def is_portal_default(now=None):
    """True from 2027-01-29 00:00 KST onward."""
    return to_kst(now).date() >= KRX_OPEN_API_LAST_DAY


def active_default_source(now=None):
    """Default market data source when MARKET_DATA_SOURCE is auto/unset."""
    return "portal" if is_portal_default(now) else "krx"


def configured_market_data_source(env=None):
    """Read MARKET_DATA_SOURCE override: auto (default) | krx | portal."""
    src_env = os.environ if env is None else env
    value = (src_env.get("MARKET_DATA_SOURCE") or "auto").strip().lower()
    return value if value in ("auto", "krx", "portal") else "auto"


def effective_market_data_source(now=None, env=None):
    """Resolve effective primary source: explicit env override > date-based auto cutover."""
    configured = configured_market_data_source(env)
    if configured != "auto":
        return configured
    return active_default_source(now)


def publish_hour_kst(now=None, source=None, env=None):
    """Expected trading-day publish hour (11 for KRX, 14 for data.go.kr)."""
    resolved = (source or effective_market_data_source(now, env)).strip().lower()
    return PORTAL_PUBLISH_HOUR_KST if resolved == "portal" else KRX_PUBLISH_HOUR_KST


def cache_ready_hour_kst(now=None, source=None, env=None):
    """Finalized daily-cache threshold hour on the next trading day (8 KRX / 13 portal)."""
    resolved = (source or effective_market_data_source(now, env)).strip().lower()
    return PORTAL_CACHE_READY_HOUR_KST if resolved == "portal" else KRX_CACHE_READY_HOUR_KST


def is_trading_day(d, holidays=None):
    cal = load_all_holidays() if holidays is None else holidays
    return d.weekday() < 5 and d not in cal


def prev_trading_day(d, holidays=None):
    cal = load_all_holidays() if holidays is None else holidays
    cur = d - timedelta(days=1)
    while not is_trading_day(cur, cal):
        cur -= timedelta(days=1)
    return cur


def next_trading_day(d, holidays=None):
    cal = load_all_holidays() if holidays is None else holidays
    cur = d + timedelta(days=1)
    while not is_trading_day(cur, cal):
        cur += timedelta(days=1)
    return cur


def daily_tick_window(now=None, source=None, env=None):
    """Tick dispatch window (start, end KST) for daily_data_pipeline.yml."""
    resolved = (source or effective_market_data_source(now, env)).strip().lower()
    if resolved == "portal":
        return ("13:30", "19:00")
    return ("08:00", "13:00")


def health_tick_window(now=None, source=None, env=None):
    """Tick dispatch window (start, end, ready_after KST) for system_health.yml."""
    resolved = (source or effective_market_data_source(now, env)).strip().lower()
    if resolved == "portal":
        return ("14:05", "18:00", "14:00")
    return ("11:05", "13:00", "11:00")


def _parse_date_key(date_key):
    s = str(date_key or "").strip()
    if len(s) == 8 and s.isdigit():
        return datetime.strptime(s, "%Y%m%d").date()
    return date.fromisoformat(s[:10])


def is_fetched_before_publish(date_key, fetched_at, holidays=None, source=None, env=None):
    """True when fetched_at precedes the next trading day's finalized publish hour (KST).

    Uses KRX_HOLIDAYS and source-specific ready hour (KRX 08:00 / portal 13:00 KST)
    to replace the weekday-only midnight check from F102 (S3-2 / F24).
    """
    if not fetched_at:
        return False
    try:
        fetched = datetime.fromisoformat(str(fetched_at).strip().replace("Z", "+00:00"))
        day = _parse_date_key(date_key)
    except ValueError:
        return False
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=timezone.utc)
    next_session = next_trading_day(day, holidays)
    ready_hour = cache_ready_hour_kst(
        datetime.combine(next_session, dt_time(0, 0), tzinfo=KST),
        source=source,
        env=env,
    )
    ready_at = datetime.combine(next_session, dt_time(ready_hour, 0), tzinfo=KST)
    return fetched.astimezone(KST) < ready_at
EXTRA_HOLIDAYS_PATH = "data/krx_holidays_extra.json"
_EXTRA_HOLIDAYS_CACHE = {"key": None, "holidays": None}


def load_all_holidays(extra_path=None):
    """Return built-in KRX_HOLIDAYS merged with auto-synced future holidays if present."""
    resolved_path = EXTRA_HOLIDAYS_PATH if extra_path is None else extra_path
    exists = bool(resolved_path and os.path.exists(resolved_path))
    mtime = os.path.getmtime(resolved_path) if exists else None
    cache_key = (resolved_path, exists, mtime)
    if _EXTRA_HOLIDAYS_CACHE["key"] == cache_key and _EXTRA_HOLIDAYS_CACHE["holidays"] is not None:
        return _EXTRA_HOLIDAYS_CACHE["holidays"]

    merged = set(KRX_HOLIDAYS)
    if exists:
        try:
            import json as _json
            with open(resolved_path, "r", encoding="utf-8") as f:
                payload = _json.load(f)
            raw_dates = payload.get("holidays", []) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
            for item in raw_dates:
                try:
                    merged.add(date.fromisoformat(str(item)[:10]))
                except ValueError:
                    continue
        except Exception:
            pass
    result = frozenset(merged)
    _EXTRA_HOLIDAYS_CACHE["key"] = cache_key
    _EXTRA_HOLIDAYS_CACHE["holidays"] = result
    return result
