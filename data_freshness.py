"""Per-source data freshness metadata for Jarvis.

Keep source time (when the market/source data applies) separate from
collection time (when Jarvis fetched or wrote the payload).
"""
from datetime import datetime, timezone


FETCH_TIME_FIELDS = ("fetched_at", "collected_at", "source_checked_at", "updated_at", "timestamp")
SOURCE_TIME_FIELDS = ("source_as_of", "market_data_as_of", "data_as_of", "date_used")


def _parse_datetime(value):
    if value in (None, ""):
        return None
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        # Date-only / compact KRX dates are source dates, not fetch timestamps.
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _first_value(payload, fields):
    for field in fields:
        value = payload.get(field)
        if value not in (None, ""):
            return field, value
    return None, None


def build_freshness_metadata(payload, now=None, max_age_hours=None):
    """Return explicit source/fetch timestamps and a conservative freshness state."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    now = now.astimezone(timezone.utc)

    fetch_field, fetch_value = _first_value(payload, FETCH_TIME_FIELDS)
    source_field, source_value = _first_value(payload, SOURCE_TIME_FIELDS)
    fetched_at = _parse_datetime(fetch_value)
    age_hours = None
    if fetched_at is not None:
        age_hours = round((now - fetched_at).total_seconds() / 3600, 2)

    if fetched_at is None:
        status = "확인불가(수집시각 없음)"
    elif age_hours < 0:
        status = "확인불가(미래 수집시각)"
    elif max_age_hours is not None and age_hours > max_age_hours:
        status = "오래됨"
    else:
        status = "정상"

    return {
        "source_as_of": str(source_value) if source_value is not None else None,
        "source_time_field": source_field,
        "fetched_at": fetched_at.isoformat() if fetched_at else None,
        "fetch_time_field": fetch_field,
        "data_age_hours": age_hours,
        "freshness_status": status,
    }
