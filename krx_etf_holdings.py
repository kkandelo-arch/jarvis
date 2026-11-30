"""Authenticated KRX ETF PDF adapter using official ETF listing date and trading dates."""
from datetime import datetime
import json
from zoneinfo import ZoneInfo

import pandas as pd
from pykrx.website.comm.webio import get_session
from pykrx.website.krx.etx.core import (
    ETF_전종목기본종목,
    PDF,
    개별종목시세_ETF,
)
from pykrx.website.krx.etx.ticker import get_etx_isin


def _ensure_krx_login():
    session = get_session()
    if session is None:
        raise RuntimeError("KRX 인증 세션이 없습니다. GitHub Actions의 KRX_ID/KRX_PW를 확인해야 합니다.")
    if not getattr(session, "is_authenticated", False):
        raise RuntimeError("KRX 로그인 세션이 인증 완료 상태가 아닙니다.")
    if hasattr(session, "is_valid") and not session.is_valid(buffer_seconds=0):
        raise RuntimeError("KRX 로그인 세션이 만료되었습니다.")
    http_session = getattr(session, "session", None)
    if http_session is not None and not getattr(http_session, "_jarvis_timeout_wrapped", False):
        original_request = http_session.request
        def request_with_timeout(method, url, **kwargs):
            kwargs.setdefault("timeout", 15)
            return original_request(method, url, **kwargs)
        http_session.request = request_with_timeout
        http_session._jarvis_timeout_wrapped = True
    return session


def _listing_and_trading_dates(ticker, isin, end_date):
    """Get LIST_DD from KRX ETF master and actual trading dates since listing."""
    master = ETF_전종목기본종목().fetch()
    code_col = "ISU_SRT_CD"
    listing_col = "LIST_DD"
    if master is None or master.empty or code_col not in master.columns or listing_col not in master.columns:
        raise RuntimeError("KRX ETF 기본정보에서 상장일(LIST_DD)을 확인할 수 없습니다.")
    matched = master[master[code_col].astype(str).str.strip() == str(ticker)]
    if matched.empty:
        raise RuntimeError(f"KRX ETF 기본정보에 종목코드가 없습니다: {ticker}")
    listing_raw = str(matched.iloc[0][listing_col]).strip()
    listing_date = pd.to_datetime(listing_raw, errors="coerce")
    if pd.isna(listing_date):
        raise RuntimeError(f"KRX ETF 상장일 형식 오류: {ticker} / {listing_raw}")
    start_date = listing_date.strftime("%Y%m%d")
    price_history = 개별종목시세_ETF().fetch(start_date, end_date, isin)
    if price_history is None or price_history.empty or "TRD_DD" not in price_history.columns:
        # Listing day is still a valid first PDF date to probe if the history endpoint is empty.
        dates = [start_date]
    else:
        dates = []
        for value in price_history["TRD_DD"].dropna().tolist():
            parsed = pd.to_datetime(str(value), errors="coerce")
            if not pd.isna(parsed):
                dates.append(parsed.strftime("%Y%m%d"))
        dates = sorted(set(dates), reverse=True)
        if not dates:
            dates = [start_date]
    # Rebalance-aware retrieval: query newest sessions first, then concentrate historical
    # checks around each calendar month-end (the common index/ETF rebalance
    # window). If those dates have no PDF, retain the full listing-to-current
    # fallback so irregular/month-internal changes are not silently missed.
    if len(dates) > 5:
        recent = dates[:5]
        month_end_candidates = []
        parsed_dates = [(value, pd.to_datetime(value, format="%Y%m%d", errors="coerce")) for value in dates]
        valid = [(value, parsed) for value, parsed in parsed_dates if not pd.isna(parsed)]
        if valid:
            first_month = min(parsed for _, parsed in valid).to_period("M")
            last_month = max(parsed for _, parsed in valid).to_period("M")
            month = first_month
            while month <= last_month:
                month_end = month.to_timestamp(how="end").normalize()
                nearby = [(value, parsed) for value, parsed in valid if abs((parsed - month_end).days) <= 4]
                before = [item for item in nearby if item[1] <= month_end]
                after = [item for item in nearby if item[1] > month_end]
                if before:
                    month_end_candidates.append(max(before, key=lambda item: item[1])[0])
                if after:
                    month_end_candidates.append(min(after, key=lambda item: item[1])[0])
                month += 1
        prioritized = []
        for value in recent + sorted(set(month_end_candidates), reverse=True) + dates:
            if value not in prioritized:
                prioritized.append(value)
        dates = prioritized
    return start_date, dates


def fetch_krx_etf_holdings(ticker, lookback_days=None, today=None, return_diagnostics=False):
    """Fetch latest available PDF, searching actual ETF trading dates back to LIST_DD."""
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
            f"KRX ETF 종목코드 매핑 실패: ticker={code}, {type(exc).__name__}: {str(exc)[:180]}"
        ) from exc

    base = today or datetime.now(ZoneInfo("Asia/Seoul"))
    end_date = base.strftime("%Y%m%d")
    listing_date, trading_dates = _listing_and_trading_dates(code, str(isin), end_date)
    attempted_dates, empty_dates, errors = [], [], []
    pdf_api = PDF()
    # Capture malformed KRX responses and stop futile historical scans.
    def _read_pdf_with_diagnostics(**params):
        params.update(bld=pdf_api.bld)
        session = get_session()
        if session is None:
            raise RuntimeError("KRX 인증 세션이 없습니다.")
        headers = session.get_headers()
        headers.update(pdf_api.headers)
        response = session.session.post(pdf_api.url, headers=headers, data=params, timeout=15)
        try:
            return response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            body = (response.text or "").replace("\\r", " ").replace("\\n", " ")[:500]
            raise RuntimeError(
                "KRX JSON 응답 오류: "
                f"HTTP {response.status_code}, "
                f"content-type={response.headers.get('Content-Type', '')}, "
                f"body={body}"
            ) from exc

    pdf_api.read = _read_pdf_with_diagnostics
    for trade_date in trading_dates:
        attempted_dates.append(trade_date)
        try:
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
                "listing_date": listing_date,
                "full_list": True,
                "row_count": int(len(frame)),
                "etf_isin": str(isin),
            })
            diagnostics = {
                "auth": "authenticated",
                "ticker_mapping": "matched",
                "etf_isin": str(isin),
                "listing_date": listing_date,
                "trading_days_checked": len(attempted_dates),
                "attempted_dates": attempted_dates[-20:],
                "empty_dates_count": len(empty_dates),
                "error_count": len(errors),
            }
            return (frame, diagnostics) if return_diagnostics else frame
        except Exception as exc:
            errors.append({"date": trade_date, "type": type(exc).__name__, "message": str(exc)[:500]})
            if "KRX JSON 응답 오류" in str(exc):
                break
    diagnostics = {
        "auth": "authenticated",
        "ticker_mapping": "matched",
        "etf_isin": str(isin),
        "listing_date": listing_date,
        "trading_days_checked": len(attempted_dates),
        "first_checked_date": attempted_dates[0] if attempted_dates else None,
        "last_checked_date": attempted_dates[-1] if attempted_dates else None,
        "empty_dates_count": len(empty_dates),
        "errors": errors[-3:],
        "error_count": len(errors),
    }
    if return_diagnostics:
        return None, diagnostics
    if errors and not empty_dates:
        last = errors[-1]
        raise RuntimeError(f"KRX PDF 조회 실패 {code}: {last['type']} {last['message']}")
    return None
