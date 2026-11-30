"""SEC EDGAR XBRL company-facts adapter for non-Korean ETF constituents.

Uses SEC's public company_tickers.json and companyfacts endpoints. No API key is
required; requests identify this application with a descriptive User-Agent.
"""
from datetime import datetime, timezone
import requests

SEC_HEADERS = {"User-Agent": "DCJarvis research contact: public-data-use"}
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
_TICKER_MAP = None
_FACT_CACHE = {}
ISIN_TO_TICKER = {
    "US84615Q1031": "SPCX",  # Space Exploration Technologies Corp.
    "US88160R1014": "TSLA",  # Tesla Inc.
}

FACT_ALIASES = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity"],
    "current_assets": ["AssetsCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "operating_cashflow": ["NetCashProvidedByUsedInOperatingActivities"],
}


def normalize_us_security_identifier(identifier):
    value = str(identifier or "").strip().upper()
    return ISIN_TO_TICKER.get(value, value)


def ticker_map():
    global _TICKER_MAP
    if _TICKER_MAP is None:
        response = requests.get(TICKERS_URL, headers=SEC_HEADERS, timeout=30)
        response.raise_for_status()
        payload = response.json()
        _TICKER_MAP = {
            str(item.get("ticker", "")).upper(): str(item.get("cik_str", "")).zfill(10)
            for item in payload.values() if item.get("ticker") and item.get("cik_str")
        }
        # Explicit issuer mapping protects against a delayed SEC ticker directory refresh.
        _TICKER_MAP.setdefault("SPCX", "0001181412")
    return _TICKER_MAP


def _facts_for(cik):
    if cik not in _FACT_CACHE:
        response = requests.get(FACTS_URL.format(cik=cik), headers=SEC_HEADERS, timeout=30)
        response.raise_for_status()
        _FACT_CACHE[cik] = response.json()
    return _FACT_CACHE[cik]


def _unit_values(company_facts, aliases):
    facts = company_facts.get("facts", {})
    for taxonomy in ("us-gaap", "dei"):
        tax = facts.get(taxonomy, {})
        for name in aliases:
            item = tax.get(name)
            if not item:
                continue
            units = item.get("units", {})
            values = next(iter(units.values()), [])
            if values:
                return values
    return []


def _latest_frame(values, frame, annual=False):
    rows = []
    for item in values:
        if item.get("frame") == frame:
            rows.append(item)
    if rows:
        return sorted(rows, key=lambda x: x.get("filed", ""))[-1]
    return None


def get_sec_company_quality(ticker):
    """Return a score from comparable SEC quarterly XBRL facts, or None.

    The latest quarter is selected by an actual SEC frame (CYxxxxQn), and the
    comparison uses the same quarter one year earlier. Filing date is SEC's
    filed field, not the accounting period end.
    """
    ticker = str(ticker or "").strip().upper()
    ticker = ISIN_TO_TICKER.get(ticker, ticker)
    if not ticker or not ticker.isalpha():
        return None
    try:
        cik = ticker_map().get(ticker)
        if not cik:
            return None
        company = _facts_for(cik)
        facts = {}
        for key, aliases in FACT_ALIASES.items():
            values = _unit_values(company, aliases)
            frames = sorted({v.get("frame", "") for v in values if v.get("frame", "").startswith("CY") and "Q" in v.get("frame", "")})
            facts[key] = (values, frames)
        common = set(facts["revenue"][1]) & set(facts["operating_income"][1])
        if not common:
            return None
        current_frame = max(common)
        year = int(current_frame[2:6])
        prior_frame = f"CY{year-1}{current_frame[6:]}"
        selected = {}
        for key, (values, _) in facts.items():
            current = _latest_frame(values, current_frame)
            prior = _latest_frame(values, prior_frame)
            selected[key] = (current, prior)
        revenue, revenue_prev = selected["revenue"]
        operating, operating_prev = selected["operating_income"]
        if not revenue or not operating or not revenue.get("val") or not revenue_prev:
            return None
        rev_growth = (revenue["val"] / revenue_prev["val"] - 1) * 100 if revenue_prev.get("val") else None
        op_growth = (operating["val"] / operating_prev["val"] - 1) * 100 if operating_prev and operating_prev.get("val") else None
        margin = operating["val"] / revenue["val"] * 100
        score_parts = []
        if rev_growth is not None:
            score_parts.append(max(0, min(100, (max(-30, min(50, rev_growth)) + 30) / 80 * 100)))
        if op_growth is not None:
            score_parts.append(max(0, min(100, (max(-30, min(50, op_growth)) + 30) / 80 * 100)))
        if -100 <= margin <= 200:
            score_parts.append(max(0, min(100, max(0, min(30, margin)) / 30 * 100)))
        if len(score_parts) < 2:
            return None
        filing_dates = [x.get("filed") for pair in selected.values() for x in pair if x and x.get("filed")]
        filed = max(filing_dates) if filing_dates else None
        age = (datetime.now(timezone.utc).date() - datetime.strptime(filed, "%Y-%m-%d").date()).days if filed else None
        fresh = age is not None and 0 <= age <= 180
        return {
            "financial_quality_score": round(sum(score_parts) / len(score_parts)),
            "smart_score": round(sum(score_parts) / len(score_parts)),
            "source": "SEC Company Facts (US-GAAP XBRL)",
            "source_period": f"{current_frame} (YoY)",
            "filing_date": filed.replace("-", "") if filed else None,
            "data_age_days": age,
            "fresh_for_scoring": fresh,
            "freshness_status": "신선" if fresh else "오래된 자료/공시일 확인 필요",
            "metrics": {
                "revenue_growth_pct": round(rev_growth, 2) if rev_growth is not None else None,
                "operating_profit_growth_pct": round(op_growth, 2) if op_growth is not None else None,
                "operating_margin_pct": round(margin, 2),
            },
        }
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        print(f"[SEC] {ticker} 조회 실패: {exc}")
        return None
