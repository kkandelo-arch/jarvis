import re
import requests
from html import unescape

PAGES = {
    "RISE_0218J0": "https://www.riseetf.co.kr/prod/finderDetail/44K7",
    "TIGER_0183J0": "https://www.tigeretf.com/ko/product/search/detail/index.do?ksdFund=KR70183J0002&otherPage=asset",
    "ETFRO_0183J0": "https://etfro.com/etf/0183J0",
    "ETFRO_0218J0": "https://etfro.com/etf/0218J0",
}
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}
for label, url in PAGES.items():
    print(f"\\n===== {label} =====", flush=True)
    try:
        response = requests.get(url, headers=headers, timeout=(5, 8))
        html = response.text or ""
        print("status=", response.status_code, "final_url=", response.url, "bytes=", len(response.content), flush=True)
        title = re.search(r"<title[^>]*>(.*?)</title>", html[:50000], re.I | re.S)
        print("title=", unescape(title.group(1)[:200]) if title else "(none)", flush=True)
        scripts = re.findall(r'<script[^>]+src=["\']([^"\']+)', html, re.I)
        print("scripts=", [unescape(x)[:200] for x in scripts[:25]], flush=True)
        for term in ("구성종목", "보유비중", "COMPST_RTO", "holdings", "excel", "download", "ajax", "pdf"):
            pos = html.lower().find(term.lower())
            if pos >= 0:
                snippet = re.sub(r"\\s+", " ", unescape(html[max(0, pos - 250):pos + 700]))
                print("SNIP", term, snippet[:950], flush=True)
    except Exception as exc:
        print("ERROR", type(exc).__name__, str(exc)[:300], flush=True)
