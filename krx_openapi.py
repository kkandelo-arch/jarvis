"""Approved KRX Open API client for daily all-ETF market data.

Endpoint: GET /svc/apis/etp/etf_bydd_trd
Required request value: basDd (YYYYMMDD)
Authentication: AUTH_KEY request header.
"""
import os
import re

import pandas as pd
import requests

from market_schedule import KRX_OPEN_API_LAST_DAY, KRX_OPEN_API_LAST_DAY_STR

BASE_ROOT = "https://data-dbg.krx.co.kr/svc/apis"
BASE_URL = f"{BASE_ROOT}/etp/etf_bydd_trd"
STOCK_DAILY_ENDPOINTS = {
    "KOSPI": "sto/stk_bydd_trd",
    "KOSDAQ": "sto/ksq_bydd_trd",
    "KONEX": "sto/knx_bydd_trd",
}
STOCK_BASIC_ENDPOINTS = {
    "KOSPI": "sto/stk_isu_base_info",
    "KOSDAQ": "sto/ksq_isu_base_info",
    "KONEX": "sto/knx_isu_base_info",
}
FIELD_MAP = {
    "BAS_DD": "기준일",
    "ISU_CD": "ticker",
    "ISU_NM": "name",
    "TDD_CLSPRC": "종가",
    "CMPPREVDD_PRC": "대비",
    "FLUC_RT": "등락률",
    "NAV": "NAV",
    "TDD_OPNPRC": "시가",
    "TDD_HGPRC": "고가",
    "TDD_LWPRC": "저가",
    "ACC_TRDVOL": "거래량",
    "ACC_TRDVAL": "거래대금",
    "MKTCAP": "시가총액",
    "INVSTASST_NETASST_TOTAMT": "순자산총액",
    "LIST_SHRS": "상장좌수",
    "IDX_IND_NM": "기초지수명",
    "OBJ_STKPRC_IDX": "기초지수종가",
    "CMPPREVDD_IDX": "기초지수대비",
    "FLUC_RT_IDX": "기초지수등락률",
}
NUMERIC_COLUMNS = [
    "종가", "대비", "등락률", "NAV", "시가", "고가", "저가",
    "거래량", "거래대금", "시가총액", "순자산총액", "상장좌수",
    "기초지수종가", "기초지수대비", "기초지수등락률", "상장주식수", "액면가",
]


