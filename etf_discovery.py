"""
DC 자비스 - ETF 발굴 엔진 (v2.5 - 병렬 시세수집/일별 캐시/추세 대체)
가용 지표(모멘텀/52주밴드/거시/수급/DART 재무품질)를 원가중치 기준으로 재정규화 후
신뢰도 반영 조정점수를 산출하고, 매수후보/관심종목/관망/제외권장 라벨과
근거 한 줄 요약을 함께 표시
결과는 data/etf_discovery.json 에 저장됨
"""
import json
from json_io import atomic_write_json
from market_schedule import is_trading_day
import os
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
from krx_openapi import describe_active_etf_market_source, fetch_etf_daily_trade
from market_schedule import is_fetched_before_publish

from send_push import send_notification
from json_io import sanitize_json_value

CONFIDENCE_MULTIPLIER = {
    "높음": 1.10,
    "보통": 1.00,
    "낮음": 0.70,
    "표본부족": 0.85,
    "검증전": 0.85,
}

TODAY = datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)
FROM_1Y = (TODAY - timedelta(days=380)).strftime("%Y%m%d")
FROM_20D = (TODAY - timedelta(days=40)).strftime("%Y%m%d")
TO = TODAY.strftime("%Y%m%d")


def validate_universe_payload(payload, expected_master_as_of=None):
    """Validate Jarvis's simplified ETF analysis-universe screen.

    This is not a legal DC-eligibility certification or broker execution check.
    Standard 1x ETFs are included; leverage, inverse, futures-based and REIT
    ETFs are excluded by the user's confirmed analysis policy.
    """
    if not isinstance(payload, dict):
        return []
    if (payload.get("scope") != "market_wide_current_krx_etf_population"
            or payload.get("account_type") != "DC"
            or payload.get("status") != "simplified_screen_ready"
            or not payload.get("as_of") or not payload.get("source")):
        return []

    policy = payload.get("eligibility_policy") or {}
    if (policy.get("classification_mode") != "simplified_analysis_universe_screen"
            or policy.get("legal_eligibility_certification") is not False
            or policy.get("broker_execution_validation") is not False
            or policy.get("provider_specific_universes") is not False
            or policy.get("account_level_limits_in_scope") is not False):
        return []

    audit = payload.get("audit") or {}
    if expected_master_as_of and audit.get("krx_master_as_of") != expected_master_as_of:
        return []
    records = payload.get("classification_records")
    listed = payload.get("etfs")
    master_count = audit.get("krx_master_count")
    if (not isinstance(master_count, int) or isinstance(master_count, bool)
            or master_count <= 0
            or audit.get("classified_count") != master_count
            or not isinstance(records, list) or len(records) != master_count
            or not isinstance(listed, list)):
        return []

    categories = {
        "included", "excluded_leverage", "excluded_inverse",
        "excluded_futures", "excluded_reit", "needs_review",
    }
    category_counts = {}
    record_by_ticker = {}
    for item in records:
        if not isinstance(item, dict):
            return []
        ticker = str(item.get("ticker") or "").strip().upper()
        category = item.get("analysis_universe_status")
        multiple = item.get("tracking_multiple")
        name = str(item.get("name") or "").strip()
        index_name = str(item.get("underlying_index") or "").strip()
        identity = f"{name} {index_name}".lower()
        if (len(ticker) != 6 or not ticker.isascii() or not ticker.isalnum()
                or ticker in record_by_ticker or category not in categories
                or not item.get("isin")
                or item.get("source_status") != "live_verified"
                or not item.get("source_url") or not item.get("source_checked_at")
                or not item.get("checked_at")
                or item.get("eligibility_status") != "not_legally_assessed"):
            return []

        expected_inclusion = "included" if category == "included" else category
        if item.get("universe_inclusion_status") != expected_inclusion:
            return []
        if item.get("is_reit_etf") is not (category == "excluded_reit"):
            return []

        if category != "needs_review":
            if (not name or not index_name
                    or not isinstance(multiple, (int, float)) or isinstance(multiple, bool)):
                return []
        if category == "included" and multiple != 1:
            return []
        if category == "excluded_leverage" and not (
            multiple > 1 or "레버리지" in identity or "2x" in identity or "3x" in identity or "2배" in identity or "3배" in identity or "2 x" in identity or "3 x" in identity
        ):
            return []
        if category == "excluded_inverse" and not (
            multiple < 0 or "인버스" in identity or "inverse" in identity or "곱버스" in identity
        ):
            return []
        if category == "excluded_futures" and not (
            "선물" in identity or "future" in identity
        ):
            return []
        if category == "excluded_reit" and not (
            "리츠" in identity or "reit" in identity
        ):
            return []

        record_by_ticker[ticker] = item
        category_counts[category] = category_counts.get(category, 0) + 1

    if audit.get("category_counts") != category_counts:
        return []
    if audit.get("included_count") != category_counts.get("included", 0):
        return []
    if audit.get("excluded_count") != sum(
        category_counts.get(key, 0)
        for key in ("excluded_leverage", "excluded_inverse", "excluded_futures", "excluded_reit")
    ):
        return []
    if audit.get("needs_review_count") != category_counts.get("needs_review", 0):
        return []
    if len(listed) != category_counts.get("included", 0):
        return []

    listed_by_ticker = {}
    for item in listed:
        if not isinstance(item, dict):
            return []
        ticker = str(item.get("ticker") or "").strip().upper()
        record = record_by_ticker.get(ticker)
        if (not record or record.get("analysis_universe_status") != "included"
                or ticker in listed_by_ticker
                or item.get("isin") != record.get("isin")
                or item.get("name") != record.get("name")
                or item.get("analysis_universe_status") != "included"):
            return []
        listed_by_ticker[ticker] = item

    expected_tickers = {
        ticker for ticker, item in record_by_ticker.items()
        if item.get("analysis_universe_status") == "included"
    }
    if set(listed_by_ticker) != expected_tickers:
        return []

    return [
        (ticker, str(listed_by_ticker[ticker].get("name") or ticker), "Jarvis ETF 분석 유니버스")
        for ticker in sorted(expected_tickers)
    ]


def load_universe():
    """Load the verified simplified ETF analysis universe, not legal eligibility decisions."""
    path = "data/dc_etf_universe.json"
    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except FileNotFoundError:
        print(f"[중단] ETF 분석 유니버스 파일이 없습니다: {path}")
        return []
    except Exception as exc:
        print(f"[중단] ETF 분석 유니버스를 읽을 수 없습니다: {exc}")
        return []

    try:
        with open("data/krx_etf_listing_master.json", "r", encoding="utf-8") as master_file:
            master = json.load(master_file)
        master_as_of = str(master.get("collected_at") or "")[:10]
    except Exception:
        print("[중단] 최신 KRX ETF 마스터 기준일을 확인할 수 없습니다.")
        return []
    if not master_as_of:
        print("[중단] KRX ETF 마스터 기준일이 없습니다.")
        return []

    universe = validate_universe_payload(payload, expected_master_as_of=master_as_of)
    if not universe:
        print("[중단] 간소화 ETF 분석 유니버스의 원천·전체성·분류 검증에 실패했습니다.")
        return []
    print(f"[정보] Jarvis ETF 분석대상 {len(universe)}개 로드 (목록 기준일: {payload.get('as_of')})")
    return universe


MARKET_HISTORY_CACHE_DIR = ".cache/etf_market_history"
MARKET_HISTORY_CACHE_RETENTION_DAYS = 400
MARKET_HISTORY_CACHE_RETRY_DAYS = 7
MARKET_HISTORY_WORKERS = 4
# F102(345차): 하루치 응답에서 값이 있는 NAV·순자산총액 가운데 양수 비율 하한
MARKET_HISTORY_MIN_POSITIVE_RATIO = 0.9
_MARKET_KST = timezone(timedelta(hours=9))


