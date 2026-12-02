"""Live smoke verification for the current KRX ETF master sources.

This job deliberately stores no historical listing data or repository snapshot.
It fetches the primary KRX ETF basic-information list and the temporary current
ETF Finder list, then compares ticker and ISIN populations.
"""
import json
import sys
from pathlib import Path
from datetime import datetime, timezone

from build_krx_etf_finder import fetch_krx_etf_finder
from build_krx_etf_listing_master import build_payload, fetch_krx_etf_basic_info, write_payload
from daily_data_pipeline import compare_listing_masters, validate_listing_master_snapshot
from krx_web_session import create_krx_authenticated_session


def main():
    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "primary_source": "KRX ETF 전종목 기본정보 / MDCSTAT04601",
        "crosscheck_source": "KRX ETF Finder current list",
    }
    try:
        session = create_krx_authenticated_session()
        report["login_status"] = "authenticated"
    except Exception as exc:
        report["login_status"] = "failed"
        report["login_error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    basic_rows = None
    finder_rows = None
    try:
        basic_rows = fetch_krx_etf_basic_info(session=session)
        snapshot = build_payload(basic_rows)
        write_payload(snapshot)
        saved_snapshot = json.loads(Path("data/krx_etf_listing_master.json").read_text(encoding="utf-8"))
        snapshot_validation = validate_listing_master_snapshot(saved_snapshot)
        report["primary_status"] = "retrieved_and_saved"
        report["primary_count"] = len(basic_rows)
        report["snapshot_saved"] = True
        report["snapshot_validation"] = snapshot_validation
    except Exception as exc:
        report["primary_status"] = "failed"
        report["primary_error"] = f"{type(exc).__name__}: {str(exc)[:300]}"

    # Always test the Finder independently, even if the primary source fails.
    try:
        finder_rows = fetch_krx_etf_finder(session=session)
        report["crosscheck_status"] = "retrieved"
        report["crosscheck_count"] = len(finder_rows)
    except Exception as exc:
        report["crosscheck_status"] = "failed"
        report["crosscheck_error"] = f"{type(exc).__name__}: {str(exc)[:300]}"

    if basic_rows is None or finder_rows is None:
        report["result"] = "partial_or_failed"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("::error::One or more KRX current-list sources could not be retrieved.")
        return 1

    comparison = compare_listing_masters(
        {"etfs": basic_rows},
        {"etfs": finder_rows},
    )
    basic_isin = {row["ticker"]: row["isin"] for row in basic_rows}
    finder_isin = {row["ticker"]: row["isin"] for row in finder_rows}
    common = set(basic_isin) & set(finder_isin)
    isin_mismatches = sorted(
        ticker for ticker in common if basic_isin[ticker] != finder_isin[ticker]
    )
    comparison["isin_mismatch_count"] = len(isin_mismatches)
    comparison["isin_mismatch_sample"] = isin_mismatches[:20]
    report["comparison"] = comparison
    report["result"] = (
        "matched"
        if comparison["status"] == "matched" and not isin_mismatches
        else "mismatch"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["result"] != "matched":
        print(
            "::error::KRX ETF basic-information and Finder current populations "
            "do not reconcile. Keep the DC ETF universe unconfirmed."
        )
        return 1
    print("::notice::KRX current ETF master sources retrieved and reconciled.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
