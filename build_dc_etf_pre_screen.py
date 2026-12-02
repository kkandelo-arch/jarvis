#!/usr/bin/env python3
"""Build Jarvis's simplified DC-oriented ETF analysis universe.

This is an analysis-universe screen, not a legal eligibility certification or
broker execution-availability check. Standard 1x ETFs are included by default.
"""
import argparse
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

MASTER_PATH = Path("data/krx_etf_listing_master.json")
DETAILS_PATH = Path("data/krx_etf_product_details.json")
OUTPUT_PATH = Path("data/dc_etf_pre_screen.json")
UNIVERSE_OUTPUT_PATH = Path("data/dc_etf_universe.json")

EXCLUSION_RULES = {
    "excluded_leverage": "레버리지 ETF",
    "excluded_inverse": "인버스 ETF",
    "excluded_futures": "선물형 ETF",
    "excluded_reit": "리츠 ETF",
}


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def normalize(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def classify_product(detail):
    """Return one simple analysis-universe category using product identity fields."""
    name = normalize(detail.get("name"))
    index_name = normalize(detail.get("underlying_index"))
    identity = f"{name} {index_name}"
    multiple = detail.get("tracking_multiple")

    # Explicit tracking multiple takes precedence over descriptive keywords.
    if ((isinstance(multiple, (int, float)) and not isinstance(multiple, bool) and multiple > 1)
            or re.search(r"레버리지|(?:^|\s)[2-3]\s*[xX배]|[2-3]배", identity, re.I)):
        return "excluded_leverage", "레버리지 배율 또는 상품명·기초지수 확인"
    if ((isinstance(multiple, (int, float)) and not isinstance(multiple, bool) and multiple < 0)
            or re.search(r"인버스|inverse|곱버스", identity, re.I)):
        return "excluded_inverse", "음의 추적배율 또는 인버스 상품 확인"
    if re.search(r"선물|futures?", identity, re.I):
        return "excluded_futures", "상품명 또는 기초지수에서 선물형 구조 확인"
    if re.search(r"리츠|REIT", identity, re.I):
        return "excluded_reit", "상품명 또는 기초지수에서 리츠 ETF 확인"

    # Missing/non-standard tracking data is the only reason for manual review.
    if not name or not index_name or not isinstance(multiple, (int, float)) or isinstance(multiple, bool) or multiple != 1:
        return "needs_review", "상품명·기초지수·추적배수 중 확인이 필요한 항목 존재"
    return "included", "일반 1배 ETF — Jarvis 분석 유니버스 기본 편입"


def make_record(master, detail, checked_at):
    category, reason = classify_product(detail)
    ticker = normalize(master.get("ticker") or master.get("short_code")).upper()
    isin = normalize(master.get("isin") or master.get("full_code")).upper()
    return {
        "ticker": ticker,
        "isin": isin,
        "name": normalize(detail.get("name")),
        "issuer": normalize(detail.get("issuer")),
        "fund_type": normalize(detail.get("fund_type")),
        "underlying_index": normalize(detail.get("underlying_index")),
        "tracking_multiple": detail.get("tracking_multiple"),
        "source_url": normalize(detail.get("source_url")),
        "source_checked_at": normalize(detail.get("source_checked_at")),
        "source_status": normalize(detail.get("source_status")),
        "analysis_universe_status": category,
        "eligibility_status": "not_legally_assessed",
        "universe_inclusion_status": "included" if category == "included" else category,
        "is_reit_etf": category == "excluded_reit",
        "decision_reason": reason,
        "checked_at": checked_at,
    }


def build_prescreen(master_payload, details_payload, checked_at=None):
    master_rows = master_payload.get("records") or master_payload.get("etfs") or []
    detail_rows = details_payload.get("records") or []
    if not master_rows or not detail_rows:
        raise ValueError("KRX master and product detail records are required")
    if details_payload.get("scope") != "full_current_krx_etf_population":
        raise ValueError("Product detail source is not a full-population snapshot")
    if details_payload.get("master_count") != len(master_rows):
        raise ValueError("Product detail master_count does not match current KRX master")
    if details_payload.get("verified_count") != len(master_rows) or details_payload.get("unverified_count") != 0:
        raise ValueError("Product detail population is not fully verified")
    if details_payload.get("error_count") != 0:
        raise ValueError("Product detail snapshot contains collection errors")

    master_by_ticker = {}
    for item in master_rows:
        ticker = normalize(item.get("ticker") or item.get("short_code")).upper()
        if not ticker or ticker in master_by_ticker:
            raise ValueError("Missing or duplicate ticker in KRX master")
        master_by_ticker[ticker] = item

    detail_by_ticker = {}
    for item in detail_rows:
        ticker = normalize(item.get("ticker")).upper()
        if not ticker or ticker in detail_by_ticker:
            raise ValueError("Missing or duplicate ticker in KRX product details")
        detail_by_ticker[ticker] = item

    if set(master_by_ticker) != set(detail_by_ticker):
        raise ValueError("KRX master and product detail ticker sets differ")

    checked = checked_at or datetime.now(timezone.utc).isoformat()
    records = []
    for ticker in sorted(master_by_ticker):
        master = master_by_ticker[ticker]
        detail = detail_by_ticker[ticker]
        master_isin = normalize(master.get("isin") or master.get("full_code")).upper()
        detail_isin = normalize(detail.get("isin")).upper()
        if not master_isin or master_isin != detail_isin:
            raise ValueError(f"ISIN mismatch for {ticker}")
        if detail.get("source_status") != "live_verified":
            raise ValueError(f"Product detail is not live verified for {ticker}")
        records.append(make_record(master, detail, checked))

    counts = Counter(record["analysis_universe_status"] for record in records)
    return {
        "schema_version": 2,
        "status": "simplified_screen_ready",
        "account_type": "DC",
        "scope": "market_wide_current_krx_etf_population",
        "as_of": details_payload.get("collected_at"),
        "checked_at": checked,
        "source": "KRX current ETF master + KRX KIND official ETF product details",
        "master_count": len(master_rows),
        "product_details_verified_count": len(detail_rows),
        "classified_count": len(records),
        "included_count": counts["included"],
        "excluded_count": sum(counts[key] for key in EXCLUSION_RULES),
        "needs_review_count": counts["needs_review"],
        "category_counts": dict(sorted(counts.items())),
        "records": records,
        "note": "간소화된 DC 지향 분석 유니버스 분류이며 법률상 적격성 인증이나 증권사별 주문가능 확인이 아니다. 레버리지·인버스·선물형·리츠 ETF를 제외하고, 일반 1배 ETF는 기본 편입한다. 합성 여부만으로 제외하지 않는다. 분류가 불명확한 항목만 확인 필요로 둔다.",
    }



def build_universe_payload(prescreen):
    """Build the discovery engine's simplified ETF universe snapshot."""
    records = prescreen.get("records") or []
    counts = prescreen.get("category_counts") or {}
    master_count = prescreen.get("master_count")
    included = [item for item in records if item.get("analysis_universe_status") == "included"]
    excluded_count = sum(
        counts.get(key, 0)
        for key in ("excluded_leverage", "excluded_inverse", "excluded_futures", "excluded_reit")
    )
    actual_counts = Counter(item.get("analysis_universe_status") for item in records)
    if (prescreen.get("status") != "simplified_screen_ready"
            or not isinstance(master_count, int) or len(records) != master_count
            or prescreen.get("classified_count") != master_count
            or dict(sorted(actual_counts.items())) != counts
            or sum(counts.values()) != master_count
            or len(included) != counts.get("included", 0)
            or prescreen.get("included_count") != counts.get("included", 0)
            or excluded_count != prescreen.get("excluded_count")
            or prescreen.get("needs_review_count") != counts.get("needs_review", 0)):
        raise ValueError("Simplified ETF pre-screen counts are inconsistent")

    as_of = str(prescreen.get("as_of") or "")
    if not as_of or not prescreen.get("source"):
        raise ValueError("Simplified ETF pre-screen source or as_of is missing")
    return {
        "schema_version": 2,
        "scope": "market_wide_current_krx_etf_population",
        "account_type": "DC",
        "status": "simplified_screen_ready",
        "as_of": as_of,
        "source": prescreen["source"],
        "eligibility_policy": {
            "classification_mode": "simplified_analysis_universe_screen",
            "legal_eligibility_certification": False,
            "broker_execution_validation": False,
            "default_rule": "일반 1배 ETF는 기본 편입",
            "excluded_categories": ["leverage", "inverse", "futures_based", "reit_etf"],
            "synthetic_etf_policy": "합성이라는 이유만으로 제외하지 않는다.",
            "manual_review_rule": "상품명·기초지수·추적배수 중 분류가 불명확한 항목만 확인 필요로 남긴다.",
            "investment_decision_separation": "분석 유니버스 분류는 ETF 투자점수 및 행동판정 점수에 반영하지 않는다.",
            "provider_specific_universes": False,
            "account_level_limits_in_scope": False,
        },
        "audit": {
            "krx_master_as_of": as_of[:10],
            "krx_master_count": master_count,
            "classified_count": len(records),
            "included_count": len(included),
            "excluded_count": excluded_count,
            "needs_review_count": counts.get("needs_review", 0),
            "category_counts": counts,
            "checked_at": prescreen.get("checked_at"),
        },
        "classification_records": records,
        "etfs": included,
        "note": "Jarvis 분석 유니버스 사전분류이며 법률상 적격성 인증이나 증권사별 주문가능 보증이 아닙니다. 레버리지·인버스·선물형·리츠 ETF를 제외하고 일반 1배 ETF를 기본 편입합니다.",
    }


def _atomic_write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", default=str(MASTER_PATH))
    parser.add_argument("--details", default=str(DETAILS_PATH))
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    parser.add_argument("--universe-output", default=str(UNIVERSE_OUTPUT_PATH))
    args = parser.parse_args()
    payload = build_prescreen(read_json(args.master), read_json(args.details))
    universe = build_universe_payload(payload)
    _atomic_write_json(args.output, payload)
    _atomic_write_json(args.universe_output, universe)
    print(json.dumps({
        "status": payload["status"],
        "master_count": payload["master_count"],
        "included_count": payload["included_count"],
        "excluded_count": payload["excluded_count"],
        "needs_review_count": payload["needs_review_count"],
        "category_counts": payload["category_counts"],
        "pre_screen_output": args.output,
        "universe_output": args.universe_output,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
