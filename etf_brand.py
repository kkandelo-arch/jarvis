"""ETF brand classification derived from the official KRX ETF name master.

Brand is metadata for grouping and source routing only; it is not a substitute
for the official issuer identity or holdings data.
"""
import re

# Prefixes observed in KRX's complete ETF master. Keep unknown labels visible
# rather than silently assigning them to a known manager.
KNOWN_BRANDS = (
    "에셋플러스", "아이엠에셋", "마이티", "더제이", "KIWOOM", "HANARO",
    "KoAct", "TIGER", "KODEX", "RISE", "SOL", "PLUS", "ACE", "TIME",
    "1Q", "WON", "FOCUS", "HK", "BNK", "IBK", "MIDAS", "파워",
    "UNICORN", "DAISHIN", "DS", "TREX", "TRUSTON", "KCGI",
)
_PREFIXES = tuple(sorted(KNOWN_BRANDS, key=len, reverse=True))


def classify_etf_brand(name):
    """Return a recognized brand prefix, or '기타/미분류' without guessing."""
    normalized = re.sub(r"\\s+", " ", str(name or "")).strip()
    for brand in _PREFIXES:
        if normalized == brand or normalized.startswith(brand + " "):
            return brand
    return "기타/미분류"


def enrich_etf_master(etfs):
    """Add normalized brand metadata while preserving KRX ticker/name values."""
    enriched = []
    for item in etfs:
        row = dict(item)
        row["brand"] = classify_etf_brand(row.get("name"))
        enriched.append(row)
    return enriched


def summarize_brands(etfs):
    counts = {}
    for item in etfs:
        brand = item.get("brand") or classify_etf_brand(item.get("name"))
        counts[brand] = counts.get(brand, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))
