"""Official issuer holdings-page fallback for ETFs whose KRX/pykrx PDF lookup fails."""
import re
from io import StringIO

import pandas as pd
import requests

# RISE 공식 상품 페이지의 '구성종목(PDF)' 표를 사용한다.
# 비-www 호스트를 우선 사용하고, 접속 실패 시 www 호스트를 재시도한다.
RISE_PRODUCT_IDS = {
    "0218J0": "44K7",
    "460660": "44E6",
    "475350": "44G1",
    "498610": "44H4",
}
ISSUER_PAGES = {
    ticker: (
        f"https://riseetf.co.kr/prod/finderDetail/{product_id}",
        f"https://www.riseetf.co.kr/prod/finderDetail/{product_id}",
    )
    for ticker, product_id in RISE_PRODUCT_IDS.items()
}


def _parse_holdings_table(html):
    tables = pd.read_html(StringIO(html))
    for table in tables:
        code_col = next((c for c in table.columns if "종목코드" in str(c).replace(" ", "")), None)
        value_col = next((c for c in table.columns if "평가금액" in str(c).replace(" ", "")), None)
        weight_col = next((c for c in table.columns if "보유비중" in str(c).replace(" ", "")), None)
        name_col = next((c for c in table.columns if "종목명" in str(c).replace(" ", "")), None)
        if code_col is None or value_col is None or weight_col is None:
            continue
        rows = []
        for _, row in table.iterrows():
            code = str(row[code_col]).strip()
            if not code or code.lower() == "nan" or code.startswith("CASH"):
                continue
            try:
                value = float(str(row[value_col]).replace(",", "").replace("원", "").strip())
                weight = float(str(row[weight_col]).replace(",", "").replace("%", "").strip())
            except (TypeError, ValueError):
                continue
            if value <= 0 or weight <= 0:
                continue
            rows.append({
                "code": code,
                "name": str(row[name_col]).strip() if name_col is not None else code,
                "value": value,
                "weight": weight / 100,
            })
        if rows:
            return pd.DataFrame(rows).set_index("code")
    return None


def get_issuer_holdings(ticker):
    urls = ISSUER_PAGES.get(str(ticker))
    if not urls:
        return None, None
    if isinstance(urls, str):
        urls = (urls,)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    }
    last_error = None
    for url in urls:
        try:
            response = requests.get(url, headers=headers, timeout=12)
            response.raise_for_status()
            html = response.text
            frame = _parse_holdings_table(html)
            if frame is None or frame.empty:
                continue
            dates = re.findall(r"20\d{2}[-.]\d{2}[-.]\d{2}", html)
            as_of = dates[0].replace(".", "-") if dates else None
            frame["금액"] = frame["value"]
            frame.attrs["source"] = "RISE 공식 구성종목"
            frame.attrs["as_of"] = as_of
            return as_of, frame
        except Exception as exc:
            last_error = exc
    if last_error:
        raise last_error
    return None, None
