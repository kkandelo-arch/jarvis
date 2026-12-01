"""Build ETF-by-ETF holdings source coverage and issuer-fallback queue."""
import json
from datetime import datetime, timezone
from pathlib import Path

MASTER = Path("data/etf_master_list.json")
CACHE = Path("data/etf_holdings_cache.json")
OUTPUT = Path("data/etf_holdings_coverage.json")


def main():
    master = json.loads(MASTER.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {"holdings": {}}
    holdings = cache.get("holdings", {})
    rows = []
    counts = {"actual_fund_holdings": 0, "cu_basket_only": 0, "partial_or_stale": 0, "not_collected": 0}
    for etf in master.get("etfs", []):
        ticker = str(etf.get("ticker") or "").strip()
        entry = holdings.get(ticker)
        if not entry:
            status = "NOT_COLLECTED"
            counts["not_collected"] += 1
        elif str(entry.get("composition_type") or "").upper() in {
            "FUND_HOLDINGS", "ACTUAL_FUND_HOLDINGS", "OFFICIAL_FUND_HOLDINGS", "ISSUER_HOLDINGS"
        } and entry.get("full_list") is True and float(entry.get("weight_coverage_pct") or 0) >= 99:
            status = "ACTUAL_FUND_HOLDINGS_COMPLETE"
            counts["actual_fund_holdings"] += 1
        elif str(entry.get("composition_type") or "").upper() == "CU_BASKET":
            status = "CU_BASKET_ONLY_ISSUER_CHECK_REQUIRED"
            counts["cu_basket_only"] += 1
        else:
            status = "PARTIAL_OR_UNVERIFIED_ISSUER_CHECK_REQUIRED"
            counts["partial_or_stale"] += 1
        rows.append({
            "ticker": ticker,
            "name": etf.get("name"),
            "brand": etf.get("brand"),
            "status": status,
            "source": entry.get("source") if entry else None,
            "source_type": entry.get("source_type") if entry else None,
            "composition_type": entry.get("composition_type") if entry else None,
            "as_of": entry.get("as_of") if entry else None,
            "full_list": entry.get("full_list") if entry else False,
            "row_count": entry.get("row_count", len(entry.get("items", []))) if entry else 0,
            "weight_coverage_pct": entry.get("weight_coverage_pct", 0) if entry else 0,
            "issuer_supplement_required": status != "ACTUAL_FUND_HOLDINGS_COMPLETE",
        })
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "universe_as_of": master.get("date_used"),
        "universe_count": len(rows),
        "cached_holdings_count": len(holdings),
        "counts": counts,
        "issuer_supplement_queue_count": sum(x["issuer_supplement_required"] for x in rows),
        "rows": rows,
    }
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("universe_count", "cached_holdings_count", "counts", "issuer_supplement_queue_count")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
