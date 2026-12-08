"""Approved KRX Open API client for daily all-ETF market data.

Endpoint: GET /svc/apis/etp/etf_bydd_trd
Required request value: basDd (YYYYMMDD)
Authentication: AUTH_KEY request header.
"""
import os
import re

import pandas as pd
import requests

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


def fetch_etf_daily_trade(bas_dd, api_key=None, session=None, timeout=30):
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


def _fetch_krx_records(endpoint, bas_dd, api_key=None, session=None, timeout=30):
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
