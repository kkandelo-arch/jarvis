"""
DC 자비스 - ETF 발굴 엔진 (v2.5 - 병렬 시세수집/일별 캐시/추세 대체)
가용 지표(모멘텀/52주밴드/거시/수급/DART 재무품질)를 원가중치 기준으로 재정규화 후
신뢰도 반영 조정점수를 산출하고, 매수후보/관심종목/관망/제외권장 라벨과
근거 한 줄 요약을 함께 표시
결과는 data/etf_discovery.json 에 저장됨
"""
import json
import os
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import pandas as pd
from krx_openapi import fetch_etf_daily_trade

from send_push import send_notification

CONFIDENCE_MULTIPLIER = {
    "높음": 1.10,
    "보통": 1.00,
    "낮음": 0.70,
    "표본부족": 0.85,
    "검증전": 0.85,
}

TODAY = datetime.now()
FROM_1Y = (TODAY - timedelta(days=380)).strftime("%Y%m%d")
FROM_20D = (TODAY - timedelta(days=40)).strftime("%Y%m%d")
TO = TODAY.strftime("%Y%m%d")


def validate_universe_payload(payload):
    """Fail closed unless every current KRX ETF has an auditable legal decision.

    Legal eligibility and Jarvis policy inclusion are independent dimensions.
    Eligibility never enters the investment scoring model.
    """
    if not isinstance(payload, dict):
        return []
    if payload.get("scope") != "market_wide_dc_eligible" or payload.get("account_type") != "DC":
        return []
    if payload.get("status") != "confirmed" or not payload.get("as_of") or not payload.get("source"):
        return []
    policy = payload.get("eligibility_policy") or {}
    if (policy.get("inclusion_only") is not True
            or policy.get("affects_investment_score") is not False
            or policy.get("provider_specific_universes") is not False
            or policy.get("exclude_reit_etfs") is not True):
        return []

    audit = payload.get("audit") or {}
    master_count = audit.get("krx_master_count")
    classified_count = audit.get("classified_count")
    review_count = audit.get("review_required_count")
    eligible_count = audit.get("eligible_count")
    ineligible_count = audit.get("ineligible_count")
    records = payload.get("classification_records")
    required_fields = set(policy.get("required_classification_fields") or [])
    if (not isinstance(master_count, int) or master_count <= 0
            or audit.get("krx_master_as_of") != payload.get("as_of")
            or classified_count != master_count or review_count != 0
            or not isinstance(records, list) or len(records) != master_count
            or not required_fields):
        return []

    statuses = {"eligible", "ineligible", "review_required"}
    inclusion_statuses = {"included", "excluded_reit_policy", "excluded_legal", "review_required"}
    record_by_ticker = {}
    for item in records:
        if not isinstance(item, dict) or not required_fields.issubset(item):
            return []
        ticker = str(item.get("ticker") or "").strip()
        status = item.get("eligibility_status")
        inclusion = item.get("universe_inclusion_status")
        is_reit_etf = item.get("is_reit_etf")
        evidence = item.get("eligibility_evidence") or {}
        ratio = item.get("risk_assessment_ratio")
        threshold = item.get("risk_assessment_threshold")
        multiplier = item.get("index_leverage_multiple")
        is_inverse = item.get("is_inverse")
        otc_important = item.get("otc_derivative_important")
        real_estate_fund = item.get("real_estate_fund_status")
        real_estate_method = item.get("real_estate_investment_method")
        real_estate_conflict_checks = item.get("real_estate_conflict_checks")
        real_estate_conflict_status = item.get("real_estate_conflict_status")

        if (len(ticker) != 6 or not ticker.isascii() or not ticker.isalnum() or ticker != ticker.upper()
                or status not in statuses or inclusion not in inclusion_statuses
                or is_reit_etf is not True and is_reit_etf is not False
                or ticker in record_by_ticker
                or not item.get("product_fund_type") or not item.get("legal_security_type")
                or item.get("listing_status") != "listed" or not item.get("listing_date")
                or not item.get("eligibility_reason") or not item.get("as_of")
                or not item.get("checked_at")
                or not isinstance(item.get("legal_sources"), list) or not item["legal_sources"]
                or not isinstance(item.get("issuer_documents"), list) or not item["issuer_documents"]
                or not evidence.get("legal_source_url")
                or not evidence.get("product_structure_source_url")
                or not evidence.get("checked_at")
                or not isinstance(ratio, (int, float)) or isinstance(ratio, bool) or ratio < 0
                or threshold not in (40, 100)
                or not isinstance(multiplier, (int, float)) or isinstance(multiplier, bool) or multiplier == 0
                or not isinstance(is_inverse, bool)
                or not isinstance(otc_important, bool)
                or not item.get("derivative_exposure_type")
                or not item.get("derivative_underlying_type")
                or not isinstance(real_estate_fund, bool)
                or not isinstance(real_estate_conflict_checks, dict)
                or set(real_estate_conflict_checks) != {
                    "issued_by_pension_provider_user_or_affiliated_group",
                    "invested_by_pension_provider_user_or_affiliated_group",
                    "invests_in_real_estate_invested_by_pension_provider_user_or_affiliated_group",
                    "other_supervisory_conflict_of_interest",
                }
                or any(value not in (True, False, None) for value in real_estate_conflict_checks.values())
                or real_estate_conflict_status not in {"not_applicable", "clear", "conflict_found", "provider_context_required"}):
            return []

        expected_inclusion = (
            "review_required" if status == "review_required"
            else "excluded_legal" if status == "ineligible"
            else "excluded_reit_policy" if is_reit_etf
            else "included"
        )
        if inclusion != expected_inclusion:
            return []

        inverse_from_multiplier = multiplier < 0
        if is_inverse != inverse_from_multiplier:
            return []
        synthetic_exception = (
            item.get("listing_status") == "listed"
            and multiplier == 1
            and not is_inverse
            and otc_important
            and item.get("derivative_underlying_type") == "securities"
        )
        if threshold != (100 if synthetic_exception else 40):
            return []
        if otc_important and item.get("derivative_exposure_type") not in {"otc", "mixed"}:
            return []
        if status == "eligible" and (
            multiplier > 1 or multiplier < 0 or is_inverse or ratio > threshold
        ):
            return []
        if real_estate_fund:
            if item.get("product_fund_type") != "real_estate":
                return []
            if real_estate_method not in {"management_and_improvement", "leasing_and_operation"}:
                if status != "ineligible":
                    return []
            elif real_estate_conflict_status == "clear":
                if any(value is not False for value in real_estate_conflict_checks.values()):
                    return []
            elif real_estate_conflict_status == "conflict_found":
                if not any(value is True for value in real_estate_conflict_checks.values()) or status != "ineligible":
                    return []
            elif real_estate_conflict_status == "provider_context_required":
                if any(value is True for value in real_estate_conflict_checks.values()) or status != "review_required":
                    return []
            else:
                return []
        elif (item.get("product_fund_type") == "real_estate"
                or real_estate_conflict_status != "not_applicable"
                or any(value is not None for value in real_estate_conflict_checks.values())):
            return []

        record_by_ticker[ticker] = item

    if any(x.get("eligibility_status") == "review_required" for x in records):
        return []

    actual_eligible = sum(1 for x in records if x.get("eligibility_status") == "eligible")
    actual_ineligible = sum(1 for x in records if x.get("eligibility_status") == "ineligible")
    excluded_reit_count = sum(1 for x in records if x.get("is_reit_etf") is True)
    included_tickers = {
        ticker for ticker, item in record_by_ticker.items()
        if item.get("universe_inclusion_status") == "included"
    }
    if (eligible_count != actual_eligible
            or ineligible_count != actual_ineligible
            or audit.get("excluded_reit_etf_count") != excluded_reit_count
            or audit.get("included_count") != len(included_tickers)
            or actual_eligible + actual_ineligible != master_count):
        return []

    listed = payload.get("etfs")
    if not isinstance(listed, list):
        return []
    listed_by_ticker = {}
    for item in listed:
        if not isinstance(item, dict):
            return []
        ticker = str(item.get("ticker") or "").strip()
        evidence = item.get("eligibility_evidence") or {}
        record = record_by_ticker.get(ticker)
        if (ticker in listed_by_ticker or record is None
                or record.get("universe_inclusion_status") != "included"
                or item.get("eligibility_status") != "eligible"
                or item.get("universe_inclusion_status") != "included"
                or item.get("is_reit_etf") is not False
                or item.get("tradable") is not True
                or not evidence.get("legal_source_url")
                or not evidence.get("product_structure_source_url")
                or not evidence.get("checked_at")):
            return []
        listed_by_ticker[ticker] = item
    if set(listed_by_ticker) != included_tickers:
        return []

    return [(ticker, str(listed_by_ticker[ticker].get("name") or ticker),
             "DC 공통 거래가능 ETF") for ticker in sorted(included_tickers)]

