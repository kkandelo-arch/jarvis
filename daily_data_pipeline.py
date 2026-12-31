"""Run the daily investment-data refresh in one ordered, freshness-checked job.

The pipeline publishes analysis outputs only when the official KRX ETF daily
market date has been collected by the full-universe history collector.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PIPELINE_VERSION = "1.7"
DATA = Path("data")
STATUS_PATH = DATA / "daily_data_pipeline.json"
DISCOVERY_PATH = DATA / "etf_discovery.json"
MASTER_PATH = DATA / "etf_master_list.json"
MAX_DISCOVERY_ATTEMPTS = 3
DISCOVERY_RETRY_SECONDS = 180


def _now():
    return datetime.now(timezone.utc).isoformat()


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _save_status(status):
    DATA.mkdir(exist_ok=True)
    temp = STATUS_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(STATUS_PATH)


HEALTH_INFO_STATUSES = ("유니버스 미확정", "분석 유니버스 확인 필요")


def _health_stale_files(health):
    """조치가 필요한 최신성 미충족 파일만 (W9, B8). "정상"으로 시작하는 상태와 유니버스 안내 상태는 경고하지 않는다."""
    return [
        item.get("file") for item in health.get("checks", [])
        if not str(item.get("status") or "").startswith("정상")
        and item.get("status") not in HEALTH_INFO_STATUSES
    ]


def _health_holiday_warning(health):
    if health.get("holiday_list_warning"):
        return f"KRX 휴장일 목록이 {health.get('holiday_list_until')}까지만 있습니다. system_health.py KRX_HOLIDAYS에 다음 휴장일을 추가하세요"
    return None


def _krx_login_preflight(status):
    """Check KRX login once per Daily run.

    If it fails (e.g. KRX member data destroyed from 2026-12-25), drop KRX_ID/KRX_PW from
    this process environment so child steps (pykrx import, PDF refresh, health check) do not
    retry a failing login on every import and request.
    """
    availability = status.setdefault("source_availability", {})
    if not (os.environ.get("KRX_ID") and os.environ.get("KRX_PW")):
        availability["krx_login"] = "no_credentials"
        return "anonymous"
    try:
        from krx_web_session import create_krx_authenticated_session

        create_krx_authenticated_session(timeout=20)
    except Exception as exc:
        os.environ.pop("KRX_ID", None)
        os.environ.pop("KRX_PW", None)
        availability["krx_login"] = "failed_anonymous_fallback"
        status.setdefault("warnings", []).append(
            f"KRX 로그인 실패 - 이후 단계는 비로그인으로 진행: {type(exc).__name__}: {str(exc)[:200]}"
        )
        _save_status(status)
        return "anonymous"
    availability["krx_login"] = "authenticated"
    return "authenticated"


def _run_step(name, script, status, env_overrides=None):
    print(f"\n========== {name} ==========", flush=True)
    status["current_step"] = name
    status["updated_at"] = _now()
    _save_status(status)
    child_env = None
    if env_overrides:
        child_env = os.environ.copy()
        child_env.update(env_overrides)
    subprocess.run([sys.executable, script], check=True, env=child_env)
    status["completed_steps"].append(name)
    status["updated_at"] = _now()
    _save_status(status)


def source_availability(env=None):
    """Report optional data-source availability without making it a core ETF gate."""
    env = os.environ if env is None else env
    return {
        "krx_etf_daily": "configured_unverified" if env.get("KRX_OPEN_API_KEY") else "missing_api_key",
        "krx_etf_listing_master": "scheduled_unverified",
        "krx_etf_product_details": "scheduled_unverified",
        "dc_etf_pre_screen": "scheduled_unverified",
        "dart_fundamentals_and_disclosures": "enabled" if env.get("DART_API_KEY") else "skipped_no_key",
        "issuer_holdings_pdf": "enabled" if env.get("KRX_ID") and env.get("KRX_PW") else "anonymous_attempt",
        "fred_macro": "enabled" if env.get("FRED_API_KEY") else "fallback_or_partial",
    }



def is_analysis_universe_ready(payload, expected_master_as_of=None):
    """Accept only the current simplified Jarvis ETF analysis-universe snapshot."""
    return (
        isinstance(payload, dict)
        and payload.get("status") == "simplified_screen_ready"
        and payload.get("scope") == "market_wide_current_krx_etf_population"
        and payload.get("account_type") == "DC"
        and bool(expected_master_as_of)
        and (payload.get("audit") or {}).get("krx_master_as_of") == expected_master_as_of
    )



def _normalize_date(value):
    raw = str(value or "").strip()
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
    return raw[:10] if raw else None


def verified_daily_target_date(master):
    """Accept a target date only when the collector records its verified row date."""
    if not isinstance(master, dict) or master.get("date_verification_status") != "verified":
        return None
    target_date = _normalize_date(master.get("date_used"))
    response_date = _normalize_date(master.get("response_source_date"))
    if not target_date or response_date != target_date:
        return None
    try:
        datetime.strptime(target_date, "%Y-%m-%d")
    except ValueError:
        return None
    return target_date



def validate_listing_master_snapshot(payload):
    """Fail closed unless the saved KRX master proves row and identifier integrity."""
    if not isinstance(payload, dict):
        raise RuntimeError("KRX ETF master snapshot is not an object")
    records = payload.get("etfs")
    count = payload.get("count")
    validation = payload.get("validation") or {}
    if not isinstance(records, list) or not records or count != len(records):
        raise RuntimeError("KRX ETF master snapshot count does not match its records")
    if (
        validation.get("all_rows_valid") is not True
        or payload.get("raw_row_count") != count
        or validation.get("unique_ticker_count") != count
        or validation.get("unique_isin_count") != count
        or validation.get("duplicate_rows_dropped") != 0
    ):
        raise RuntimeError("KRX ETF master snapshot failed full-row / unique-identifier validation")
    return validation


def compare_listing_masters(basic_info, finder_info):
    """Compare current ETF ticker populations from two independent KRX screens."""
    def codes(payload):
        return {
            str(row.get("ticker") or "").strip().upper()
            for row in payload.get("etfs", [])
            if isinstance(row, dict) and str(row.get("ticker") or "").strip()
        }

    basic_codes = codes(basic_info)
    finder_codes = codes(finder_info)
    if not basic_codes or not finder_codes:
        raise RuntimeError("Cannot compare empty KRX ETF listing populations")
    only_basic = sorted(basic_codes - finder_codes)
    only_finder = sorted(finder_codes - basic_codes)
    return {
        "status": "matched" if not only_basic and not only_finder else "mismatch",
        "basic_info_count": len(basic_codes),
        "finder_count": len(finder_codes),
        "matched_count": len(basic_codes & finder_codes),
        "only_in_basic_info_count": len(only_basic),
        "only_in_finder_count": len(only_finder),
        "only_in_basic_info_sample": only_basic[:20],
        "only_in_finder_sample": only_finder[:20],
    }


def _extract_last_success(prev):
    if not isinstance(prev, dict):
        return None
    if prev.get("status") in {"success", "success_with_warnings"} and prev.get("completed_at"):
        return {
            "completed_at": prev.get("completed_at"),
            "target_market_date": prev.get("target_market_date"),
            "status": prev.get("status"),
            "data_dates": dict(prev.get("data_dates") or {}),
        }
    existing = prev.get("last_success")
    return dict(existing) if isinstance(existing, dict) else None


def main():
    prev_status = {}
    if Path(STATUS_PATH).exists():
        try:
            prev_status = _load(STATUS_PATH)
        except Exception:
            prev_status = {}
    status = {
        "pipeline_version": PIPELINE_VERSION,
        "timestamp": _now(),
        "updated_at": _now(),
        "status": "in_progress",
        "current_step": None,
        "completed_steps": [],
        "target_market_date": None,
        "data_dates": {},
        "warnings": [],
        "error": None,
        "source_availability": source_availability(),
        "skipped_steps": [],
        "last_success": _extract_last_success(prev_status),
    }
    _save_status(status)
    try:
        # Refresh the full current ETF basic-information population separately
        # from the daily-trading feed. Failure must not overwrite the last snapshot
        # or block the core price pipeline.
        try:
            _run_step("KRX ETF 전종목 기본정보 자동 수집", "build_krx_etf_listing_master.py", status)
            listing_master = _load("data/krx_etf_listing_master.json")
            validation = validate_listing_master_snapshot(listing_master)
            status["source_availability"]["krx_etf_listing_master"] = "retrieved"
            status["data_dates"]["krx_etf_listing_master"] = _normalize_date(listing_master.get("collected_at"))
            status["krx_etf_listing_master_count"] = listing_master.get("count")
            status["krx_etf_listing_master_validation"] = validation
            _save_status(status)
        except Exception as listing_error:
            status["source_availability"]["krx_etf_listing_master"] = "unavailable"
            status["warnings"].append(
                "KRX ETF 전종목 기본정보 자동 수집 실패: "
                f"{type(listing_error).__name__}: {str(listing_error)[:250]}"
            )
            status["skipped_steps"].append("KRX ETF 전종목 기본정보 자동 수집 (원천 조회 실패)")
            _save_status(status)
        # KRX KIND product-structure records are a separate, non-blocking
        # reference feed. The collector reuses recent verified records and
        # fetches only missing or expired products.
        if status["source_availability"].get("krx_etf_listing_master") == "retrieved":
            try:
                _run_step(
                    "KRX KIND ETF 공식 상품자료 연결",
                    "collect_krx_etf_product_details.py",
                    status,
                )
                product_details = _load("data/krx_etf_product_details.json")
                product_verified = int(product_details.get("verified_count") or 0)
                product_master_count = int(product_details.get("master_count") or 0)
                product_errors = int(product_details.get("error_count") or 0)
                status["krx_etf_product_details_count"] = product_verified
                status["krx_etf_product_details_master_count"] = product_master_count
                status["krx_etf_product_details_error_count"] = product_errors
                status["source_availability"]["krx_etf_product_details"] = (
                    "retrieved" if product_verified == product_master_count and product_errors == 0
                    else "partial"
                )
                if product_verified != product_master_count or product_errors:
                    status["warnings"].append(
                        f"KRX KIND ETF 상품자료 연결 일부 미완료: "
                        f"{product_verified}/{product_master_count}, errors={product_errors}"
                    )
                _save_status(status)
                if product_verified == product_master_count and product_errors == 0:
                    try:
                        _run_step(
                            "DC ETF 1차 적격성 검토대상 자동 분류",
                            "build_dc_etf_pre_screen.py",
                            status,
                        )
                        pre_screen = _load("data/dc_etf_pre_screen.json")
                        status["dc_etf_pre_screen_count"] = int(pre_screen.get("classified_count") or pre_screen.get("master_count") or 0)
                        status["source_availability"]["dc_etf_pre_screen"] = (
                            "retrieved" if status["dc_etf_pre_screen_count"] == product_master_count
                            else "partial"
                        )
                        _save_status(status)
                    except Exception as prescreen_error:
                        status["source_availability"]["dc_etf_pre_screen"] = "unavailable_or_partial"
                        status["warnings"].append(
                            "DC ETF 1차 검토대상 분류 실패: "
                            f"{type(prescreen_error).__name__}: {str(prescreen_error)[:250]}"
                        )
                        status["skipped_steps"].append("DC ETF 1차 적격성 검토대상 자동 분류")
                        _save_status(status)
            except Exception as product_error:
                status["source_availability"]["krx_etf_product_details"] = "unavailable_or_partial"
                status["warnings"].append(
                    "KRX KIND ETF 상품자료 연결 실패: "
                    f"{type(product_error).__name__}: {str(product_error)[:250]}"
                )
                status["skipped_steps"].append("KRX KIND ETF 공식 상품자료 연결 (부분자료 유지)")
                _save_status(status)
        if not (os.environ.get("KRX_OPEN_API_KEY") or os.environ.get("DATA_GO_KR_SERVICE_KEY")):
            raise RuntimeError("KRX_OPEN_API_KEY secret is required for official KRX ETF daily market data.")
        # DART is an optional secondary source; core ETF collection must run without it.
        _run_step("KRX ETF 일별매매자료 기준일 갱신", "build_etf_master_list.py", status)
        master = _load(MASTER_PATH)
        target_date = verified_daily_target_date(master)
        if not target_date:
            raise RuntimeError("KRX ETF daily-trading snapshot did not provide a matching verified response date.")
        # A configured secret is not proof of valid authentication. Mark it verified
        # only after the saved source date has been checked against date_used.
        status["source_availability"]["krx_etf_daily"] = "authenticated"
        status["target_market_date"] = target_date
        status["data_dates"]["etf_master"] = target_date
        _save_status(status)

        universe = _load("data/dc_etf_universe.json") if Path("data/dc_etf_universe.json").exists() else {}
        if not is_analysis_universe_ready(universe, status["data_dates"].get("krx_etf_listing_master")):
            _run_step("전체 KRX 상장 ETF 가격·NAV 이력 사전수집 (분석 유니버스 분류와 분리)",
                      "collect_etf_market_history.py", status)
            history_manifest = _load("data/etf_market_history_manifest.json")
            status["data_dates"]["market_history_master"] = history_manifest.get("master_as_of")
            status["warnings"].append(
                "Jarvis ETF 분석 유니버스가 준비되지 않았습니다. KRX ETF 일별매매정보만 수집하고 ETF별 발굴·투자판단은 실행하지 않았습니다."
            )
            status["skipped_steps"].extend([
                "시장 위험지표 및 ETF별 분석 (분석 유니버스 미확정)",
                "구성기업 보조자료·DART 분석 (ETF 분석 대기)",
                "ETF별 투자 행동 의견 생성 (분석 유니버스 미확정)",
            ])
            status["status"] = "success_with_warnings"
            status["current_step"] = None
            status["completed_at"] = _now()
            status["updated_at"] = status["completed_at"]
            _save_status(status)
            # Even when the ETF analysis universe is not ready, refresh the health report.
            # Its discovery status is recorded as informational, not as a stale feed.
            try:
                status["current_step"] = "최종 데이터 기준일 자가검증"
                status["updated_at"] = _now()
                _save_status(status)
                health_env = {**os.environ, "CHECK_ONLY": "true"}
                subprocess.run([sys.executable, "system_health.py"], check=True, env=health_env)
                status["completed_steps"].append("최종 데이터 기준일 자가검증")
                health = _load("data/system_health.json")
                status["data_dates"]["health_expected_trading_day"] = health.get("expected_trading_day")
                stale_checks = _health_stale_files(health)
                if stale_checks:
                    status["warnings"].append("최종 자가검증에서 최신성 미충족: " + ", ".join(stale_checks))
                holiday_warning = _health_holiday_warning(health)
                if holiday_warning:
                    status["warnings"].append(holiday_warning)
            except Exception as health_error:
                status["warnings"].append(f"최종 자가검증 실패: {type(health_error).__name__}: {str(health_error)[:250]}")
            status["current_step"] = None
            status["updated_at"] = _now()
            _save_status(status)
            print(json.dumps(status, ensure_ascii=False, indent=2))
            return

        _run_step("시장 위험지표 수집", "risk_score.py", status)

        matched = False
        for attempt in range(1, MAX_DISCOVERY_ATTEMPTS + 1):
            _run_step(f"전 ETF 일별 시세·NAV·수급 추정 수집 ({attempt}/{MAX_DISCOVERY_ATTEMPTS})",
                      "etf_discovery.py", status,
                      env_overrides={"JARVIS_JUDGMENT_TARGET_DATE": target_date})
            discovery = _load(DISCOVERY_PATH)
            discovery_date = _normalize_date(discovery.get("market_data_as_of"))
            status["data_dates"]["etf_discovery"] = discovery_date
            status["discovery_attempts"] = attempt
            _save_status(status)
            coverage = discovery.get("market_data_latest_date_coverage_pct")
            if coverage is not None and float(coverage) < 90:
                status["warnings"].append(f"최신 거래일 ETF 시세 커버리지 {coverage}%로 90% 미만입니다.")
                _save_status(status)
            if discovery_date == target_date:
                matched = True
                break
            if attempt < MAX_DISCOVERY_ATTEMPTS:
                print(
                    f"[경고] ETF 시세 기준일 {discovery_date} != KRX 최신 기준일 {target_date}; "
                    f"{DISCOVERY_RETRY_SECONDS}초 후 최근 빈 응답 재수집",
                    flush=True,
                )
                time.sleep(DISCOVERY_RETRY_SECONDS)
        if not matched:
            raise RuntimeError(
                f"ETF full-universe history is stale: expected {target_date}, "
                f"received {status['data_dates'].get('etf_discovery')}."
            )

        # 계좌 보유내역·잔고·평가금액은 자비스의 수집·판정 범위에서 제외합니다.

        _krx_login_preflight(status)
        if status["source_availability"]["issuer_holdings_pdf"] in ("enabled", "anonymous_attempt"):
            try:
                _run_step("보유·매수검토 ETF 구성자료 갱신 (회당 최대 20개)",
                          "refresh_priority_etf_holdings.py", status)
            except Exception as pdf_error:
                # KRX 로그인 실패(2026-12-25 회원 정보 파기 등)로 PDF 갱신이 안 돼도 Daily 나머지 단계는 계속 진행
                status.setdefault("source_availability", {})["krx_pdf_refresh"] = "unavailable"
                status.setdefault("warnings", []).append(
                    f"KRX PDF refresh failed; Daily continues: {type(pdf_error).__name__}: {str(pdf_error)[:300]}"
                )
                _save_status(status)
        else:
            status["warnings"].append("KRX_ID/KRX_PW가 없어 우선순위 ETF PDF 갱신을 건너뛰었습니다.")
            status["completed_steps"].append("우선순위 ETF 구성자료 갱신 (인증정보 없음으로 건너뜀)")
            _save_status(status)

        _run_step("편입자산 출처·커버리지 감사", "holdings_source_audit.py", status)
        try:
            _run_step("KRX 무료 외국인·기관·개인 투자자 수급 수집", "krx_investor_flow.py", status)
        except Exception as flow_error:
            status.setdefault("warnings", []).append(
                f"KRX investor flow collection failed; Daily continues: {type(flow_error).__name__}: {str(flow_error)[:240]}"
            )
            _save_status(status)
        _run_step("검증된 국내 편입기업 주가·거래활동 분석", "constituent_market_monitor.py", status)
        stock_market = _load("data/constituent_market_signals.json")
        if stock_market.get("status") in {"source_unavailable", "stock_master_missing"} and stock_market.get("verified_stock_count", 0):
            status["warnings"].append("검증된 편입기업의 국내 주가·거래활동 자료를 최신 기준일로 확보하지 못했습니다.")
            _save_status(status)
        if status["source_availability"]["dart_fundamentals_and_disclosures"] == "enabled":
            _run_step("DART·SEC 기업 재무 및 공시 기반 분석 (보조)", "dart_smart_score.py", status)
            _run_step("실제 편입기업 주요공시 감시 (보조)", "constituent_disclosure_monitor.py", status)
        else:
            status["warnings"].append("DART_API_KEY가 없어 구성기업 재무·공시 수집은 건너뛰었습니다. ETF 자체 데이터 수집·판정과는 독립입니다.")
            status["skipped_steps"] = status.get("skipped_steps", []) + [
                "DART·SEC 기업 재무 및 공시 기반 분석 (인증정보 없음)",
                "실제 편입기업 주요공시 감시 (인증정보 없음)",
            ]
            _save_status(status)

        _run_step("ETF별 투자 행동 의견 생성", "investment_decisions.py", status)
        _run_step("보유 ETF 판정 알림 (W12-a)", "holding_alerts.py", status)

        # 데이터 생성 완료 시각을 먼저 기록한 뒤 최종 자가검증을 실행해
        # system_health.timestamp >= pipeline.completed_at 순서를 보장한다.
        status["completed_at"] = _now()
        status["updated_at"] = status["completed_at"]
        _save_status(status)

        os.environ["CHECK_ONLY"] = "true"
        _run_step("최종 데이터 기준일 자가검증", "system_health.py", status)
        health = _load("data/system_health.json")
        stale = _health_stale_files(health)
        if stale:
            status["warnings"].append("최종 자가검증에서 최신성 미충족: " + ", ".join(stale))
        holiday_warning = _health_holiday_warning(health)
        if holiday_warning:
            status["warnings"].append(holiday_warning)
        status["data_dates"]["health_expected_trading_day"] = health.get("expected_trading_day")
        status["health_checked_at"] = health.get("timestamp")
        status["status"] = "success_with_warnings" if status["warnings"] else "success"
        status["current_step"] = None
        status["updated_at"] = _now()
        status["last_success"] = _extract_last_success(status)
        _save_status(status)
        print(json.dumps(status, ensure_ascii=False, indent=2))
    except Exception as exc:
        status["status"] = "failed"
        status["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"
        status["failed_at"] = _now()
        status["updated_at"] = status["failed_at"]
        _save_status(status)
        raise


if __name__ == "__main__":
    main()