def _market_day_cache_path(date_key):
    return os.path.join(MARKET_HISTORY_CACHE_DIR, f"{date_key}.json")


def _normalize_market_source_date(value):
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    raw = str(value).strip()
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
    try:
        parsed = pd.Timestamp(raw)
        return None if pd.isna(parsed) else parsed.date().isoformat()
    except (TypeError, ValueError):
        return None


def _latest_market_value_metadata(history, judgment_target_date=None):
    """Return per-ticker values and freshness against an independently supplied target date."""
    if history is None or history.empty:
        return {
            "close": None, "nav": None, "close_as_of": None, "nav_as_of": None,
            "observation_date": None, "judgment_target_date": _normalize_market_source_date(judgment_target_date),
            "market_data_freshness_status": "unknown", "premium_discount_pct": None,
            "premium_discount_status": "market_data_unavailable",
        }

    latest = history.iloc[-1]
    observation_date = _normalize_market_source_date(history.index[-1])
    target_date = _normalize_market_source_date(judgment_target_date)
    if target_date is None or observation_date is None:
        freshness_status = "unknown"
    elif observation_date == target_date:
        freshness_status = "current"
    else:
        freshness_status = "stale"

    def field_source_date(field_date_column):
        raw = latest[field_date_column] if field_date_column in latest.index else latest.get("기준일")
        return _normalize_market_source_date(raw)

    close = float(latest["종가"]) if "종가" in latest and pd.notna(latest["종가"]) else None
    nav = float(latest["NAV"]) if "NAV" in latest and pd.notna(latest["NAV"]) else None
    close_as_of = field_source_date("종가 기준일") if close is not None else None
    nav_as_of = field_source_date("NAV 기준일") if nav is not None else None

    status = "normal"
    premium = None
    if target_date is None:
        status = "judgment_target_date_unavailable"
    elif observation_date is None:
        status = "observation_date_unavailable"
    elif observation_date != target_date:
        status = "observation_date_mismatch"
    elif close is None:
        status = "close_unavailable"
    elif nav is None or nav <= 0:
        status = "nav_unavailable"
    elif close_as_of is None:
        status = "close_source_date_unavailable"
    elif nav_as_of is None:
        status = "nav_source_date_unavailable"
    elif close_as_of != target_date:
        status = "close_source_date_mismatch"
    elif nav_as_of != target_date:
        status = "nav_source_date_mismatch"
    else:
        premium = round((close / nav - 1) * 100, 3)

    return {
        "close": close,
        "nav": nav,
        "close_as_of": close_as_of,
        "nav_as_of": nav_as_of,
        "observation_date": observation_date,
        "judgment_target_date": target_date,
        "market_data_freshness_status": freshness_status,
        "premium_discount_pct": premium,
        "premium_discount_status": status,
    }


def _market_field_status(valid_count, total_count, source_date_status):
    if total_count <= 0:
        return "no_data"
    if valid_count <= 0:
        return "unavailable"
    if valid_count < total_count:
        return "partial"
    if source_date_status != "normal":
        return "source_date_unverified"
    return "normal"


def _market_response_metadata(date_key, daily, fetched_at):
    """Summarize the returned KRX response without conflating price and NAV."""
    total_count = int(len(daily)) if daily is not None else 0
    source_dates = []
    source_date_value_count = 0
    if daily is not None and not daily.empty and "기준일" in daily.columns:
        normalized_dates = [
            _normalize_market_source_date(value)
            for value in daily["기준일"].tolist()
        ]
        source_date_value_count = sum(value is not None for value in normalized_dates)
        source_dates = sorted({value for value in normalized_dates if value is not None})
    source_as_of = source_dates[0] if len(source_dates) == 1 else None
    requested_as_of = _normalize_market_source_date(date_key)
    if len(source_dates) > 1 or (source_dates and source_date_value_count != total_count):
        source_date_status = "mismatch"
    elif source_as_of is None:
        source_date_status = "unverified"
    elif source_as_of != requested_as_of:
        source_date_status = "mismatch"
    else:
        source_date_status = "normal"

    def valid_count(field):
        if daily is None or daily.empty or field not in daily.columns:
            return 0
        return int(pd.to_numeric(daily[field], errors="coerce").notna().sum())

    valid_close_count = valid_count("종가")
    valid_nav_count = valid_count("NAV")
    return {
        "requested_date": requested_as_of,
        "source_as_of": source_as_of,
        "fetched_at": fetched_at,
        "total_ticker_count": total_count,
        "valid_close_ticker_count": valid_close_count,
        "valid_nav_ticker_count": valid_nav_count,
        "source_date_status": source_date_status,
        "close_status": _market_field_status(valid_close_count, total_count, source_date_status),
        "nav_status": _market_field_status(valid_nav_count, total_count, source_date_status),
    }


def _cached_market_metadata(payload, date_key):
    """Read only metadata explicitly saved in a cache; never infer fetch time from mtime."""
    requested_date = _normalize_market_source_date(date_key)
    return {
        "requested_date": payload.get("requested_date", requested_date),
        "source_as_of": payload.get("source_as_of"),
        "fetched_at": payload.get("fetched_at"),
        "total_ticker_count": payload.get("total_ticker_count"),
        "valid_close_ticker_count": payload.get("valid_close_ticker_count"),
        "valid_nav_ticker_count": payload.get("valid_nav_ticker_count"),
        "source_date_status": payload.get("source_date_status"),
        "close_status": payload.get("close_status"),
        "nav_status": payload.get("nav_status"),
    }


def _market_rows_problem(rows):
    """값이 있는 NAV·순자산총액 가운데 양수 비율이 하한보다 낮으면 이유를 돌려준다 (F102: 12-18 순자산 0)."""
    if not isinstance(rows, dict) or not rows:
        return None
    for field in ("NAV", "순자산총액"):
        values = [row.get(field) for row in rows.values() if isinstance(row, dict)]
        numeric = pd.to_numeric(pd.Series(values, dtype="object"), errors="coerce").dropna()
        if numeric.empty:
            continue
        positive = int((numeric > 0).sum())
        if positive < len(numeric) * MARKET_HISTORY_MIN_POSITIVE_RATIO:
            return f"{field} 양수 {positive}/{len(numeric)}"
    return None


def _fetched_before_next_weekday(date_key, fetched_at):
    """fetched_at이 다음 거래일(주말·KRX_HOLIDAYS 제외) 공개 시각(KRX 08시 / 포털 13시 KST) 전이면 True (S3-2·F24·F102)."""
    return is_fetched_before_publish(date_key, fetched_at)


def _cached_market_day_refresh_reason(date_key, payload, rows):
    """성공으로 저장된 캐시도 읽을 때 다시 검사한다. 다시 받을 이유가 없으면 None (F102)."""
    problem = _market_rows_problem(rows)
    if problem:
        return problem
    retry_cutoff = (TODAY - timedelta(days=MARKET_HISTORY_CACHE_RETRY_DAYS)).strftime("%Y%m%d")
    fetched_at = payload.get("fetched_at")
    if date_key >= retry_cutoff and _fetched_before_next_weekday(date_key, fetched_at):
        return f"다음 거래일 공개 시각 전 수집 (fetched_at {fetched_at})"
    return None


