import re
import requests
from html import unescape

PAGES = {
    "RISE_0218J0": "https://www.riseetf.co.kr/prod/finderDetail/44K7",
    "TIGER_0183J0": "https://www.tigeretf.com/ko/product/search/detail/index.do?ksdFund=KR70183J0002&otherPage=asset",
}

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
})
for label, url in PAGES.items():
    print(f"\\n===== {label} =====")
    try:
        response = session.get(url, timeout=20)
        html = response.text or ""
        print("status=", response.status_code, "final_url=", response.url, "bytes=", len(response.content))
        print("title=", (re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S) or [None, ""])[1][:200])
        for pattern in (r"<script[^>]+src=[\"']([^\"']+)", r"<form[^>]+action=[\"']([^\"']+)", r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>[^<]*(?:엑셀|다운로드|구성종목|PDF)"):
            values = re.findall(pattern, html, re.I | re.S)
            print("MATCH", pattern[:24], [unescape(x)[:300] for x in values[:30]])
        for term in ("구성종목", "보유비중", "COMPST_RTO", "holdings", "excel", "download", "ajax", "pdf"):
            pos = html.lower().find(term.lower())
            if pos >= 0:
                print("SNIP", term, re.sub(r"\\s+", " ", unescape(html[max(0,pos-350):pos+900]))[:1250])
    except Exception as exc:
        print("ERROR", type(exc).__name__, str(exc)[:500])
