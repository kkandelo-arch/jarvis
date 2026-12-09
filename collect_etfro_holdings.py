"""Collect machine-readable full ETF constituent snapshots from KG Zeroin ETFro.

The provider's items exclude cash. These records are third-party PDR/CU-basket
candidates, never issuer-confirmed FUND_HOLDINGS. Only KRX ETF master tickers
are queried. Incomplete disclosure remains explicitly incomplete.
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

MASTER = Path("data/etf_master_list.json")
OUTPUT = Path("data/etfro_holdings.json")
BASE = "https://etfro.com/etf/{}.json"
USER_AGENT = "DC-Jarvis-ETF-Research/1.0 (+https://github.com/kkandelo-arch/jarvis)"
WORKERS = 8  # conservative parallelism for the public provider endpoint
TIMEOUT = 15


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def fetch_one(meta):
    ticker = str(meta.get("ticker", "")).strip()
    if len(ticker) != 6 or not ticker.isascii() or not ticker.isalnum() or ticker.upper() != ticker:
        return ticker, {"status": "INVALID_TICKER", "ticker": ticker}
    request = Request(BASE.format(ticker), headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/json,text/plain,*/*",
    })
    last_error = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=TIMEOUT) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if str(payload.get("code", "")).zfill(6) != ticker:
                raise ValueError("response ticker mismatch")
            holdings = payload.get("holdings") or {}
            disclosure = holdings.get("disclosure") or {}
            items = holdings.get("items") or []
            count = holdings.get("count")
            disclosed = disclosure.get("disclosed")
            policy = disclosure.get("policy")
            limit = disclosure.get("limit")
            # ETFro count/disclosed count securities; unranked derivative rows are additional.
            security_items = [item for item in items if item.get("rank") is not None]
            full = (
                policy == "all"
                and limit is None
                and isinstance(count, int)
                and isinstance(disclosed, int)
                and count == disclosed == len(security_items)
            )
            rows = []
            for index, item in enumerate(items, 1):
                rows.append({
                    "rank": item.get("rank"),
                    "name": item.get("name"),
                    "name_ko": item.get("name_ko"),
                    "code": item.get("code") or item.get("symbol"),
                    "symbol": item.get("symbol"),
                    "weight_pct": item.get("weight_pct"),
                    "evaluation_price": item.get("evaluation_price"),
                    "unit1_cu_stocks": item.get("unit1_cu_stocks"),
                    "market": item.get("market"),
                    "is_derivative": item.get("rank") is None,
                })
            numeric_weights = [
                float(row["weight_pct"]) for row in rows
                if isinstance(row.get("weight_pct"), (int, float))
            ]
            return ticker, {
                "status": "OK" if full else "PARTIAL",
                "ticker": ticker,
                "name": payload.get("name"),
                "provider": payload.get("provider"),
                "as_of": str(holdings.get("as_of") or payload.get("as_of") or "") or None,
                "composition_type": "THIRD_PARTY_PDR_SECURITY_BASKET",
                "source_type": "ETFRO_JSON",
                "source_url": BASE.format(ticker),
                "disclosure_policy": policy,
                "disclosed_count": disclosed,
                "declared_count": count,
                "disclosure_limit": limit,
                "full_list": full,
                "row_count": len(rows),
                "weight_sum_pct": round(sum(numeric_weights), 10) if numeric_weights else None,
                "weight_coverage_count": len(numeric_weights),
                "rows": rows,
                "derivatives_count": (holdings.get("derivatives") or {}).get("count"),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        except HTTPError as exc:
            last_error = f"HTTP_{exc.code}"
            if exc.code == 404:
                break
        except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            last_error = type(exc).__name__ + ": " + str(exc)[:180]
        if attempt < 2:
            time.sleep(1.0 * (attempt + 1))
    return ticker, {"status": "UNAVAILABLE", "ticker": ticker, "error": last_error}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--limit", type=int, default=0, help="0 means all active ETF master rows")
    parser.add_argument("--tickers", default="", help="Optional comma-separated tickers for a focused refresh")
    parser.add_argument("--deadline-minutes", type=float, default=22, help="Stop waiting and save partial results after this many minutes (0 = no limit)")
    args = parser.parse_args()

    master = load_json(MASTER, {})
    etfs = master.get("etfs", [])
    if args.tickers:
        wanted = {x.strip() for x in args.tickers.split(",") if x.strip()}
        etfs = [item for item in etfs if item.get("ticker") in wanted]
    if args.limit > 0:
        etfs = etfs[:args.limit]

    previous = load_json(OUTPUT, {"records": {}})
    records = previous.get("records", {})
    results = []
    deadline = max(0.0, args.deadline_minutes) * 60
    stopped_early = False
    done_count = 0
    pool = ThreadPoolExecutor(max_workers=max(1, min(args.workers, 16)))
    futures = {pool.submit(fetch_one, item): item for item in etfs}
    try:
        for future in as_completed(futures, timeout=deadline or None):
            ticker, result = future.result()
            if ticker:
                # Preserve last good snapshot if today's provider endpoint is temporarily unavailable.
                if result.get("status") in ("OK", "PARTIAL"):
                    records[ticker] = result
                else:
                    old = records.get(ticker)
                    if old:
                        old["last_attempt_status"] = result.get("status")
                        old["last_attempt_error"] = result.get("error")
                        old["last_attempt_at"] = datetime.now(timezone.utc).isoformat()
                    else:
                        records[ticker] = result
            results.append(result)
            done_count += 1
            if done_count % 100 == 0 or done_count == len(futures):
                print(f"[progress] {done_count}/{len(futures)}", flush=True)
    except FuturesTimeout:
        stopped_early = True
        print(f"::warning::ETFro deadline {args.deadline_minutes} min reached: {done_count}/{len(futures)} done, saving partial results", flush=True)
    finally:
        pool.shutdown(wait=not stopped_early, cancel_futures=stopped_early)

    counts = {}
    for result in results:
        counts[result.get("status", "UNKNOWN")] = counts.get(result.get("status", "UNKNOWN"), 0) + 1
    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "universe_as_of": master.get("date_used"),
        "universe_count": len(master.get("etfs", [])),
        "queried_count": len(etfs),
        "provider": "KG제로인 ETFro",
        "provider_documentation": "https://etfro.com/about",
        "source_policy": "Third-party constituent data. Never classify as issuer-confirmed FUND_HOLDINGS. ETFro items exclude cash; derivatives may be separate unranked rows.",
        "counts_this_run": counts,
        "stopped_early": stopped_early,
        "records": records,
    }
    OUTPUT.parent.mkdir(exist_ok=True)
    temp = OUTPUT.with_suffix(".json.tmp")
    temp.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(OUTPUT)
    print(json.dumps({
        "universe": len(master.get("etfs", [])),
        "queried": len(etfs),
        "counts": counts,
        "stopped_early": stopped_early,
        "stored_records": len(records),
        "full_list_records": sum(1 for x in records.values() if x.get("full_list") is True),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
