"""Live KRX PDF smoke test across ETF brands; deliberately limited to 10 samples."""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from krx_etf_holdings import fetch_krx_etf_holdings, latest_etf_trading_dates

SAMPLES = [
    ("069500", "KODEX 200", "KODEX"),
    ("102110", "TIGER 200", "TIGER"),
    ("148020", "RISE 200", "RISE"),
    ("0177X0", "ACE K휴머노이드로봇산업TOP2+", "ACE"),
    ("455850", "SOL AI반도체소부장", "SOL"),
    ("421320", "PLUS 우주항공", "PLUS"),
    ("395270", "HANARO Fn K-반도체", "HANARO"),
    ("0182R0", "1Q K반도체TOP2+", "1Q"),
    ("410870", "TIME K컬처액티브", "TIME"),
    ("200250", "KIWOOM 인도Nifty50(합성)", "KIWOOM"),
]


def _optional_float(value):
    cleaned = str(value).strip().replace(",", "")
    if cleaned.lower() in ("", "-", "nan", "none", "null"):
        return None
    try:
        return float(cleaned)
    except (TypeError, ValueError):
        return None


def main():
    results = []
    trade_dates = latest_etf_trading_dates([x[0] for x in SAMPLES])
    for ticker, name, brand in SAMPLES:
        frame, diagnostics = fetch_krx_etf_holdings(
            ticker, trade_date=trade_dates.get(ticker), return_diagnostics=True
        )
        if frame is None or frame.empty:
            results.append({"ticker": ticker, "name": name, "brand": brand, "status": "조회실패", "diagnostics": diagnostics})
            continue
        results.append({
            "ticker": ticker, "name": name, "brand": brand, "status": "성공",
            "as_of": frame.attrs["as_of"], "row_count": len(frame),
            "weight_sum": round(sum(x[1] for x in items), 6),
        })
        time.sleep(0.4)
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "KRX Data Marketplace PDF (authenticated)", "scope": "10개 운용사 브랜드 표본",
        "tested": len(results), "success": sum(x["status"] == "성공" for x in results),
        "failed": sum(x["status"] != "성공" for x in results), "results": results,
    }
    Path("data").mkdir(exist_ok=True)
    Path("data/test_etf_holdings.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