def _fetch_etf_daily_trade_krx(bas_dd, api_key=None, session=None, timeout=30):
    """Fetch all listed ETF records for one KRX trading date.

    Returns an empty DataFrame for a valid non-trading date. Raises explicit
    errors for missing credentials, HTTP/API failures, or unexpected schemas.
    """
    date = str(bas_dd or "").strip()
    if not re.fullmatch(r"\d{8}", date):
        raise ValueError("bas_dd must use YYYYMMDD format")

    key = api_key or os.getenv("KRX_OPEN_API_KEY")
    if not key:
        raise RuntimeError(
            "KRX_OPEN_API_KEY is missing. Apply for the KRX Open API key, "
            "obtain approval for ETF daily trading information, and add it as a GitHub Actions secret."
        )

    client = session or requests
    response = client.get(
        BASE_URL,
        params={"basDd": date},
        headers={"AUTH_KEY": key},
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()

    records = payload.get("OutBlock_1")
    if records is None:
        # Error payloads may be HTTP 200; do not silently treat them as a holiday.
        message = payload.get("message") or payload.get("msg") or payload.get("error") or str(payload)[:300]
        if not payload:
            return pd.DataFrame()
        raise RuntimeError(f"Unexpected KRX ETF API response: {message}")
    if not isinstance(records, list):
        raise RuntimeError("KRX ETF API OutBlock_1 is not a list")
    if not records:
        return pd.DataFrame(columns=["name", *[FIELD_MAP[k] for k in FIELD_MAP if k not in ("ISU_CD", "ISU_NM")]])

    frame = pd.DataFrame(records).rename(columns=FIELD_MAP)
    if "ticker" not in frame.columns:
        raise RuntimeError("KRX ETF API response has no ISU_CD/ticker field")
    frame["ticker"] = frame["ticker"].astype(str).str.strip()
    for column in NUMERIC_COLUMNS:
        if column in frame.columns:
            frame[column] = pd.to_numeric(
                frame[column].astype(str).str.replace(",", "", regex=False).replace({"-": None, "": None}),
                errors="coerce",
            )
    frame = frame.drop_duplicates(subset=["ticker"], keep="last").set_index("ticker")
    return frame.sort_index()


STOCK_FIELD_MAP = {
    "BAS_DD": "기준일",
    "ISU_CD": "표준코드",
    "ISU_NM": "종목명",
    "MKT_NM": "시장구분",
    "SECT_TP_NM": "소속부",
    "TDD_CLSPRC": "종가",
    "CMPPREVDD_PRC": "대비",
    "FLUC_RT": "등락률",
    "TDD_OPNPRC": "시가",
    "TDD_HGPRC": "고가",
    "TDD_LWPRC": "저가",
    "ACC_TRDVOL": "거래량",
    "ACC_TRDVAL": "거래대금",
    "MKTCAP": "시가총액",
    "LIST_SHRS": "상장주식수",
}
STOCK_BASIC_FIELD_MAP = {
    "ISU_CD": "표준코드",
    "ISU_SRT_CD": "ticker",
    "ISU_NM": "종목명",
    "ISU_ABBRV": "종목약명",
    "ISU_ENG_NM": "영문종목명",
    "LIST_DD": "상장일",
    "MKT_TP_NM": "시장구분",
    "SECUGRP_NM": "증권구분",
    "SECT_TP_NM": "소속부",
    "KIND_STKCERT_TP_NM": "주식종류",
    "PARVAL": "액면가",
    "LIST_SHRS": "상장주식수",
}


def _fetch_krx_records_krx(endpoint, bas_dd, api_key=None, session=None, timeout=30):
    date = str(bas_dd or "").strip()
    if not re.fullmatch(r"\d{8}", date):
        raise ValueError("bas_dd must use YYYYMMDD format")
    key = api_key or os.getenv("KRX_OPEN_API_KEY")
    if not key:
        raise RuntimeError("KRX_OPEN_API_KEY is missing.")
    client = session or requests
    response = client.get(
        f"{BASE_ROOT}/{endpoint}",
        params={"basDd": date},
        headers={"AUTH_KEY": key},
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    records = payload.get("OutBlock_1")
    if records is None:
        if not payload:
            return []
        message = payload.get("message") or payload.get("msg") or payload.get("error") or str(payload)[:300]
        raise RuntimeError(f"Unexpected KRX API response for {endpoint}: {message}")
    if not isinstance(records, list):
        raise RuntimeError(f"KRX API OutBlock_1 is not a list for {endpoint}")
    return records


def _normalize_records(records, field_map, index_field):
    if not records:
        return pd.DataFrame()
    frame = pd.DataFrame(records).rename(columns=field_map)
    if index_field not in frame.columns:
        raise RuntimeError(f"KRX API response has no {index_field} field")
    frame[index_field] = frame[index_field].astype(str).str.strip()
    for column in NUMERIC_COLUMNS:
        if column in frame.columns:
            frame[column] = pd.to_numeric(
                frame[column].astype(str).str.replace(",", "", regex=False).replace({"-": None, "": None}),
                errors="coerce",
            )
    frame = frame.drop_duplicates(subset=[index_field], keep="last").set_index(index_field)
    return frame.sort_index()


def fetch_stock_daily_trade(market, bas_dd, api_key=None, session=None, timeout=30):
    """Fetch all daily KOSPI/KOSDAQ/KONEX stock trading records."""
    market_key = str(market).upper()
    endpoint = STOCK_DAILY_ENDPOINTS.get(market_key)
    if not endpoint:
        raise ValueError(f"Unsupported KRX stock market: {market}")
    records = _fetch_krx_records(endpoint, bas_dd, api_key, session, timeout)
    frame = _normalize_records(records, STOCK_FIELD_MAP, "표준코드")
    if not frame.empty and "종목명" in frame.columns:
        frame = frame.reset_index().set_index("표준코드")
    return frame


def fetch_stock_basic_info(market, bas_dd, api_key=None, session=None, timeout=30):
    """Fetch official listed-company identifiers and market classification."""
    market_key = str(market).upper()
    endpoint = STOCK_BASIC_ENDPOINTS.get(market_key)
    if not endpoint:
        raise ValueError(f"Unsupported KRX stock market: {market}")
    records = _fetch_krx_records(endpoint, bas_dd, api_key, session, timeout)
    return _normalize_records(records, STOCK_BASIC_FIELD_MAP, "ticker")



# ---------------------------------------------------------------------------
# 공공데이터포털(금융위원회) 대체 경로
# KRX Open API 서비스 종료(2027-01-29)에 대비해, KRX 호출이 실패하면 같은 기준일의
# 포털 자료를 KRX 필드 이름으로 바꿔 기존 정규화(rename·숫자 변환)를 그대로 씁니다.
# 포털은 다음 영업일 13시 이후 공개되므로 KRX가 정상일 때는 KRX를 먼저 씁니다.
# MARKET_DATA_SOURCE: auto(기본) | krx | portal
# ---------------------------------------------------------------------------
PORTAL_ROOT = "https://apis.data.go.kr/1160100"
PORTAL_ETF_PATH = "GetSecuritiesProductInfoService_V2/getETFPriceInfo_V2"
PORTAL_STOCK_PATH = "GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2"
PORTAL_PAGE_ROWS = 10000
PORTAL_MAX_PAGES = 5
PORTAL_MARKETS = {"stk": "KOSPI", "ksq": "KOSDAQ", "knx": "KONEX"}
# (포털 필드, KRX 필드). 포털에 없는 KRX 필드는 비워 둡니다.
PORTAL_ETF_PAIRS = [
    ("basDt", "BAS_DD"), ("srtnCd", "ISU_CD"), ("itmsNm", "ISU_NM"), ("clpr", "TDD_CLSPRC"),
    ("vs", "CMPPREVDD_PRC"), ("fltRt", "FLUC_RT"), ("nav", "NAV"), ("mkp", "TDD_OPNPRC"),
    ("hipr", "TDD_HGPRC"), ("lopr", "TDD_LWPRC"), ("trqu", "ACC_TRDVOL"), ("trPrc", "ACC_TRDVAL"),
    ("mrktTotAmt", "MKTCAP"), ("nPptTotAmt", "INVSTASST_NETASST_TOTAMT"), ("stLstgCnt", "LIST_SHRS"),
    ("bssIdxIdxNm", "IDX_IND_NM"), ("bssIdxClpr", "OBJ_STKPRC_IDX"),
]
PORTAL_STOCK_DAILY_PAIRS = [
    ("basDt", "BAS_DD"), ("isinCd", "ISU_CD"), ("itmsNm", "ISU_NM"), ("mrktCtg", "MKT_NM"),
    ("clpr", "TDD_CLSPRC"), ("vs", "CMPPREVDD_PRC"), ("fltRt", "FLUC_RT"), ("mkp", "TDD_OPNPRC"),
    ("hipr", "TDD_HGPRC"), ("lopr", "TDD_LWPRC"), ("trqu", "ACC_TRDVOL"), ("trPrc", "ACC_TRDVAL"),
    ("mrktTotAmt", "MKTCAP"), ("lstgStCnt", "LIST_SHRS"),
]
PORTAL_STOCK_BASIC_PAIRS = [
    ("isinCd", "ISU_CD"), ("srtnCd", "ISU_SRT_CD"), ("itmsNm", "ISU_NM"), ("itmsNm", "ISU_ABBRV"),
    ("mrktCtg", "MKT_TP_NM"), ("lstgStCnt", "LIST_SHRS"),
]
_PORTAL_CACHE = {}


def _market_data_source():
    value = (os.getenv("MARKET_DATA_SOURCE") or "auto").strip().lower()
    return value if value in ("auto", "krx", "portal") else "auto"


def _portal_key():
    return (os.getenv("DATA_GO_KR_SERVICE_KEY") or "").strip()


def _require_date(bas_dd):
    date = str(bas_dd or "").strip()
    if not re.fullmatch(r"\d{8}", date):
        raise ValueError("bas_dd must use YYYYMMDD format")
    return date


def _is_krx_retired():
    """S3-2/W5: KRX Open API 종료일(2027-01-29 00:00 KST)부터 auto 기본 출처를 포털로 전환."""
    return _today_kst() >= KRX_OPEN_API_LAST_DAY_STR


def _use_krx_first(api_key):
    source = _market_data_source()
    if source != "auto":
        return source == "krx"
    if _is_krx_retired():
        return False
    return bool(api_key or os.getenv("KRX_OPEN_API_KEY")) or not _portal_key()


def describe_active_etf_market_source(api_key=None):
    """현재 활성 ETF 일별 시세 기본 출처 라벨을 반환한다."""
    if _use_krx_first(api_key):
        return "KRX Open API etf_bydd_trd"
    return "data.go.kr getETFPriceInfo_V2"


def _can_fall_back():
    return _market_data_source() == "auto" and bool(_portal_key())


def _warn_fallback(what, exc):
    print(f"[경고] KRX Open API {what} 실패 → 공공데이터포털로 대체: {type(exc).__name__}: {str(exc)[:200]}")


def _portal_get(client, path, params, timeout):
    try:
        response = client.get(f"{PORTAL_ROOT}/{path}", params=params, timeout=timeout)
    except requests.RequestException as exc:
        # 예외 메시지에는 인증키가 든 URL이 들어가므로 종류만 남깁니다.
        raise RuntimeError(f"data.go.kr request failed for {path}: {type(exc).__name__}") from None
    if response.status_code != 200:
        raise RuntimeError(f"data.go.kr HTTP {response.status_code} for {path}")
    try:
        return response.json()
    except ValueError:
        raise RuntimeError(f"Unexpected data.go.kr response for {path}: {response.text[:200]}") from None


def _fetch_portal_items(path, bas_dd, session=None, timeout=30):
    date = _require_date(bas_dd)
    cache_key = (path, date)
    if cache_key in _PORTAL_CACHE:
        return _PORTAL_CACHE[cache_key]
    key = _portal_key()
    if not key:
        raise RuntimeError("DATA_GO_KR_SERVICE_KEY is missing.")
    client = session or requests
    items, page = [], 1
    while True:
        payload = _portal_get(client, path, {
            "serviceKey": key, "resultType": "json", "pageNo": page,
            "numOfRows": PORTAL_PAGE_ROWS, "basDt": date,
        }, timeout)
        root = payload.get("response") or {}
        header = root.get("header") or {}
        if str(header.get("resultCode")) != "00":
            detail = f"{header.get('resultCode')} {header.get('resultMsg')}"
            if not header:
                # W8(e)/F28: no response.header ("None None"). Keep the start of the
                # payload for diagnosis, with the service key masked.
                from urllib.parse import quote

                shown = str(payload).replace(key, "***").replace(quote(key, safe=""), "***")
                detail += f" | {shown[:200]}"
            raise RuntimeError(f"data.go.kr API error for {path}: {detail}")
        body = root.get("body") or {}
        chunk = body.get("items") or {}
        chunk = chunk.get("item", []) if isinstance(chunk, dict) else []
        if isinstance(chunk, dict):
            chunk = [chunk]
        items.extend(chunk)
        total = int(body.get("totalCount") or 0)
        if not chunk or len(items) >= total or page >= PORTAL_MAX_PAGES:
            break
        page += 1
    if items:
        _PORTAL_CACHE[cache_key] = items
    return items


def _today_kst():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y%m%d")


def _skip_zero_row_retry(date):
    """W8(d): the portal publishes day D after 13:00 KST on the next business day (F5),
    so retrying a same-day (or future) date can only return zero rows (F30)."""
    return date >= _today_kst()


def _note_zero_rows(what, date, exc=None):
    """W8(b): zero rows is normal before publication or on holidays, so this is [정보]."""
    if exc is None:
        print(f"[정보] KRX Open API {what} {date} 0건 → 공공데이터포털에서 확인")
    else:
        print(f"[정보] {what} {date} 공공데이터포털 확인 안 됨 → KRX 0건 결과 유지: {type(exc).__name__}: {str(exc)[:200]}")


def _etf_portal_frame(date, session, timeout):
    records = [{k: it.get(p) for p, k in PORTAL_ETF_PAIRS}
               for it in _fetch_portal_items(PORTAL_ETF_PATH, date, session, timeout)]
    if not records:
        return pd.DataFrame(columns=["name", *[FIELD_MAP[k] for k in FIELD_MAP if k not in ("ISU_CD", "ISU_NM")]])
    return _normalize_records(records, FIELD_MAP, "ticker")


def fetch_etf_daily_trade(bas_dd, api_key=None, session=None, timeout=30):
    """Fetch all listed ETF records for one trading date.

    KRX Open API first. On failure (or MARKET_DATA_SOURCE=portal) the data.go.kr
    ETF price API is converted to KRX field names and normalized the same way.
    If KRX answers with zero rows for a past date, the portal is checked once;
    if that check fails, KRX's zero rows are returned (W8, R16).
    """
    date = _require_date(bas_dd)
    if _use_krx_first(api_key):
        try:
            frame = _fetch_etf_daily_trade_krx(date, api_key, session, timeout)
        except Exception as exc:
            if not _can_fall_back():
                raise
            _warn_fallback("etf_bydd_trd", exc)
        else:
            if len(frame) or not _can_fall_back() or _skip_zero_row_retry(date):
                return frame
            _note_zero_rows("etf_bydd_trd", date)
            try:
                return _etf_portal_frame(date, session, timeout)
            except Exception as exc:
                # W8(a)/R16: a failed portal check must not be worse than KRX's zero rows.
                _note_zero_rows("etf_bydd_trd", date, exc)
                return frame
    return _etf_portal_frame(date, session, timeout)


def _stock_portal_records(endpoint, date, session, timeout):
    match = re.search(r"(stk|ksq|knx)_(bydd_trd|isu_base_info)", str(endpoint))
    if not match:
        raise RuntimeError(f"No data.go.kr mapping for KRX endpoint {endpoint}")
    market = PORTAL_MARKETS[match.group(1)]
    pairs = PORTAL_STOCK_DAILY_PAIRS if match.group(2) == "bydd_trd" else PORTAL_STOCK_BASIC_PAIRS
    items = _fetch_portal_items(PORTAL_STOCK_PATH, date, session, timeout)
    return [{k: it.get(p) for p, k in pairs} for it in items if it.get("mrktCtg") == market]


def _fetch_krx_records(endpoint, bas_dd, api_key=None, session=None, timeout=30):
    """KRX 주식 레코드. KRX가 실패하면 포털 주식시세를 KRX 필드 이름으로 바꿔 돌려줍니다.

    과거 날짜에 KRX가 0건이면 포털을 한 번 확인하고, 그 확인이 실패하면 KRX 0건을 돌려줍니다(W8).
    """
    date = _require_date(bas_dd)
    if _use_krx_first(api_key):
        try:
            records = _fetch_krx_records_krx(endpoint, date, api_key, session, timeout)
        except Exception as exc:
            if not _can_fall_back():
                raise
            _warn_fallback(endpoint, exc)
        else:
            if len(records) or not _can_fall_back() or _skip_zero_row_retry(date):
                return records
            _note_zero_rows(endpoint, date)
            try:
                return _stock_portal_records(endpoint, date, session, timeout)
            except Exception as exc:
                _note_zero_rows(endpoint, date, exc)
                return records
    return _stock_portal_records(endpoint, date, session, timeout)


def etf_daily_frame_problem(frame, requested_date=None, min_positive_ratio=0.9):
    """공식 일별 ETF 전종목 시세 DataFrame의 미확정/결손 여부를 단일 기준으로 판정한다.

    반환값:
      - None: 유효한 확정 시세
      - str: 거부 사유 문자열
    """
    if frame is None or getattr(frame, "empty", True):
        return "empty"

    if requested_date is not None and "기준일" in frame.columns:
        want = "".join(ch for ch in str(requested_date) if ch.isdigit())[-8:]
        actual_dates = {
            "".join(ch for ch in str(v) if ch.isdigit())[-8:]
            for v in frame["기준일"].dropna().unique()
        }
        actual_dates.discard("")
        if want and actual_dates and actual_dates != {want}:
            return f"기준일 불일치 (요청 {want}, 수신 {sorted(actual_dates)})"

    for field in ("종가", "NAV", "순자산총액"):
        if field not in frame.columns:
            continue
        numeric = pd.to_numeric(frame[field], errors="coerce").dropna()
        if numeric.empty:
            continue
        positive = int((numeric > 0).sum())
        if positive < len(numeric) * min_positive_ratio:
            return f"{field} 양수 {positive}/{len(numeric)}"

    return None
