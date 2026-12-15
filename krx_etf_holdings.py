"""Bounded KRX ETF PDF collector.

KRX Open API supplies ETF daily trading data, not the PDF holdings file.
The authenticated KRX Data Marketplace PDF endpoint is therefore queried
once per ETF for its latest available trading date; no historical date sweep.
"""
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from pykrx.website.comm.webio import get_session
from pykrx.website.krx.etx.core import PDF
from pykrx.website.krx.etx.ticker import get_etx_isin

from krx_openapi import fetch_etf_daily_trade
from krx_web_session import DEFAULT_HEADERS


def _install_default_timeout(seconds=15):
    """Give requests calls in this process a default timeout (pykrx anonymous requests have none)."""
    import requests

    if getattr(requests.Session.request, "_jarvis_default_timeout", False):
        return
    original_request = requests.Session.request

    def request_with_default_timeout(self, method, url, *args, **kwargs):
        if not args and kwargs.get("timeout") is None:
            kwargs["timeout"] = seconds
        return original_request(self, method, url, *args, **kwargs)

    request_with_default_timeout._jarvis_default_timeout = True
    requests.Session.request = request_with_default_timeout


def _ensure_krx_login():
    session = get_session()
    if session is None:
        # KRX는 2026-12-25부터 통계 화면을 로그인 없이 제공한다고 공지했다. 로그인 세션이 없으면 비로그인으로 진행한다.
        # pykrx 비로그인 요청에는 timeout이 없으므로 이 프로세스에 기본 timeout을 건다.
        _install_default_timeout(15)
        print("[KRX] 로그인 세션 없음 - 비로그인으로 PDF를 조회합니다.", flush=True)
        return None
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


def latest_etf_trading_dates(tickers, today=None, max_calendar_days=14):
    """Resolve the latest traded date per requested ticker using the approved all-ETF API.

    The API is date-based and returns the whole ETF market. A small shared date
    scan serves every requested ETF, instead of requesting each ETF's full history.
    """
    requested = {str(x).strip() for x in tickers if str(x).strip()}
    found = {}
    base = today or datetime.now(ZoneInfo("Asia/Seoul"))
    for offset in range(max_calendar_days):
        candidate = base - timedelta(days=offset)
        if candidate.weekday() >= 5:
            continue
        day = candidate.strftime("%Y%m%d")
        frame = fetch_etf_daily_trade(day)
        if frame is None or frame.empty:
            continue
        # Do not trust a non-empty response unless its returned BAS_DD matches
        # the requested date; stale/fallback payloads must not be relabeled.
        if "기준일" in frame.columns:
            actual_dates = {
                "".join(ch for ch in str(value) if ch.isdigit())[-8:]
                for value in frame["기준일"].dropna().unique()
            }
            actual_dates.discard("")
            if actual_dates and actual_dates != {day}:
                continue
        available = set(map(str, frame.index))
        for ticker in requested - set(found):
            if ticker in available:
                found[ticker] = day
        if len(found) == len(requested):
            break
    return found


_ANONYMOUS_PDF_SESSION = None


def _anonymous_pdf_session():
    """Anonymous requests.Session for KRX PDF requests (one per process).

    KRX announced login-free statistics screens from 2026-12-25 (W1).
    """
    global _ANONYMOUS_PDF_SESSION
    if _ANONYMOUS_PDF_SESSION is None:
        import requests

        client = requests.Session()
        client.jarvis_krx_mode = "anonymous"
        _ANONYMOUS_PDF_SESSION = client
    return _ANONYMOUS_PDF_SESSION


def _install_pdf_response_diagnostics(pdf_api):
    """Use the documented KRX PDF screen parameters and classify non-JSON responses."""
    def read_with_diagnostics(**params):
        params.update({
            "bld": pdf_api.bld,
            "locale": "ko_KR",
            "share": "1",
            "money": "1",
            "csvxls_isNo": "false",
        })
        session = get_session()
        if session is None:
            # W1: KRX 통계 화면은 2026-12-25부터 로그인 없이 이용한다. 세션이 없으면 비로그인으로 요청한다.
            client = _anonymous_pdf_session()
            headers = dict(DEFAULT_HEADERS)
        else:
            client = session.session
            headers = session.get_headers()
        headers.update(pdf_api.headers)
        response = client.post(
            pdf_api.url, headers=headers, data=params, timeout=15
        )
        body = (response.text or "").strip()
        if "ip-block-page" in body or "이용 제한" in body:
            raise RuntimeError(
                f"KRX 이용제한 응답 감지: HTTP {response.status_code}; 추가 조회 중단"
            )
        if response.status_code in (401, 403):
            raise RuntimeError(
                f"KRX 인증/접근 거부: HTTP {response.status_code}; 추가 조회 중단"
            )
        response.raise_for_status()
        try:
            payload = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            preview = body[:400].replace("\\r", " ").replace("\\n", " ")
            raise RuntimeError(
                f"KRX PDF 비JSON 응답: HTTP {response.status_code}; "
                f"content-type={response.headers.get('Content-Type', '')}; body={preview}"
            ) from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("output"), list):
            detail = str(payload)[:400]
            raise RuntimeError(f"KRX PDF 응답 스키마 오류: {detail}")
        return payload

    pdf_api.read = read_with_diagnostics


