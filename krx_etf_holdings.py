"""Authenticated KRX ETF PDF adapter with explicit ticker-to-ISIN diagnostics."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from pykrx.website.comm.webio import get_session
from pykrx.website.krx.etx.core import PDF
from pykrx.website.krx.etx.ticker import get_etx_isin


def _ensure_krx_login():
    """Require the maintained upstream pykrx KRX session before querying PDFs."""
    session = get_session()
    if session is None:
        raise RuntimeError(
            "KRX 인증 세션이 없습니다. GitHub Actions의 KRX_ID/KRX_PW와 로그인 응답을 확인해야 합니다."
        )
    if not getattr(session, "is_authenticated", False):
        raise RuntimeError("KRX 로그인 세션이 인증 완료 상태가 아닙니다.")
    if hasattr(session, "is_valid") and not session.is_valid(buffer_seconds=0):
        raise RuntimeError("KRX 로그인 세션이 만료되었습니다.")
    # pykrx's PDF POST path does not set a request timeout. Bound each call so
    # one stalled KRX response cannot hold the scheduled refresh indefinitely.
    http_session = getattr(session, "session", None)
    if http_session is not None and not getattr(http_session, "_jarvis_timeout_wrapped", False):
        original_request = http_session.request
        def request_with_timeout(method, url, **kwargs):
            kwargs.setdefault("timeout", 15)
            return original_request(method, url, **kwargs)
        http_session.request = request_with_timeout
        http_session._jarvis_timeout_wrapped = True
    return session


def fetch_krx_etf_holdings(ticker, lookback_days=10, today=None, return_diagnostics=False):
    """Return the latest raw KRX PDF and distinguish code mapping from missing PDFs."""
    code = str(ticker).strip()
    if not code:
        raise ValueError("ETF ticker is required")
    _ensure_krx_login()

    try:
        isin = get_etx_isin(code)
        if not isin or not str(isin).strip():
            raise ValueError("빈 ISIN")
    except Exception as exc:
        raise RuntimeError(
            f"KRX ETF 종목코드 매핑 실패: ticker={code}, "
            f"{type(exc).__name__}: {str(exc)[:180]}"
        ) from exc

    base = today or datetime.now(ZoneInfo("Asia/Seoul"))
    errors, empty_dates, attempted_dates = [], [], []
    pdf_api = PDF()
    for offset in range(max(1, int(lookback_days))):
        trade_date = (base - timedelta(days=offset)).strftime("%Y%m%d")
        attempted_dates.append(trade_date)
        try:
            # Call the raw PDF endpoint directly. stock.get_etf_portfolio_deposit_file
            # wraps this in dataframe_empty_handler, which masks mapping/API errors
            # as an ordinary empty DataFrame.
            frame = pdf_api.fetch(trade_date, str(isin))
            if frame is None or frame.empty:
                empty_dates.append(trade_date)
                continue
            frame = frame.copy()
            rename_map = {
                "COMPST_ISU_NM": "구성종목명",
                "COMPST_ISU_CU1_SHRS": "계약수",
                "COMPST_ISU_CD": "티커",
                "VALU_AMT": "금액",
                "COMPST_AMT": "시가총액",
                "COMPST_RTO": "비중",
            }
            frame = frame.rename(columns={k: v for k, v in rename_map.items() if k in frame.columns})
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
            if "티커" in frame.columns:
                frame["티커"] = frame["티커"].astype(str).str.strip().map(
                    lambda x: x[3:9] if len(x) > 6 else x
                )
                frame = frame.set_index("티커")
            frame.index = pd.Index(
                [str(x).strip().replace(".0", "").zfill(6)
                 if str(x).strip().replace(".0", "").isdigit()
                 else str(x).strip() for x in frame.index],
                name="티커",
            )
            frame.attrs.update({
                "source": "KRX PDF (authenticated raw endpoint)",
                "source_type": "KRX_PDF",
                "as_of": f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:]}",
                "full_list": True,
                "row_count": int(len(frame)),
                "etf_isin": str(isin),
            })
            diagnostics = {
                "auth": "authenticated",
                "ticker_mapping": "matched",
                "etf_isin": str(isin),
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
        "auth": "authenticated",
        "ticker_mapping": "matched",
        "etf_isin": str(isin),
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