def _load_or_fetch_market_day(date_key, wanted, include_metadata=False):
    """하루치 전종목 데이터를 캐시에서 읽고, 없으면 KRX API로 수집한다."""
    def result(rows, success, metadata):
        return (rows, success, metadata) if include_metadata else (rows, success)

    os.makedirs(MARKET_HISTORY_CACHE_DIR, exist_ok=True)
    path = _market_day_cache_path(date_key)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            rows = payload.get("rows", {})
            metadata = _cached_market_metadata(payload, date_key)
            if payload.get("rejected_reason"):
                metadata["rejected_reason"] = payload["rejected_reason"]
            refresh_reason = None
            if payload.get("success"):
                refresh_reason = _cached_market_day_refresh_reason(date_key, payload, rows)
                if refresh_reason is None:
                    return result(rows, True, metadata)
                print(f"[경고] ETF 일별 캐시 {date_key} 재수집: {refresh_reason}")
            # A recent empty response may mean KRX has not published the day's
            # finalized data yet. Retry it on the next run; only age out old
            # empty dates as non-trading days to avoid repeated holiday calls.
            retry_cutoff = (TODAY - timedelta(days=MARKET_HISTORY_CACHE_RETRY_DAYS)).strftime("%Y%m%d")
            if refresh_reason is None and date_key < retry_cutoff:
                return result(rows, False, metadata)
            if refresh_reason is None:
                print(f"[정보] 최근 미게시/빈 KRX 응답 {date_key}, 다음 수집에서 재시도")
        except Exception as exc:
            print(f"[경고] ETF 일별 캐시 {date_key} 손상, 재수집: {exc}")

    last_error = None
    for attempt in range(2):
        try:
            daily = fetch_etf_daily_trade(date_key, timeout=12)
            fetched_at = datetime.now(timezone.utc).isoformat()
            metadata = _market_response_metadata(date_key, daily, fetched_at)
            if daily is None or daily.empty:
                payload = {"success": False, **metadata, "rows": {}}
            else:
                daily = daily.copy()
                daily.index = daily.index.astype(str)
                from krx_openapi import etf_daily_frame_problem
                selected = daily.loc[daily.index.intersection(wanted)]
                rows = json.loads(selected.to_json(orient="index"))
                problem = etf_daily_frame_problem(daily, requested_date=date_key) or _market_rows_problem(rows)
                if problem:
                    print(f"[경고] KRX ETF 일별 응답 {date_key} 저장 거부: {problem}")
                    payload = {"success": False, **metadata, "rejected_reason": problem, "rows": {}}
                    metadata["rejected_reason"] = problem
                else:
                    payload = {"success": True, **metadata, "rows": rows}
            temp = path + ".tmp"
            with open(temp, "w", encoding="utf-8") as f:
                json.dump(sanitize_json_value(payload), f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            os.replace(temp, path)
            return result(payload["rows"], payload["success"], metadata)
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(0.8)
    raise RuntimeError(str(last_error))


def _prune_market_history_cache():
    cutoff = (TODAY - timedelta(days=MARKET_HISTORY_CACHE_RETENTION_DAYS)).strftime("%Y%m%d")
    try:
        for filename in os.listdir(MARKET_HISTORY_CACHE_DIR):
            if filename.endswith(".json") and filename[:8].isdigit() and filename[:8] < cutoff:
                os.remove(os.path.join(MARKET_HISTORY_CACHE_DIR, filename))
    except FileNotFoundError:
        pass


def _rejected_market_dates(metadata_by_date, successful_date_keys, retry_cutoff):
    """Report unsuccessful days with a recorded rejection within this lookup."""
    rejected = []
    for date_key in sorted(metadata_by_date, reverse=True):
        reason = (metadata_by_date[date_key] or {}).get("rejected_reason")
        if date_key in successful_date_keys or not reason:
            continue
        retry_until = (
            datetime.strptime(date_key, "%Y%m%d")
            + timedelta(days=MARKET_HISTORY_CACHE_RETRY_DAYS)
        ).strftime("%Y%m%d")
        rejected.append({
            "date": date_key,
            "reason": reason,
            "status": "retry" if date_key >= retry_cutoff else "excluded",
            "retry_until": retry_until,
        })
    return rejected


def load_etf_market_history(tickers, lookback_days=380, include_collection_metadata=False):
    """KRX ETF 일별 데이터를 4개 병렬 요청으로 수집하고 날짜별 캐시를 재사용한다."""
    wanted = {str(t) for t in tickers}
    rows_by_ticker = defaultdict(list)
    dates = []
    for offset in range(lookback_days - 1, -1, -1):
        day = TODAY - timedelta(days=offset)
        if is_trading_day(day.date()):
            dates.append((day, day.strftime("%Y%m%d")))

    successful_days = 0
    failed_days = 0
    metadata_by_date = {}
    successful_date_keys = set()
    with ThreadPoolExecutor(max_workers=MARKET_HISTORY_WORKERS) as pool:
        futures = {pool.submit(_load_or_fetch_market_day, date_key, wanted, include_collection_metadata): (day, date_key)
                   for day, date_key in dates}
        for future in as_completed(futures):
            day, date_key = futures[future]
            try:
                result = future.result()
                if include_collection_metadata:
                    rows, success, metadata = result
                    metadata_by_date[date_key] = metadata
                else:
                    rows, success = result
                if success:
                    successful_days += 1
                    successful_date_keys.add(date_key)
                for ticker, row in rows.items():
                    rows_by_ticker[str(ticker)].append((pd.Timestamp(day), row))
            except Exception as exc:
                failed_days += 1
                print(f"[경고] ETF 전종목 시세 {date_key} 조회 실패: {exc}")

    _prune_market_history_cache()
    if successful_days < 150:
        raise SystemExit(
            f"[중단] ETF 전종목 시세 수집일 {successful_days}일로 부족합니다. "
            "기존 발굴 결과를 보존합니다."
        )

    frames = {}
    for ticker, records in rows_by_ticker.items():
        records.sort(key=lambda x: x[0])
        frames[ticker] = pd.DataFrame(
            [row for _, row in records],
            index=[date for date, _ in records],
        )
    cache_files = sum(1 for _, date_key in dates if os.path.isfile(_market_day_cache_path(date_key)))
    print(
        f"[정보] ETF 전종목 일괄 시세 완료: {successful_days}거래일, "
        f"오류 {failed_days}일, 병렬 {MARKET_HISTORY_WORKERS}개, "
        f"캐시파일 {cache_files}일, 대상 ETF 시계열 {len(frames)}개"
    )
    if include_collection_metadata:
        latest_metadata = metadata_by_date[max(successful_date_keys)] if successful_date_keys else {
            "requested_date": None,
            "source_as_of": None,
            "fetched_at": None,
            "total_ticker_count": None,
            "valid_close_ticker_count": None,
            "valid_nav_ticker_count": None,
            "source_date_status": "unverified",
            "close_status": "unavailable",
            "nav_status": "unavailable",
        }
        retry_cutoff = (TODAY - timedelta(days=MARKET_HISTORY_CACHE_RETRY_DAYS)).strftime("%Y%m%d")
        rejected_dates = _rejected_market_dates(metadata_by_date, successful_date_keys, retry_cutoff)
        return frames, dict(latest_metadata, rejected_dates=rejected_dates)
    return frames


def load_macro_risk_level():
    try:
        with open("data/risk_score.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("composite_score", 50)
    except Exception as e:
        print(f"[경고] 위험도 데이터 로드 실패, 기본값(50) 사용: {e}")
        return 50


def load_backtest_confidence():
    try:
        with open("data/backtest_result.json", "r", encoding="utf-8") as f:
            bt = json.load(f)
    except Exception as e:
        print(f"[경고] 백테스트 결과 로드 실패, 신뢰도 라벨 '검증전' 처리: {e}")
        return {}

    confidence_map = {}
    for etf in bt.get("per_etf", []):
        buy_group = etf.get("buy_signal_group", {})
        win_rate = buy_group.get("win_rate_pct")
        count = buy_group.get("count", 0)
        if win_rate is None or count < 15:
            label = "표본부족"
        elif win_rate >= 65:
            label = "높음"
        elif win_rate >= 50:
            label = "보통"
        else:
            label = "낮음"
        confidence_map[etf["ticker"]] = {
            "label": label,
            "backtest_win_rate_pct": win_rate,
            "backtest_sample_count": count,
        }
    return confidence_map


def load_smart_scores():
    try:
        with open("data/dart_smart_scores.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        smart_map = {}
        stamp = datetime.fromisoformat(str(data.get("timestamp", "")).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - stamp).total_seconds() / 86400
        if age_days < 0 or age_days > 14:
            print(f"[경고] 기업 재무자료가 오래되어 미사용: {age_days:.1f}일")
            return {}
        usable_count = 0
        for item in data.get("results", []):
            ticker = str(item.get("ticker") or "").strip()
            if not ticker:
                continue
            usable = bool(
                item.get("smart_score") is not None
                and item.get("dart_applicable") is True
                and float(item.get("dart_applicable_weight_pct") or 0) >= 30
                and float(item.get("coverage_pct") or 0) >= 60
                and float(item.get("freshness_coverage_pct") or 0) >= 60
                and int(item.get("scored_holdings_count") or 0) >= 2
            )
            if usable:
                usable_count += 1
            smart_map[ticker] = {
                "smart_score": item.get("smart_score") if usable else None,
                "usable": usable,
                "coverage_pct": item.get("coverage_pct"),
                "freshness_coverage_pct": item.get("freshness_coverage_pct"),
                "scored_holdings_count": item.get("scored_holdings_count"),
                "report_periods": item.get("report_periods", []),
                "oldest_filing_date": item.get("oldest_filing_date"),
                "status": item.get("status"),
            }
        print(f"[정보] 기업 재무품질 기준 통과 {usable_count}개 ETF 로드")
        return smart_map
    except Exception as e:
        print(f"[경고] dart_smart_scores.json 로드 실패, 재무품질 미반영 후 가용 지표 재가중: {e}")
        return {}


def score_momentum(ohlcv):
    closes = ohlcv["종가"].dropna()
    if len(closes) < 21:
        return None, 0
    ret_20d = (closes.iloc[-1] / closes.iloc[-21] - 1) * 100
    score = max(0, min(100, (ret_20d + 10) * 5))
    return round(ret_20d, 2), round(score)


def _period_metadata(history, column, observations):
    """Describe the exact valid observations used by a rolling market metric."""
    if history is None or history.empty or column not in history:
        return None
    values = pd.to_numeric(history[column], errors="coerce").dropna()
    if len(values) < observations:
        return None
    sample = values.tail(observations)
    return {
        "start": _normalize_market_source_date(sample.index[0]),
        "end": _normalize_market_source_date(sample.index[-1]),
        "observations": int(len(sample)),
    }


def _fund_flow_period_metadata(history, window=20):
    """Return the actual source-date span for the 20 valid daily AUM/NAV flows."""
    if history is None or history.empty or not {"NAV", "순자산총액"}.issubset(history.columns):
        return None
    nav = pd.to_numeric(history["NAV"], errors="coerce")
    aum = pd.to_numeric(history["순자산총액"], errors="coerce")
    flows = (aum - aum.shift(1) * nav.div(nav.shift(1))).dropna().tail(window)
    if len(flows) < window:
        return None
    first_position = history.index.get_loc(flows.index[0])
    if isinstance(first_position, slice) or first_position == 0:
        return None
    return {
        "start": _normalize_market_source_date(history.index[first_position - 1]),
        "end": _normalize_market_source_date(flows.index[-1]),
        "observations": int(len(flows)),
        "window": window,
    }


def score_52w_band(ohlcv):
    closes = ohlcv["종가"].dropna().tail(252)
    # 52주 이력이 충분하지 않으면 상장이후 구간을 52주 지표로 오인하지 않는다.
    if len(closes) < 252:
        return None, 0
    high52, low52 = closes.max(), closes.min()
    last = closes.iloc[-1]
    if high52 == low52:
        return 50.0, 50
    position = (last - low52) / (high52 - low52) * 100
    score = max(0, min(100, 100 - abs(position - 60) * 1.5))
    return round(position, 1), round(score)


def score_60d_trend(ohlcv):
    """52주 이력이 짧은 ETF의 보조 추세지표. 최소 60거래일을 요구한다."""
    closes = ohlcv["종가"].dropna()
    if len(closes) < 61:
        return None, None
    ret_60d = (closes.iloc[-1] / closes.iloc[-61] - 1) * 100
    # -20%를 0점, +20%를 100점으로 선형 변환하고 범위를 제한한다.
    score = max(0, min(100, (ret_60d + 20) * 2.5))
    return round(ret_60d, 2), round(score)


def evaluate_volume(ohlcv):
    vol = ohlcv["거래량"].dropna()
    if len(vol) < 20:
        return "데이터부족"
    recent5 = vol.tail(5).mean()
    baseline = vol.tail(60).mean() if len(vol) >= 60 else vol.mean()
    if baseline == 0:
        return "데이터부족"
    ratio = recent5 / baseline
    if ratio >= 1.5:
        return "높음"
    if ratio >= 0.8:
        return "양호"
    return "부족"


def calculate_fund_flow(ohlcv, window=20):
    """NAV 수익률을 제거한 AUM 변화로 ETF 설정/환매 순유입을 추정한다.

    net_flow_t = AUM_t - AUM_(t-1) * NAV_t / NAV_(t-1)
    투자자 유형별 순매매가 아니라 ETF 전체의 추정 순설정/순환매다.
    """
    if ohlcv is None or ohlcv.empty or not {"NAV", "순자산총액"}.issubset(ohlcv.columns):
        return None, None
    nav = pd.to_numeric(ohlcv["NAV"], errors="coerce")
    aum = pd.to_numeric(ohlcv["순자산총액"], errors="coerce")
    # F102: 0 이하 NAV·순자산총액은 값 없음으로 본다(12-18 순자산 0이 순설정 약 -100%로 계산된 사례)
    nav = nav.where(nav > 0)
    aum = aum.where(aum > 0)
    daily_flow = aum - aum.shift(1) * nav.div(nav.shift(1))
    flows = daily_flow.dropna().tail(window)
    base_aum = aum.dropna().tail(window).mean()
    if len(flows) < window or not base_aum or pd.isna(base_aum):
        return None, None
    net_flow = float(flows.sum())
    flow_pct = net_flow / float(base_aum) * 100
    return round(net_flow / 1e8, 2), round(flow_pct, 4)


def rank_fund_flows(flow_pct_map):
    """전체 투자대상 ETF 내 20일 순설정률의 상대 순위를 점수화한다."""
    if not flow_pct_map:
        return {}
    series = pd.Series(flow_pct_map, dtype=float)
    percentile = series.rank(pct=True, method="average") * 100
    scores = {}
    for ticker, value in series.items():
        raw_score = round(float(percentile.loc[ticker]))
        if value > 0:
            scores[ticker] = max(51, raw_score)
        elif value < 0:
            scores[ticker] = min(49, raw_score)
        else:
            scores[ticker] = 50
    return scores


def to_stars(adjusted_score):
    if adjusted_score >= 80:
        return 5
    if adjusted_score >= 65:
        return 4
    if adjusted_score >= 50:
        return 3
    if adjusted_score >= 35:
        return 2
    return 1


DECISION_TIERS = ["제외권장", "관망", "관심종목", "매수후보"]


def get_decision(adjusted_score, confidence_label):
    if adjusted_score >= 75:
        tier_idx = 3
    elif adjusted_score >= 60:
        tier_idx = 2
    elif adjusted_score >= 45:
        tier_idx = 1
    else:
        tier_idx = 0

    if confidence_label == "낮음" and tier_idx > 0:
        tier_idx -= 1

    return DECISION_TIERS[tier_idx]


def describe_band_zone(band_raw):
    """52주 밴드 위치(0~100)를 쉬운 한국어 구간명으로 바꾼다."""
    if band_raw is None:
        return None
    try:
        val = float(band_raw)
    except (TypeError, ValueError):
        return None
    if val <= 10:
        return "바닥 근처"
    if val <= 30:
        return "낮은 편"
    if val < 70:
        return "중간대"
    if val < 90:
        return "높은 편"
    return "최고가 근처"


def format_buy_candidate_notification(item, as_of_date=None):
    """매수후보 푸시 알림을 이모지 없는 쉬운 말투로 구성한다."""
    item = item or {}
    name = str(item.get("name") or item.get("ticker") or "ETF")
    score = item.get("adjusted_score")
    if isinstance(score, (int, float)):
        score_txt = f"{int(round(float(score)))}점"
    else:
        score_txt = "점수 확인 필요"
    title = f"[매수후보 발견] {name} ({score_txt})"

    lines = []
    reason = str(item.get("reason") or "").strip()
    if reason:
        lines.append(f"추천 이유: {reason}")

    metrics = []
    mom = item.get("mom_raw")
    if isinstance(mom, (int, float)):
        metrics.append(f"최근 1개월 {mom:+.1f}%")
    zone = describe_band_zone(item.get("band_raw"))
    if zone:
        metrics.append(f"1년 가격대 {zone}")
    prem = item.get("premium_discount_pct")
    if isinstance(prem, (int, float)):
        metrics.append(f"실제가치 대비 {prem:+.2f}%")
    if metrics:
        lines.append(" | ".join(metrics))

    tail = []
    ref_date = as_of_date or item.get("observation_date")
    if ref_date:
        tail.append(f"기준일 {ref_date}")
    tail.append("눌러서 상세 보기")
    lines.append(" | ".join(tail))

    return title, "\n".join(lines)


W14_MODEL_VERSION = "CAND_COMP_A/1"
W14_WEIGHTS = {
    "msci_risk_adj_momentum": 0.50,
    "tsmom_trend": 0.30,
    "lowvol_drawdown": 0.20,
}
W14_MIN_COVERAGE_PCT = 65
W14_VOL_FLOOR_PCT = 5.0
W14_MIN_AUM_EOK = 100.0
W14_MIN_AVG_TRADING_VALUE_EOK = 1.0
W14_MIN_HISTORY_DAYS = 60
W14_MAX_ABS_PREMIUM_PCT = 2.0


def _positive_numeric_series(ohlcv, column):
    if ohlcv is None or ohlcv.empty or column not in ohlcv.columns:
        return pd.Series(dtype=float)
    s = pd.to_numeric(ohlcv[column], errors="coerce")
    return s.where(s > 0).dropna()


def calculate_annualized_volatility(ohlcv, window=60, min_floor_pct=W14_VOL_FLOOR_PCT):
    """60거래일 일간 수익률 기반 연환산 변동성(%)과 하한(5%) 적용 값을 반환한다."""
    closes = _positive_numeric_series(ohlcv, "종가")
    if len(closes) < window + 1:
        return None, None
    rets = closes.tail(window + 1).pct_change().dropna()
    if len(rets) < window:
        return None, None
    std_daily = float(rets.std(ddof=1))
    if pd.isna(std_daily):
        return None, None
    ann_vol = std_daily * (252 ** 0.5) * 100.0
    floored = max(ann_vol, float(min_floor_pct))
    return round(ann_vol, 2), round(floored, 2)


def calculate_drawdown_metrics(ohlcv, window_long=252, window_short=60):
    """60거래일/252거래일 고점대비 낙폭(%)과 252거래일 최대낙폭(MDD, %)을 반환한다."""
    closes = _positive_numeric_series(ohlcv, "종가")
    out = {
        "drawdown_60d_pct": None,
        "drawdown_252d_pct": None,
        "mdd_252d_pct": None,
    }
    if len(closes) >= window_short:
        w60 = closes.tail(window_short)
        peak60 = float(w60.max())
        if peak60 > 0:
            out["drawdown_60d_pct"] = round((float(w60.iloc[-1]) / peak60 - 1.0) * 100.0, 2)
    if len(closes) >= window_long:
        w252 = closes.tail(window_long)
        peak252 = float(w252.max())
        if peak252 > 0:
            out["drawdown_252d_pct"] = round((float(w252.iloc[-1]) / peak252 - 1.0) * 100.0, 2)
        running_peak = w252.cummax()
        dd_series = (w252 / running_peak - 1.0) * 100.0
        out["mdd_252d_pct"] = round(float(dd_series.min()), 2)
    return out


def calculate_w14_raw_features(ohlcv):
    """W14(CAND_COMP_A) 계산용 개별 ETF 원시 지표를 산출한다."""
    closes = _positive_numeric_series(ohlcv, "종가")
    ann_vol, floored_vol = calculate_annualized_volatility(ohlcv)
    dd = calculate_drawdown_metrics(ohlcv)

    ret_3m = None
    ret_6_1 = None
    ret_12_1 = None
    ret_120d = None
    tsmom_basis = None

    if len(closes) >= 61:
        ret_3m = round((float(closes.iloc[-1]) / float(closes.iloc[-61]) - 1.0) * 100.0, 2)
    if len(closes) >= 121:
        ret_120d = round((float(closes.iloc[-1]) / float(closes.iloc[-121]) - 1.0) * 100.0, 2)
        tsmom_basis = "120d"
    elif len(closes) >= 61:
        ret_120d = ret_3m
        tsmom_basis = "60d_fallback"
    if len(closes) >= 126:
        ret_6_1 = round((float(closes.iloc[-22]) / float(closes.iloc[-126]) - 1.0) * 100.0, 2)
    if len(closes) >= 252:
        base_idx = -253 if len(closes) >= 253 else -252
        ret_12_1 = round((float(closes.iloc[-22]) / float(closes.iloc[base_idx]) - 1.0) * 100.0, 2)

    m12_1_ra = round(ret_12_1 / floored_vol, 4) if (ret_12_1 is not None and floored_vol) else None
    m6_1_ra = round(ret_6_1 / floored_vol, 4) if (ret_6_1 is not None and floored_vol) else None
    m3_ra = round(ret_3m / floored_vol, 4) if (ret_3m is not None and floored_vol) else None
    tsmom_ra = round(ret_120d / floored_vol, 4) if (ret_120d is not None and floored_vol) else None

    # 안정성 원시값: 변동성이 낮고 낙폭이 얕을수록 높음 (부호 반전)
    stability_dd = dd["mdd_252d_pct"] if dd["mdd_252d_pct"] is not None else dd["drawdown_60d_pct"]
    lowvol_dd_raw = None
    if ann_vol is not None and stability_dd is not None:
        lowvol_dd_raw = round(-(ann_vol + abs(stability_dd)), 4)
    elif ann_vol is not None:
        lowvol_dd_raw = round(-ann_vol, 4)

    return {
        "ann_volatility_60d_pct": ann_vol,
        "vol_floored_60d_pct": floored_vol,
        "drawdown_60d_pct": dd["drawdown_60d_pct"],
        "drawdown_252d_pct": dd["drawdown_252d_pct"],
        "mdd_252d_pct": dd["mdd_252d_pct"],
        "ret_3m_pct": ret_3m,
        "ret_6_1_pct": ret_6_1,
        "ret_12_1_pct": ret_12_1,
        "ret_120d_pct": ret_120d,
        "tsmom_basis": tsmom_basis,
        "m12_1_ra": m12_1_ra,
        "m6_1_ra": m6_1_ra,
        "m3_ra": m3_ra,
        "tsmom_ra": tsmom_ra,
        "lowvol_dd_raw": lowvol_dd_raw,
    }


def _zscore_to_100(raw_map):
    """횡단면 ±3.0 winsorized z-score를 0~100 점수로 변환한다."""
    valid = {k: float(v) for k, v in raw_map.items() if v is not None and not pd.isna(v)}
    if not valid:
        return {}
    if len(valid) == 1:
        return {k: 50 for k in valid}
    vals = list(valid.values())
    mean = sum(vals) / len(vals)
    var = sum((x - mean) ** 2 for x in vals) / len(vals)
    std = var ** 0.5
    if std <= 1e-12:
        return {k: 50 for k in valid}
    scores = {}
    for k, v in valid.items():
        z = max(-3.0, min(3.0, (v - mean) / std))
        scores[k] = round(max(0.0, min(100.0, 50.0 + z * (50.0 / 3.0))))
    return scores


def rank_w14_cross_sectional_scores(raw_feature_map):
    """전체 ETF 원시 지표를 횡단면 정규화해 CAND_COMP_A 종합 점수(0~100)를 산출한다."""
    s_m12 = _zscore_to_100({t: f.get("m12_1_ra") for t, f in raw_feature_map.items()})
    s_m6 = _zscore_to_100({t: f.get("m6_1_ra") for t, f in raw_feature_map.items()})
    s_m3 = _zscore_to_100({t: f.get("m3_ra") for t, f in raw_feature_map.items()})
    s_tsmom = _zscore_to_100({t: f.get("tsmom_ra") for t, f in raw_feature_map.items()})
    s_stab = _zscore_to_100({t: f.get("lowvol_dd_raw") for t, f in raw_feature_map.items()})

    ranked = {}
    for ticker in raw_feature_map:
        msci_parts = [v for v in (s_m12.get(ticker), s_m6.get(ticker), s_m3.get(ticker)) if v is not None]
        msci_score = round(sum(msci_parts) / len(msci_parts)) if msci_parts else None
        tsmom_score = s_tsmom.get(ticker)
        stab_score = s_stab.get(ticker)

        comp_map = {
            "msci_risk_adj_momentum": msci_score,
            "tsmom_trend": tsmom_score,
            "lowvol_drawdown": stab_score,
        }
        avail = {k: v for k, v in comp_map.items() if v is not None}
        avail_w = sum(W14_WEIGHTS[k] for k in avail)
        coverage_pct = round(avail_w * 100)
        if avail_w > 0 and coverage_pct >= W14_MIN_COVERAGE_PCT:
            w14_score = round(sum(avail[k] * W14_WEIGHTS[k] for k in avail) / avail_w)
        else:
            w14_score = None

        ranked[ticker] = {
            "w14_opportunity_score": w14_score,
            "w14_coverage_pct": coverage_pct,
            "w14_msci_momentum_score": msci_score,
            "w14_m12_1_score": s_m12.get(ticker),
            "w14_m6_1_score": s_m6.get(ticker),
            "w14_m3_score": s_m3.get(ticker),
            "w14_tsmom_score": tsmom_score,
            "w14_stability_score": stab_score,
        }
    return ranked


def evaluate_investability_filter(ohlcv, premium_discount_pct=None):
    """W14 사전 등록 DC 투자 가능성 필터(AUM·거래대금·거래이력·괴리율)를 점검한다."""
    closes = _positive_numeric_series(ohlcv, "종가")
    history_days = int(len(closes))

    aum_eok = None
    aum_series = _positive_numeric_series(ohlcv, "순자산총액")
    if not aum_series.empty:
        aum_eok = round(float(aum_series.iloc[-1]) / 1e8, 2)

    avg_tv_eok = None
    if ohlcv is not None and not ohlcv.empty:
        if "거래대금" in ohlcv.columns:
            tv = pd.to_numeric(ohlcv["거래대금"], errors="coerce").dropna().tail(20)
            if not tv.empty:
                avg_tv_eok = round(float(tv.mean()) / 1e8, 2)
        elif {"종가", "거래량"}.issubset(ohlcv.columns):
            c_num = pd.to_numeric(ohlcv["종가"], errors="coerce")
            v_num = pd.to_numeric(ohlcv["거래량"], errors="coerce")
            tv = (c_num * v_num).dropna().tail(20)
            if not tv.empty:
                avg_tv_eok = round(float(tv.mean()) / 1e8, 2)

    abs_prem = None
    if isinstance(premium_discount_pct, (int, float)) and not isinstance(premium_discount_pct, bool):
        abs_prem = round(abs(float(premium_discount_pct)), 2)

    failed = []
    if aum_eok is None or aum_eok < W14_MIN_AUM_EOK:
        detail = f"순자산 {aum_eok:.1f}억" if aum_eok is not None else "순자산 자료 없음"
        failed.append(f"규모 부족({detail}, 기준 {int(W14_MIN_AUM_EOK)}억 이상)")
    if avg_tv_eok is None or avg_tv_eok < W14_MIN_AVG_TRADING_VALUE_EOK:
        detail = f"20일 평균 거래대금 {avg_tv_eok:.2f}억" if avg_tv_eok is not None else "거래대금 자료 없음"
        failed.append(f"유동성 부족({detail}, 기준 {W14_MIN_AVG_TRADING_VALUE_EOK:.0f}억 이상)")
    if history_days < W14_MIN_HISTORY_DAYS:
        failed.append(f"상장 이력 짧음({history_days}거래일, 기준 {W14_MIN_HISTORY_DAYS}거래일 이상)")
    if abs_prem is not None and abs_prem > W14_MAX_ABS_PREMIUM_PCT:
        failed.append(f"가격 괴리 과다({abs_prem:.2f}%, 기준 {W14_MAX_ABS_PREMIUM_PCT:.1f}% 이내)")

    return {
        "investable": len(failed) == 0,
        "investability_failed_reasons": failed,
        "aum_eok": aum_eok,
        "avg_trading_value_20d_eok": avg_tv_eok,
        "history_trading_days": history_days,
        "abs_premium_pct": abs_prem,
    }


def build_reason(mom_raw, band_raw, supply_raw, smart_score, smart_available, confidence_label):
    """ETF 자체 지표로 핵심 사유를 구성한다. 기업 점수는 이 문구에 섞지 않는다."""
    phrases = []

    if supply_raw is not None:
        if supply_raw >= 50:
            phrases.append(f"ETF 설정·환매 순유입 추정({supply_raw}억)")
        elif supply_raw <= -50:
            phrases.append(f"ETF 설정·환매 순유출 추정({supply_raw}억)")

    if mom_raw is not None:
        if mom_raw >= 5:
            phrases.append(f"최근 20일 +{mom_raw}% 상승")
        elif mom_raw <= -5:
            phrases.append(f"최근 20일 {mom_raw}% 하락")

    if band_raw is not None:
        if band_raw >= 90:
            phrases.append("1년 최고가 부근(과열 주의)")
        elif band_raw <= 10:
            phrases.append("1년 바닥 부근(추가 하락 주의)")

    if confidence_label == "낮음":
        phrases.append("신호 신뢰도 낮음(주의)")

    if not phrases:
        phrases.append("특별한 신호 없이 중립적")

    return ", ".join(phrases[:3])


def main():
    judgment_target_date = _normalize_market_source_date(os.environ.get("JARVIS_JUDGMENT_TARGET_DATE"))
    confidence_map = load_backtest_confidence()
    smart_score_map = load_smart_scores()
    universe = load_universe()
    try:
        with open("data/dc_etf_universe.json", "r", encoding="utf-8") as f:
            universe_meta = json.load(f)
    except Exception:
        universe_meta = {}

    if not universe:
        # 분석 유니버스가 준비되지 않으면 과거 KRX 전체 ETF 결과를 남겨
        # 미검증 분석 유니버스를 유효한 ETF 분석목록처럼 사용하지 않는다.
        blocked_output = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "universe_status": "unconfirmed",
            "universe_scope": "market_wide_current_krx_etf_population",
            "universe_account_type": "DC",
            "universe_as_of": universe_meta.get("as_of"),
            "universe_source": universe_meta.get("source"),
            "universe_note": "Jarvis 분석 유니버스 사전분류이며 법률상 적격성 인증이나 증권사별 주문가능 보증이 아닙니다.",
            "universe_count": 0,
            "scanned_count": 0,
            "eligible_count": 0,
            "top5": [],
            "all_results": [],
            "note": "Jarvis의 간소화 ETF 분석 유니버스가 준비되지 않아 분석을 중단했습니다. 검증되지 않은 KRX 전체 ETF를 분석대상으로 사용하지 않습니다.",
        }
        atomic_write_json("data/etf_discovery.json", blocked_output)
        raise SystemExit("[중단] Jarvis ETF 분석 유니버스가 준비되지 않았습니다.")
    print(f"[디버그] 총 스캔 대상 {len(universe)}개")

    market_history, market_collection = load_etf_market_history(
        [ticker for ticker, _, _ in universe],
        lookback_days=400,
        include_collection_metadata=True,
    )
    flow_pct_map = {}
    flow_amount_map = {}
    for ticker, history in market_history.items():
        amount, flow_pct = calculate_fund_flow(history)
        if flow_pct is not None:
            flow_amount_map[ticker] = amount
            flow_pct_map[ticker] = flow_pct
    flow_score_map = rank_fund_flows(flow_pct_map)
    w14_raw_map = {}
    for ticker, history in market_history.items():
        if history is not None and not history.empty:
            w14_raw_map[ticker] = calculate_w14_raw_features(history)
    w14_score_map = rank_w14_cross_sectional_scores(w14_raw_map)
    print(f"[정보] AUM/NAV 설정·환매 추정 산출 ETF {len(flow_score_map)}개")
    results = []
    for ticker, name, origin in universe:
        try:
            ohlcv = market_history.get(ticker)
            if ohlcv is None or ohlcv.empty:
                print(f"[경고] {name}({ticker}) 시세 데이터 없음, 스킵")
                continue

            mom_raw, mom_score = score_momentum(ohlcv)
            band_raw, band_score = score_52w_band(ohlcv)
            mom60_raw, mom60_score = score_60d_trend(ohlcv)
            momentum_period = _period_metadata(ohlcv, "종가", 21) if mom_raw is not None else None
            band_period = _period_metadata(ohlcv, "종가", 252) if band_raw is not None else None
            trend_60d_period = _period_metadata(ohlcv, "종가", 61) if mom60_raw is not None else None
            # 252거래일 미만 ETF는 60거래일 추세를 같은 15% 추세 가중치의 대체 지표로 사용한다.
            trend_score = band_score if band_raw is not None else mom60_score
            trend_available = band_raw is not None or mom60_raw is not None
            trend_basis = "52주 고저점 위치" if band_raw is not None else ("60거래일 추세 대체" if mom60_raw is not None else None)
            supply_raw = flow_amount_map.get(ticker)
            supply_score = flow_score_map.get(ticker)
            flow_pct_20d = flow_pct_map.get(ticker)
            flow_period = _fund_flow_period_metadata(ohlcv) if flow_pct_20d is not None else None
            leading_actor = (
                "ETF 순설정 추정" if flow_pct_20d is not None and flow_pct_20d > 0
                else ("ETF 순환매 추정" if flow_pct_20d is not None and flow_pct_20d < 0 else "중립/자료부족")
            )
            volume_label = evaluate_volume(ohlcv)
            market_values = _latest_market_value_metadata(
                ohlcv, judgment_target_date
            )
            nav = market_values["nav"]
            last_price = market_values["close"]
            premium_discount_pct = market_values["premium_discount_pct"]
            w14_raw = w14_raw_map.get(ticker, {})
            w14_scores = w14_score_map.get(ticker, {})
            investability = evaluate_investability_filter(ohlcv, premium_discount_pct=premium_discount_pct)

            smart_entry = smart_score_map.get(ticker, {})
            smart_score = smart_entry.get("smart_score")
            smart_available = bool(smart_entry.get("usable"))

            # ETF 자체 지표만 점수화한다. DART 구성 기업 분석은 별도 보조 근거로 보존한다.
            base_metrics = {
                "momentum": (mom_score, 0.40, mom_raw is not None),
                "band_52w": (trend_score, 0.20, trend_available),
                "etf_flow_estimate": (supply_score, 0.40, supply_raw is not None and supply_score is not None),
            }
            available_metrics = {k: v for k, v in base_metrics.items() if v[2] and v[0] is not None}
            available_weight = sum(v[1] for v in available_metrics.values())
            total_score = (round(sum(v[0] * v[1] for v in available_metrics.values()) / available_weight)
                           if available_weight else 0)
            coverage_pct = round(available_weight * 100)

            confidence = confidence_map.get(
                ticker,
                {"label": "검증전", "backtest_win_rate_pct": None, "backtest_sample_count": 0},
            )
            multiplier = CONFIDENCE_MULTIPLIER.get(confidence["label"], 0.85)
            adjusted_score = round(total_score * multiplier)
            stars = to_stars(adjusted_score)

            decision = (
                get_decision(adjusted_score, confidence["label"])
                if coverage_pct >= 65 else "판단보류"
            )
            reason = build_reason(
                mom_raw, band_raw, supply_raw, smart_score, smart_available, confidence["label"]
            )
            if coverage_pct < 65:
                reason += f", 판단 데이터 커버리지 부족({coverage_pct}%)"

            results.append(
                {
                    "ticker": ticker,
                    "name": name,
                    "origin": origin,
                    "decision": decision,
                    "reason": reason,
                    "adjusted_score": adjusted_score,
                    "coverage_pct": coverage_pct,
                    "stars": stars,
                    "total_score": total_score,
                    "confidence_multiplier": multiplier,
                    "backtest_confidence": confidence,
                    "leading_actor": leading_actor,
                    "volume_evaluation": volume_label,
                    "components": {
                        "momentum_20d_pct": mom_raw,
                        "momentum_score": mom_score,
                        "momentum_20d_period": momentum_period,
                        "band_position_pct": band_raw,
                        "band_score": band_score,
                        "band_252d_period": band_period,
                        "momentum_60d_pct": mom60_raw,
                        "momentum_60d_score": mom60_score,
                        "momentum_60d_period": trend_60d_period,
                        "trend_metric_basis": trend_basis,
                        "supply_net_eok": supply_raw,
                        "fund_flow_net_eok": supply_raw,
                        "supply_score": supply_score,
                        "supply_data_collected": supply_raw is not None,
                        "fund_flow_method": "AUM/NAV adjusted net creation-redemption estimate",
                        "fund_flow_pct_20d": flow_pct_20d,
                        "fund_flow_score": supply_score,
                        "fund_flow_period": flow_period,
                        "close": last_price,
                        "nav": nav,
                        "close_as_of": market_values["close_as_of"],
                        "nav_as_of": market_values["nav_as_of"],
                        "observation_date": market_values["observation_date"],
                        "judgment_target_date": market_values["judgment_target_date"],
                        "market_data_freshness_status": market_values["market_data_freshness_status"],
                        "premium_discount_status": market_values["premium_discount_status"],
                        "premium_discount_pct": premium_discount_pct,
                        "smart_score": smart_score,
                        "smart_score_available": smart_available,
                        "dart_coverage_pct": smart_entry.get("coverage_pct"),
                        "dart_freshness_coverage_pct": smart_entry.get("freshness_coverage_pct"),
                        "dart_scored_holdings_count": smart_entry.get("scored_holdings_count"),
                        "dart_report_periods": smart_entry.get("report_periods", []),
                        "dart_oldest_filing_date": smart_entry.get("oldest_filing_date"),
                        "dart_analysis_status": smart_entry.get("status") or ("정상" if smart_available else "자료 미확보/커버리지 부족"),
                        "dart_scoring_model": "financial_quality_v3_all_holdings_multi_market" if smart_available else None,
                        "w14_model_version": W14_MODEL_VERSION,
                        "w14_opportunity_score": w14_scores.get("w14_opportunity_score"),
                        "w14_coverage_pct": w14_scores.get("w14_coverage_pct"),
                        "w14_msci_momentum_score": w14_scores.get("w14_msci_momentum_score"),
                        "w14_m12_1_score": w14_scores.get("w14_m12_1_score"),
                        "w14_m6_1_score": w14_scores.get("w14_m6_1_score"),
                        "w14_m3_score": w14_scores.get("w14_m3_score"),
                        "w14_tsmom_score": w14_scores.get("w14_tsmom_score"),
                        "w14_stability_score": w14_scores.get("w14_stability_score"),
                        "ann_volatility_60d_pct": w14_raw.get("ann_volatility_60d_pct"),
                        "drawdown_60d_pct": w14_raw.get("drawdown_60d_pct"),
                        "drawdown_252d_pct": w14_raw.get("drawdown_252d_pct"),
                        "mdd_252d_pct": w14_raw.get("mdd_252d_pct"),
                        "ret_12_1_pct": w14_raw.get("ret_12_1_pct"),
                        "ret_6_1_pct": w14_raw.get("ret_6_1_pct"),
                        "ret_3m_pct": w14_raw.get("ret_3m_pct"),
                        "ret_120d_pct": w14_raw.get("ret_120d_pct"),
                        "tsmom_basis": w14_raw.get("tsmom_basis"),
                        "aum_eok": investability["aum_eok"],
                        "avg_trading_value_20d_eok": investability["avg_trading_value_20d_eok"],
                        "history_trading_days": investability["history_trading_days"],
                        "investable": investability["investable"],
                        "investability_failed_reasons": investability["investability_failed_reasons"],
                    },
                }
            )
            print(f"[디버그] {name}({ticker}) [{decision}] {reason} (조정점수 {adjusted_score})")

        except Exception as e:
            print(f"[경고] {name}({ticker}) 처리 중 오류 발생, 스킵: {e}")
            continue

    if not results:
        raise SystemExit("[중단] ETF 발굴 결과가 0개입니다. 기존 발굴 파일은 보존합니다.")

    results.sort(key=lambda x: (bool((x.get("components") or {}).get("investable", True)), x.get("coverage_pct", 0) >= 65, x["adjusted_score"]), reverse=True)
    top5 = results[:5]

    market_dates = sorted({
        pd.Timestamp(history.index[-1]).date().isoformat()
        for history in market_history.values()
        if history is not None and not history.empty
    })
    market_data_as_of = market_dates[-1] if market_dates else None
    latest_date_ticker_count = sum(
        1 for history in market_history.values()
        if history is not None and not history.empty
        and pd.Timestamp(history.index[-1]).date().isoformat() == market_data_as_of
    )

    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "universe_status": "simplified_screen_ready",
        "universe_scope": "market_wide_current_krx_etf_population",
        "universe_account_type": "DC",
        "universe_as_of": universe_meta.get("as_of"),
        "universe_source": universe_meta.get("source"),
        "universe_note": "Jarvis 분석 유니버스 사전분류이며 법률상 적격성 인증이나 증권사별 주문가능 보증이 아닙니다.",
        "universe_count": len(universe),
        "market_data_as_of": market_data_as_of,
        "judgment_target_date": judgment_target_date,
        "judgment_target_date_source": "daily_data_pipeline.target_market_date" if judgment_target_date else None,
        "market_data_source": describe_active_etf_market_source(),
        "source_as_of": market_collection.get("source_as_of"),
        "fetched_at": market_collection.get("fetched_at"),
        "market_data_total_ticker_count": market_collection.get("total_ticker_count"),
        "market_data_valid_close_ticker_count": market_collection.get("valid_close_ticker_count"),
        "market_data_valid_nav_ticker_count": market_collection.get("valid_nav_ticker_count"),
        "market_data_source_date_status": market_collection.get("source_date_status"),
        "market_data_close_status": market_collection.get("close_status"),
        "market_data_nav_status": market_collection.get("nav_status"),
        "market_data_pending_dates": market_collection.get("rejected_dates", []),
        "market_data_latest_date_ticker_count": latest_date_ticker_count,
        "market_data_universe_count": len(universe),
        "market_data_latest_date_coverage_pct": round(latest_date_ticker_count / len(universe) * 100, 1) if universe else 0,
        "scanned_count": len(results),
        "eligible_count": sum(1 for item in results if item.get("coverage_pct", 0) >= 65),
        "minimum_decision_coverage_pct": 65,
        "flow_collection_scope": "전체 ETF 일별 순자산총액과 NAV로 설정/환매 추정; 투자자 유형별 순매매와는 별도 지표",
        "fund_flow_method": "20일 순설정 추정액 = Σ[AUM_t - AUM_(t-1) × NAV_t / NAV_(t-1)]; 점수는 전체 ETF 순설정률 백분위",
        "ranking_basis": "ETF 자체 모멘텀·추세·AUM/NAV 설정·환매 추정치의 가용 지표만 원가중치 재정규화",
        "w14_model_version": W14_MODEL_VERSION,
        "w14_weights": W14_WEIGHTS,
        "weights": {
            "base": {"momentum": 0.40, "band_52w": 0.20, "etf_flow_estimate": 0.40},
            "missing_metric_policy": "ETF 자체 가용 지표만 원가중치 재정규화",
        },
        "dart_is_supporting_evidence_only": True,
        "market_risk_is_not_used_for_etf_opportunity_score": True,
        "fund_flow_is_investor_net_buy": False,
        "note": "판단(decision)은 매수후보/관심종목/관망/제외권장 4단계. 신뢰도 낮음이면 한 단계 강등.",
        "top5": top5,
        "all_results": results,
    }

    # W11 B'(315차): Daily가 같은 날 다시 실행돼도 같은 매수후보 알림을 반복하지 않는다.
    # 직전 data/etf_discovery.json의 notification_log가 오늘(KST) 날짜면 그때 알린 종목명은 빼고 보낸다.
    today_kst = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    try:
        with open("data/etf_discovery.json", "r", encoding="utf-8") as f:
            prev_log = json.load(f).get("notification_log") or {}
        already = set(prev_log.get("names") or []) if prev_log.get("kst_date") == today_kst else set()
    except Exception:
        already = set()
    buy_candidates = [r for r in top5 if r.get("decision") == "매수후보"]  # 중복 제외 전
    to_notify = [r for r in buy_candidates if str(r.get("name")) not in already]
    output["notification_log"] = {
        "kst_date": today_kst,
        "names": sorted(already | {str(r.get("name")) for r in to_notify}),
        "rule": "같은 KST 날짜에 같은 종목명 매수후보 알림은 1회 (W11 B', 315차)",
    }

    atomic_write_json("data/etf_discovery.json", output)

    print(json.dumps(top5, ensure_ascii=False, indent=2))

    # 알림 발송: top5 중 "매수후보" 등급이 있으면 종목별로 개별 발송
    print(f"[알림] 매수후보 {len(buy_candidates)}개 | 오늘(KST {today_kst}) 이미 알린 {len(buy_candidates) - len(to_notify)}개 제외 | 발송 대상 {len(to_notify)}개")
    for r in to_notify:
        ntitle, nbody = format_buy_candidate_notification(
            r, as_of_date=market_data_as_of or today_kst
        )
        send_notification(
            title=ntitle,
            body=nbody,
            url="https://kkandelo-arch.github.io/jarvis/",
        )


if __name__ == "__main__":
    main()
