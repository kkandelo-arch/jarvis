"""Authenticated KRX ETF PDF adapter shared by every domestic ETF brand."""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from pykrxauth import login, stock

_KRX_LOGIN_DONE = False


def _ensure_krx_login():
    global _KRX_LOGIN_DONE
    if _KRX_LOGIN_DONE:
        return
    if not os.getenv("KRX_ID") or not os.getenv("KRX_PW"):
        raise RuntimeError("KRX_ID/KRX_PW 인증정보가 없어 KRX PDF를 조회할 수 없습니다.")
    if not login(os.getenv("KRX_ID"), os.getenv("KRX_PW")):
        raise RuntimeError("KRX 로그인 실패: 계정 인증 또는 로그인 응답을 확인해야 합니다.")
    _KRX_LOGIN_DONE = True


def fetch_krx_etf_holdings(ticker, lookback_days=10, today=None, return_diagnostics=False):
    """Return the latest KRX PDF; optionally return per-date diagnostics."""
    code = str(ticker).strip()
    if not code:
        raise ValueError("ETF ticker is required")
    _ensure_krx_login()
    base = today or datetime.now(ZoneInfo("Asia/Seoul"))
    errors, empty_dates, attempted_dates = [], [], []
    for offset in range(max(1, int(lookback_days))):
        trade_date = (base - timedelta(days=offset)).strftime("%Y%m%d")
        attempted_dates.append(trade_date)
        try:
            frame = stock.get_etf_portfolio_deposit_file(code, trade_date)
            if frame is None or frame.empty:
                empty_dates.append(trade_date)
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
                .str.replace("원", "", regex=False).str.strip(), errors="coerce"
            )
            frame = frame[frame["금액"].notna() & (frame["금액"] >= 0)].copy()
            if frame.empty or float(frame["금액"].sum()) <= 0:
                empty_dates.append(trade_date)
                continue
            frame.index = pd.Index(
                [str(x).strip().replace(".0", "").zfill(6)
                 if str(x).strip().replace(".0", "").isdigit()
                 else str(x).strip() for x in frame.index],
                name="티커",
            )
            frame.attrs.update({
                "source": "KRX PDF (authenticated pykrxauth)",
                "source_type": "KRX_PDF",
                "as_of": f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:]}",
                "full_list": True,
                "row_count": int(len(frame)),
            })
            diagnostics = {
                "attempted_dates": attempted_dates,
                "empty_dates": empty_dates,
                "error_count": len(errors),
            }
            return (frame, diagnostics) if return_diagnostics else frame
        except Exception as exc:
            errors.append({
                "date": trade_date,
                "type": type(exc).__name__,
                "message": str(exc)[:240],
            })
    diagnostics = {
        "attempted_dates": attempted_dates,
        "empty_dates": empty_dates,
        "errors": errors[-3:],
        "error_count": len(errors),
    }
    if return_diagnostics:
        return None, diagnostics
    if errors and not empty_dates:
        last = errors[-1]
        raise RuntimeError(f"KRX PDF 조회 실패 {code}: {last['type']} {last['message']}")
    return None
