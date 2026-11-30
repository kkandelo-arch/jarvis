"""Common KRX ETF PDF holdings adapter for every domestic ETF brand.

Uses pykrx's KRX PDF endpoint. Never falls back to issuer-specific product IDs.
The caller controls the number of ETFs queried; do not sweep the whole universe.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from pykrx import stock


def fetch_krx_etf_holdings(ticker, lookback_days=10, today=None):
    """Return the latest non-empty KRX PDF for ticker as a normalized DataFrame."""
    code = str(ticker).strip().zfill(6)
    base = today or datetime.now(ZoneInfo("Asia/Seoul"))
    last_error = None
    for offset in range(max(1, int(lookback_days))):
        trade_date = (base - timedelta(days=offset)).strftime("%Y%m%d")
        try:
            frame = stock.get_etf_portfolio_deposit_file(code, trade_date)
            if frame is None or frame.empty:
                continue
            frame = frame.copy()
            amount_col = next((c for c in frame.columns
                               if str(c).replace(" ", "") in ("금액", "평가금액", "구성금액")), None)
            if amount_col is None:
                raise ValueError(f"KRX PDF 금액 컬럼 없음: {list(frame.columns)}")
            if amount_col != "금액":
                frame = frame.rename(columns={amount_col: "금액"})
            frame["금액"] = pd.to_numeric(
                frame["금액"].astype(str).str.replace(",", "", regex=False)
                .str.replace("원", "", regex=False).str.strip(),
                errors="coerce",
            )
            frame = frame[frame["금액"].notna() & (frame["금액"] >= 0)].copy()
            if frame.empty or float(frame["금액"].sum()) <= 0:
                continue
            frame.index = pd.Index(
                [str(x).strip().replace(".0", "").zfill(6)
                 if str(x).strip().replace(".0", "").isdigit()
                 else str(x).strip() for x in frame.index],
                name="티커",
            )
            frame.attrs.update({
                "source": "KRX PDF (pykrx)",
                "source_type": "KRX_PDF",
                "as_of": f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:]}",
                "full_list": True,
                "row_count": int(len(frame)),
            })
            return frame
        except Exception as exc:
            last_error = exc
    if last_error:
        print(f"[KRX PDF] {code}: 최근 {lookback_days}일 조회 실패 ({type(last_error).__name__})")
    return None
