"""Official issuer holdings-page fallback for ETFs whose KRX/pykrx PDF lookup fails."""
import re
import pandas as pd
import requests
from io import StringIO

ISSUER_PAGES = {
    "0218J0": "https://www.riseetf.co.kr/prod/finderDetail/44K7",
}

def get_issuer_holdings(ticker):
    url = ISSUER_PAGES.get(str(ticker))
    if not url:
        return None, None
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 DCJarvis"}, timeout=25)
    response.raise_for_status()
    html = response.text
    tables = pd.read_html(StringIO(html))
    for table in tables:
        cols = [str(c).replace(" ", "") for c in table.columns]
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
            rows.append({"code": code, "name": str(row[name_col]).strip() if name_col is not None else code,
                         "value": value, "weight": weight / 100})
        if rows:
            dates = re.findall(r"20\\d{2}[-.]\\d{2}[-.]\\d{2}", html)
            as_of = dates[-1].replace(".", "-") if dates else None
            frame = pd.DataFrame(rows).set_index("code")
            frame["금액"] = frame["value"]
            frame["name"] = frame["name"]
            return as_of, frame
    return None, None
