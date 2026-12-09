"""Collect official KRX ETF daily history for the full listed market.

This is a market-data cache warm-up only. It does not classify any ETF as DC eligible
and does not produce investment decisions.
"""
import json
import os
import statistics
from datetime import datetime, timezone
from pathlib import Path


MASTER_PATH = Path("data/etf_master_list.json")
MANIFEST_PATH = Path("data/etf_market_history_manifest.json")
LOOKBACK_DAYS = 380


def build_manifest(master, histories, now=None):
    etfs = master.get("etfs") or []
    target_date = str(master.get("date_used") or "").strip()
    if len(target_date) == 8 and target_date.isdigit():
        target_date = f"{target_date[:4]}-{target_date[4:6]}-{target_date[6:]}"
    latest_dates = {}
    start_dates = {}
    row_counts = {}
    for ticker, frame in histories.items():
        if frame is not None and not frame.empty:
            key = str(ticker)
            latest_dates[key] = str(frame.index.max().date())
            start_dates[key] = str(frame.index.min().date())
            row_counts[key] = int(len(frame))
    matched = sum(1 for value in latest_dates.values() if value == target_date)
    coverage = round(matched / len(etfs) * 100, 2) if etfs else 0.0
    row_values = list(row_counts.values())
    start_values = list(start_dates.values())
    return {
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "source": "KRX Open API etf_bydd_trd",
        "universe_scope": "all_krx_listed_etfs_for_market_data_only",
        "not_dc_eligibility_source": True,
        "master_as_of": target_date,
        "listed_etf_count": len(etfs),
        "history_lookback_calendar_days": LOOKBACK_DAYS,
        "history_ticker_count": len(latest_dates),
        "history_start_date_earliest": min(start_values) if start_values else None,
        "history_start_date_latest": max(start_values) if start_values else None,
        "history_row_count_min": min(row_values) if row_values else 0,
        "history_row_count_median": statistics.median(row_values) if row_values else 0,
        "history_row_count_max": max(row_values) if row_values else 0,
        "latest_market_date_coverage_pct": coverage,
        "latest_market_date_matched_count": matched,
        "latest_market_date_missing_count": max(0, len(etfs) - matched),
        "status": "normal" if coverage >= 95 else "partial",
        "latest_date_by_ticker": latest_dates,
        "history_start_date_by_ticker": start_dates,
        "history_row_count_by_ticker": row_counts,
        "note": "전체 상장 ETF의 원시 시장데이터 사전수집 결과이며 DC 거래 적격 여부를 의미하지 않습니다.",
    }


def main():
    from etf_discovery import load_etf_market_history

    if not MASTER_PATH.exists():
        raise SystemExit("KRX ETF master is missing; run build_etf_master_list.py first.")
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    tickers = [str(x.get("ticker")) for x in master.get("etfs", []) if x.get("ticker")]
    if not tickers:
        raise SystemExit("KRX ETF master contains no tickers.")
    histories = load_etf_market_history(tickers, lookback_days=LOOKBACK_DAYS)
    manifest = build_manifest(master, histories)
    if manifest["history_ticker_count"] == 0:
        raise SystemExit("No ETF history was collected; previous manifest is preserved.")
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, MANIFEST_PATH)
    print(json.dumps({k: v for k, v in manifest.items()
                      if k not in {"latest_date_by_ticker", "history_start_date_by_ticker", "history_row_count_by_ticker"}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