def load_universe():
    """특정 금융회사와 무관한, 전 종목 근거 검증이 끝난 DC 공통 ETF 유니버스."""
    path = "data/dc_etf_universe.json"
    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except FileNotFoundError:
        print(f"[중단] DC 공통 거래 가능 ETF 목록이 없습니다: {path}")
        return []
    except Exception as exc:
        print(f"[중단] DC ETF 유니버스를 읽을 수 없습니다: {exc}")
        return []

    universe = validate_universe_payload(payload)
    if not universe:
        print("[중단] DC 공통 ETF 유니버스의 전체 종목분류·종목별 공식근거 검증이 완료되지 않았습니다.")
        return []
    print(f"[정보] DC 공통 거래 가능 ETF {len(universe)}개 로드 (목록 기준일: {payload.get('as_of')})")
    return universe


MARKET_HISTORY_CACHE_DIR = ".cache/etf_market_history"
MARKET_HISTORY_CACHE_RETENTION_DAYS = 400
MARKET_HISTORY_CACHE_RETRY_DAYS = 7
MARKET_HISTORY_WORKERS = 4


def _market_day_cache_path(date_key):
    return os.path.join(MARKET_HISTORY_CACHE_DIR, f"{date_key}.json")


def _load_or_fetch_market_day(date_key, wanted):
    """하루치 전종목 데이터를 캐시에서 읽고, 없으면 KRX API로 수집한다."""
    os.makedirs(MARKET_HISTORY_CACHE_DIR, exist_ok=True)
    path = _market_day_cache_path(date_key)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            rows = payload.get("rows", {})
            if payload.get("success"):
                return rows, True
            # A recent empty response may mean KRX has not published the day's
            # finalized data yet. Retry it on the next run; only age out old
            # empty dates as non-trading days to avoid repeated holiday calls.
            retry_cutoff = (TODAY - timedelta(days=MARKET_HISTORY_CACHE_RETRY_DAYS)).strftime("%Y%m%d")
            if date_key < retry_cutoff:
                return rows, False
            print(f"[정보] 최근 미게시/빈 KRX 응답 {date_key}, 다음 수집에서 재시도")
        except Exception as exc:
            print(f"[경고] ETF 일별 캐시 {date_key} 손상, 재수집: {exc}")

    last_error = None
    for attempt in range(2):
        try:
            daily = fetch_etf_daily_trade(date_key, timeout=12)
            if daily is None or daily.empty:
                payload = {"success": False, "rows": {}}
            else:
                daily = daily.copy()
                daily.index = daily.index.astype(str)
                selected = daily.loc[daily.index.intersection(wanted)]
                rows = json.loads(selected.to_json(orient="index"))
                payload = {"success": True, "rows": rows}
            temp = path + ".tmp"
            with open(temp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(temp, path)
            return payload["rows"], payload["success"]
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


def load_etf_market_history(tickers, lookback_days=380):
    """KRX ETF 일별 데이터를 4개 병렬 요청으로 수집하고 날짜별 캐시를 재사용한다."""
    wanted = {str(t) for t in tickers}
    rows_by_ticker = defaultdict(list)
    dates = []
    for offset in range(lookback_days - 1, -1, -1):
        day = TODAY - timedelta(days=offset)
        if day.weekday() < 5:
            dates.append((day, day.strftime("%Y%m%d")))

    successful_days = 0
    failed_days = 0
    with ThreadPoolExecutor(max_workers=MARKET_HISTORY_WORKERS) as pool:
        futures = {pool.submit(_load_or_fetch_market_day, date_key, wanted): (day, date_key)
                   for day, date_key in dates}
        for future in as_completed(futures):
            day, date_key = futures[future]
            try:
                rows, success = future.result()
                if success:
                    successful_days += 1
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
            phrases.append("52주 밴드 상단 근접(과열 주의)")
        elif band_raw <= 10:
            phrases.append("52주 밴드 하단(저가 구간)")

    if confidence_label == "낮음":
        phrases.append("신호 신뢰도 낮음(주의)")
    elif confidence_label in ("표본부족", "검증전"):
        phrases.append("백테스트 미검증")

    if not phrases:
        phrases.append("특별한 신호 없이 중립적")

    return ", ".join(phrases[:3])


def main():
    confidence_map = load_backtest_confidence()
    smart_score_map = load_smart_scores()
    universe = load_universe()
    try:
        with open("data/dc_etf_universe.json", "r", encoding="utf-8") as f:
            universe_meta = json.load(f)
    except Exception:
        universe_meta = {}

    if not universe:
        # 거래 가능 유니버스가 미확정이면 과거 KRX 전체 ETF 결과를 남겨
        # DC 거래 가능 ETF 결과처럼 보이게 하지 않는다.
        blocked_output = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "universe_status": "unconfirmed",
            "universe_scope": "market_wide_dc_eligible",
            "universe_account_type": "DC",
            "universe_as_of": universe_meta.get("as_of"),
            "universe_source": universe_meta.get("source"),
            "universe_count": 0,
            "scanned_count": 0,
            "eligible_count": 0,
            "top5": [],
            "all_results": [],
            "note": "DC 공통 거래 가능 ETF 목록이 아직 확인되지 않아 분석을 중단했습니다. KRX 전체 ETF를 적격 목록으로 간주하지 않습니다.",
        }
        os.makedirs("data", exist_ok=True)
        with open("data/etf_discovery.json", "w", encoding="utf-8") as f:
            json.dump(blocked_output, f, ensure_ascii=False, indent=2)
        raise SystemExit("[중단] DC 공통 거래 가능 ETF 유니버스가 미확정입니다.")
    print(f"[디버그] 총 스캔 대상 {len(universe)}개")

    market_history = load_etf_market_history([ticker for ticker, _, _ in universe])
    flow_pct_map = {}
    flow_amount_map = {}
    for ticker, history in market_history.items():
        amount, flow_pct = calculate_fund_flow(history)
        if flow_pct is not None:
            flow_amount_map[ticker] = amount
            flow_pct_map[ticker] = flow_pct
    flow_score_map = rank_fund_flows(flow_pct_map)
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
            # 252거래일 미만 ETF는 60거래일 추세를 같은 15% 추세 가중치의 대체 지표로 사용한다.
            trend_score = band_score if band_raw is not None else mom60_score
            trend_available = band_raw is not None or mom60_raw is not None
            trend_basis = "52주 고저점 위치" if band_raw is not None else ("60거래일 추세 대체" if mom60_raw is not None else None)
            supply_raw = flow_amount_map.get(ticker)
            supply_score = flow_score_map.get(ticker)
            flow_pct_20d = flow_pct_map.get(ticker)
            leading_actor = (
                "ETF 순설정 추정" if flow_pct_20d is not None and flow_pct_20d > 0
                else ("ETF 순환매 추정" if flow_pct_20d is not None and flow_pct_20d < 0 else "중립/자료부족")
            )
            volume_label = evaluate_volume(ohlcv)
            latest = ohlcv.iloc[-1]
            nav = float(latest["NAV"]) if "NAV" in latest and pd.notna(latest["NAV"]) else None
            last_price = float(latest["종가"]) if "종가" in latest and pd.notna(latest["종가"]) else None
            premium_discount_pct = (
                round((last_price / nav - 1) * 100, 3)
                if nav and last_price is not None else None
            )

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
                        "band_position_pct": band_raw,
                        "band_score": band_score,
                        "momentum_60d_pct": mom60_raw,
                        "momentum_60d_score": mom60_score,
                        "trend_metric_basis": trend_basis,
                        "supply_net_eok": supply_raw,
                        "fund_flow_net_eok": supply_raw,
                        "supply_score": supply_score,
                        "supply_data_collected": supply_raw is not None,
                        "fund_flow_method": "AUM/NAV adjusted net creation-redemption estimate",
                        "fund_flow_pct_20d": flow_pct_20d,
                        "fund_flow_score": supply_score,
                        "nav": nav,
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
                    },
                }
            )
            print(f"[디버그] {name}({ticker}) [{decision}] {reason} (조정점수 {adjusted_score})")

        except Exception as e:
            print(f"[경고] {name}({ticker}) 처리 중 오류 발생, 스킵: {e}")
            continue

    if not results:
        raise SystemExit("[중단] ETF 발굴 결과가 0개입니다. 기존 발굴 파일은 보존합니다.")

    results.sort(key=lambda x: (x.get("coverage_pct", 0) >= 65, x["adjusted_score"]), reverse=True)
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
        "universe_status": "confirmed",
        "universe_scope": "market_wide_dc_eligible",
        "universe_account_type": "DC",
        "universe_as_of": universe_meta.get("as_of"),
        "universe_source": universe_meta.get("source"),
        "universe_count": len(universe),
        "market_data_as_of": market_data_as_of,
        "market_data_source": "KRX Open API etf_bydd_trd",
        "market_data_latest_date_ticker_count": latest_date_ticker_count,
        "market_data_universe_count": len(universe),
        "market_data_latest_date_coverage_pct": round(latest_date_ticker_count / len(universe) * 100, 1) if universe else 0,
        "scanned_count": len(results),
        "eligible_count": sum(1 for item in results if item.get("coverage_pct", 0) >= 65),
        "minimum_decision_coverage_pct": 65,
        "flow_collection_scope": "전체 ETF 일별 순자산총액과 NAV로 설정/환매 추정; 투자자 유형별 순매매와는 별도 지표",
        "fund_flow_method": "20일 순설정 추정액 = Σ[AUM_t - AUM_(t-1) × NAV_t / NAV_(t-1)]; 점수는 전체 ETF 순설정률 백분위",
        "ranking_basis": "ETF 자체 모멘텀·추세·AUM/NAV 설정·환매 추정치의 가용 지표만 원가중치 재정규화",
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

    os.makedirs("data", exist_ok=True)
    with open("data/etf_discovery.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(json.dumps(top5, ensure_ascii=False, indent=2))

    # 알림 발송: top5 중 "매수후보" 등급이 있으면 종목별로 개별 발송
    buy_candidates = [r for r in top5 if r.get("decision") == "매수후보"]
    for r in buy_candidates:
        send_notification(
            title=f"🎯 DC 자비스 매수후보 · {r['name']}",
            body=f"{r['stars']}★ · 조정점수 {r['adjusted_score']}\n{r['reason']}",
            url="https://kkandelo-arch.github.io/jarvis/",
        )


if __name__ == "__main__":
    main()
