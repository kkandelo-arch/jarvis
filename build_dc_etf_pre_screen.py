#!/usr/bin/env python3
"""Build a conservative, evidence-linked first-pass review queue for DC ETF eligibility.

This module does not make final legal eligibility decisions. Every product remains
review_required until the issuer's official prospectus/rules and applicable legal
evidence have been linked and reviewed.
"""
# Generated only from a full, live-verified KRX product-detail population.
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

MASTER_PATH = Path("data/krx_etf_listing_master.json")
DETAILS_PATH = Path("data/krx_etf_product_details.json")
OUTPUT_PATH = Path("data/dc_etf_pre_screen.json")


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def normalize(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def make_record(master, detail, checked_at):
    ticker = normalize(master.get("ticker") or master.get("short_code")).upper()
    isin = normalize(master.get("isin") or master.get("full_code")).upper()
    name = normalize(detail.get("name"))
    description = normalize(detail.get("product_description"))
    index_name = normalize(detail.get("underlying_index"))
    fund_type = normalize(detail.get("fund_type"))
    multiplier = detail.get("tracking_multiple")

    flags = []
    if isinstance(multiplier, (int, float)) and not isinstance(multiplier, bool):
        if multiplier > 1:
            flags.append("leverage_multiple_over_one")
        elif multiplier < 0:
            flags.append("inverse_or_negative_multiple")
        elif multiplier != 1:
            flags.append("nonstandard_tracking_multiple")
    else:
        flags.append("tracking_multiple_missing")

    combined = " ".join((name, index_name, description))
    if "장외파생상품" in combined or re.search(r"\bOTC\b", combined, re.IGNORECASE):
        flags.append("otc_derivative_explicit_reference")
    if "스왑" in combined:
        flags.append("swap_reference_review")
    if "리츠" in name or "REIT" in name.upper() or "리츠" in index_name or "REIT" in index_name.upper():
        flags.append("reit_policy_review_candidate")
    if "부동산" in combined or "real estate" in combined.lower():
        flags.append("real_estate_fund_review_candidate")
    if "단일종목ETF" in fund_type or "단일종목" in name:
        flags.append("single_stock_etf_review")
    if fund_type == "투자회사형":
        flags.append("investment_company_legal_form_review")
    if "합성" in name or "합성" in description:
        flags.append("synthetic_structure_review")
    if not detail.get("issuer") or not detail.get("issuer_homepage"):
        flags.append("issuer_identity_or_homepage_missing")

    # A product page is useful evidence but does not replace the issuer's
    # prospectus, simplified prospectus, or collective investment agreement.
    flags.append("issuer_prospectus_and_trust_agreement_not_yet_linked")

    return {
        "ticker": ticker,
        "isin": isin,
        "name": name,
        "issuer": normalize(detail.get("issuer")),
        "fund_type": fund_type,
        "underlying_index": index_name,
        "tracking_multiple": multiplier,
        "tracking_multiple_text": normalize(detail.get("tracking_multiple_text")),
        "total_fee_pct": detail.get("total_fee_pct"),
        "tax_type": normalize(detail.get("tax_type")),
        "product_description": description,
        "source_url": normalize(detail.get("source_url")),
        "source_checked_at": normalize(detail.get("source_checked_at")),
        "source_status": normalize(detail.get("source_status")),
        "review_flags": sorted(set(flags)),
        "review_priority": "high" if any(flag in flags for flag in (
            "leverage_multiple_over_one", "inverse_or_negative_multiple",
            "otc_derivative_explicit_reference", "reit_policy_review_candidate",
            "real_estate_fund_review_candidate", "investment_company_legal_form_review",
        )) else "standard",
        "eligibility_status": "review_required",
        "universe_inclusion_status": "review_required",
        "is_reit_etf": None,
        "issuer_documents": [],
        "legal_sources": [],
        "checked_at": checked_at,
        "decision_note": "KRX KIND 상품 기본자료만 연결됨. 운용사 투자설명서·집합투자규약 및 법령 적용 검토 전이므로 적격·부적격을 확정하지 않음.",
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
        record = make_record(master, detail, checked)
        records.append(record)

    flag_counts = Counter(flag for record in records for flag in record["review_flags"])
    priority_counts = Counter(record["review_priority"] for record in records)
    return {
        "schema_version": 1,
        "status": "pre_screen_only",
        "account_type": "DC",
        "scope": "market_wide_current_krx_etf_population",
        "as_of": details_payload.get("collected_at"),
        "checked_at": checked,
        "source": "KRX current ETF master + KRX KIND official ETF product details",
        "master_count": len(master_rows),
        "product_details_verified_count": len(detail_rows),
        "classified_count": 0,
        "eligibility_confirmed_count": 0,
        "ineligibility_confirmed_count": 0,
        "review_required_count": len(records),
        "priority_counts": dict(priority_counts),
        "review_flag_counts": dict(sorted(flag_counts.items())),
        "records": records,
        "note": "1차 자동 스크리닝 결과이며 최종 DC 적격성 판정이 아님. 공식 운용사 투자설명서·집합투자규약 및 법령 근거 확인 전 모든 종목은 review_required 상태를 유지한다.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", default=str(MASTER_PATH))
    parser.add_argument("--details", default=str(DETAILS_PATH))
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()
    payload = build_prescreen(read_json(args.master), read_json(args.details))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": payload["status"],
        "master_count": payload["master_count"],
        "review_required_count": payload["review_required_count"],
        "priority_counts": payload["priority_counts"],
        "review_flag_counts": payload["review_flag_counts"],
        "output": str(output),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