LISTING_MASTER_PATH = "data/krx_etf_listing_master.json"
DAILY_MASTER_PATH = "data/etf_master_list.json"


def _load_ticker_records(path):
    """JSON 파일에서 ticker 키가 있는 가장 큰 레코드 목록을 찾는다. 파일이 없거나 깨졌으면 빈 목록."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    best, stack = [], [data]
    while stack:
        node = stack.pop()
        values = list(node.values()) if isinstance(node, dict) else node if isinstance(node, list) else []
        if values and all(isinstance(v, dict) and "ticker" in v for v in values):
            if len(values) > len(best):
                best = values
            continue
        stack.extend(v for v in values if isinstance(v, (dict, list)))
    return best


def _isin_check_digit(body):
    """ISIN 검사숫자(Luhn). 영문자는 A=10 ... Z=35로 바꾼다."""
    digits = "".join(str(int(ch, 36)) for ch in body)
    total = 0
    for index, ch in enumerate(reversed(digits)):
        number = int(ch)
        if index % 2 == 0:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return str((10 - total % 10) % 10)


def _resolve_etf_isin(code):
    """ETF ISIN 조회 순서: KRX 상장 목록 파일 -> pykrx get_etx_isin -> 계산식.

    계산식(KR7 + 단축코드 + 00 + 검사숫자)은 2026-12-14 상장 목록 1195개 전체와 일치함을 확인했다.
    KRX 일별매매 목록(etf_master_list.json)에 있는 종목에만 쓰고, 그 밖의 코드는 원래 오류를 그대로 낸다.
    """
    code = str(code).strip().upper()
    for record in _load_ticker_records(LISTING_MASTER_PATH):
        if str(record.get("ticker") or "").strip().upper() == code:
            listed = str(record.get("isin") or "").strip()
            if len(listed) == 12:
                return listed, "listing_master"
    try:
        value = get_etx_isin(code)
    except Exception as exc:
        lookup_error = exc
    else:
        if value and str(value).strip():
            return str(value).strip(), "pykrx"
        lookup_error = ValueError("빈 ISIN")
    daily = {str(r.get("ticker") or "").strip().upper() for r in _load_ticker_records(DAILY_MASTER_PATH)}
    if len(code) == 6 and code.isalnum() and code in daily:
        body = "KR7" + code + "00"
        return body + _isin_check_digit(body), "computed"
    raise lookup_error


def fetch_krx_etf_holdings(
    ticker, lookback_days=None, today=None, return_diagnostics=False,
    trade_date=None, resolve_trade_date=True
):
    """Fetch one ETF's official KRX PDF for one known trading date.

    No backwards PDF date sweep is performed. The caller may pass a shared
    trading date resolved once for the whole ETF queue.
    """
    code = str(ticker).strip()
    if not code:
        raise ValueError("ETF ticker is required")
    _ensure_krx_login()

    try:
        isin, isin_source = _resolve_etf_isin(code)
        if not isin or not str(isin).strip():
            raise ValueError("빈 ISIN")
    except Exception as exc:
        raise RuntimeError(
            f"KRX ETF 종목코드 매핑 실패: ticker={code}, "
            f"{type(exc).__name__}: {str(exc)[:180]}"
        ) from exc

    if not trade_date and resolve_trade_date:
        resolved = latest_etf_trading_dates([code], today=today, max_calendar_days=14)
        trade_date = resolved.get(code)
    if not trade_date:
        diagnostics = {
            "ticker": code, "etf_isin": str(isin), "isin_source": isin_source,
            "status": "최근 거래일 확인 실패", "trading_days_checked": 0,
        }
        return (None, diagnostics) if return_diagnostics else None

    pdf_api = PDF()
    _install_pdf_response_diagnostics(pdf_api)
    try:
        frame = pdf_api.fetch(str(trade_date), str(isin))
    except Exception as exc:
        diagnostics = {
            "ticker": code, "etf_isin": str(isin), "isin_source": isin_source, "trade_date": str(trade_date),
            "status": "KRX PDF 조회 오류", "error_type": type(exc).__name__,
            "error": str(exc)[:500], "trading_days_checked": 1,
        }
        if return_diagnostics:
            return None, diagnostics
        raise

    if frame is None or frame.empty:
        diagnostics = {
            "ticker": code, "etf_isin": str(isin), "isin_source": isin_source, "trade_date": str(trade_date),
            "status": "해당일 PDF 데이터 없음", "trading_days_checked": 1,
        }
        return (None, diagnostics) if return_diagnostics else None

    frame = frame.copy()
    rename_map = {
        "COMPST_ISU_NM": "구성종목명",
        "COMPST_ISU_CU1_SHRS": "계약수",
        "COMPST_ISU_CD": "티커",
        "COMPST_ISU_CD2": "구성종목표준코드",
        "VALU_AMT": "금액",
        "COMPST_AMT": "시가총액",
        "COMPST_RTO": "비중",
    }
    frame = frame.rename(columns={k: v for k, v in rename_map.items() if k in frame.columns})
    if "금액" not in frame.columns:
        raise RuntimeError(f"KRX PDF 금액 컬럼 없음: {list(frame.columns)}")
    raw_row_count = len(frame)
    frame["금액"] = pd.to_numeric(
        frame["금액"].astype(str).str.replace(",", "", regex=False)
        .str.replace("원", "", regex=False).str.strip(), errors="coerce"
    )
    if "비중" in frame.columns:
        frame["비중"] = pd.to_numeric(
            frame["비중"].astype(str).str.replace(",", "", regex=False)
            .str.replace("%", "", regex=False).str.strip(), errors="coerce"
        )
    else:
        frame["비중"] = float("nan")

    amount_valid = frame["금액"].notna() & (frame["금액"] > 0)
    ratio_valid = frame["비중"].notna() & (frame["비중"] > 0)
    amount_count = int(amount_valid.sum())
    ratio_count = int(ratio_valid.sum())
    amount_total = float(frame.loc[amount_valid, "금액"].sum())
    ratio_total = float(frame.loc[ratio_valid, "비중"].sum())

    # Prefer KRX's explicit constituent ratio over a locally derived
    # valuation-amount ratio. Never renormalize a partial official ratio set
    # to 100%; its missing share is missing coverage, not zero risk.
    if ratio_total > 0:
        frame["정규화비중"] = frame["비중"] / 100.0 if ratio_total > 1.5 else frame["비중"]
        weight_source = "COMPST_RTO"
        weight_sum = float(frame["정규화비중"].sum())
        weight_coverage_pct = min(100.0, round(weight_sum * 100, 2))
    elif amount_total > 0:
        frame["정규화비중"] = frame["금액"] / amount_total
        weight_source = "VALU_AMT"
        weight_sum = float(frame["정규화비중"].sum())
        weight_coverage_pct = min(100.0, round(amount_count / max(1, raw_row_count) * 100, 2))
    elif ratio_total > 0:
        frame["정규화비중"] = frame["비중"] / 100.0 if ratio_total > 1.5 else frame["비중"]
        weight_source = "COMPST_RTO"
        weight_sum = float(frame["정규화비중"].sum())
        weight_coverage_pct = min(100.0, round(weight_sum * 100, 2))
    else:
        sample_columns = [
            column for column in (
                "티커", "구성종목표준코드", "MKT_ID", "SECUGRP_ID",
                "구성종목명", "계약수", "금액", "시가총액", "비중",
            ) if column in frame.columns
        ]
        sample = frame[sample_columns].head(500)
        raw_samples = sample.astype(object).where(pd.notna(sample), None).to_dict(orient="records")
        diagnostics = {
            "ticker": code, "etf_isin": str(isin), "isin_source": isin_source, "trade_date": str(trade_date),
            "status": "구성비중·평가금액 미제공", "trading_days_checked": 1,
            "row_count": raw_row_count, "columns": list(frame.columns),
            "amount_rows": amount_count, "ratio_rows": ratio_count,
            "raw_samples": raw_samples,
        }
        return (None, diagnostics) if return_diagnostics else None

    if weight_source == "COMPST_RTO" and 0.98 <= weight_sum <= 1.02:
        frame["정규화비중"] = frame["정규화비중"] / weight_sum
        weight_sum = 1.0
        weight_coverage_pct = 100.0

    if "티커" in frame.columns:
        frame["티커"] = frame["티커"].astype(str).str.strip().map(
            lambda x: x[3:9] if len(x) > 6 else x
        )
        frame = frame.set_index("티커")
    frame.index = pd.Index(
        [str(x).strip().replace(".0", "").zfill(6)
         if str(x).strip().replace(".0", "").isdigit() else str(x).strip()
         for x in frame.index],
        name="티커",
    )
    as_of = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:]}"
    frame.attrs.update({
        "source": "KRX Data Marketplace PDF (authenticated)",
        "source_type": "KRX_PDF",
        "composition_type": "CU_BASKET",
        "as_of": as_of,
        "full_list": True,
        "row_count": int(raw_row_count),
        "weighted_row_count": int((frame["정규화비중"] > 0).sum()),
        "weight_source": weight_source,
        "weight_sum": weight_sum,
        "weight_coverage_pct": weight_coverage_pct,
        "etf_isin": str(isin), "isin_source": isin_source,
        "trade_date": str(trade_date),
        "data_definition": "KRX 납부자산구성내역(PDF); CU 기준 바스켓. 실제 펀드 보유내역과 동일하다고 단정하지 않음.",
    })
    diagnostics = {
        "ticker": code, "etf_isin": str(isin), "isin_source": isin_source, "trade_date": str(trade_date),
        "status": "성공", "trading_days_checked": 1, "row_count": int(raw_row_count),
        "weighted_row_count": int((frame["정규화비중"] > 0).sum()),
        "weight_source": weight_source, "weight_sum": round(weight_sum, 6),
        "weight_coverage_pct": weight_coverage_pct,
    }
    return (frame, diagnostics) if return_diagnostics else frame
