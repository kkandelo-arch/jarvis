import re
import requests
from html import unescape

PAGES = {
    # 실제 보유 ETF 및 1차 매수 검토 후보에 해당하는 공식 운용사 페이지만 검사한다.
    "TIGER_0183J0": "https://www.tigeretf.com/ko/product/search/detail/index.do?ksdFund=KR70183J0002&otherPage=asset",
    "RISE_0218J0": "https://www.riseetf.co.kr/prod/finderDetail/44K7",
    "SOL_0207G0": "https://www.soletf.com/ko/fund/etf/211116",
    "PLUS_421320": "https://www.plusetf.co.kr/product/detail?n=006344",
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
        for term in ("구성종목", "보유비중", "COMPST_RTO", "holdings", "excel", "download", "ajax", "pdf", "portfolio", "asset", "fund"):
            pos = html.lower().find(term.lower())
            if pos >= 0:
                snippet = re.sub(r"\\s+", " ", unescape(html[max(0, pos - 250):pos + 700]))
                print("SNIP", term, snippet[:950], flush=True)
    except Exception as exc:
        print("ERROR", type(exc).__name__, str(exc)[:300], flush=True)
