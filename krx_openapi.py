"""Approved KRX Open API client for daily all-ETF market data.

Endpoint: GET /svc/apis/etp/etf_bydd_trd
Required request value: basDd (YYYYMMDD)
Authentication: AUTH_KEY request header.
"""
import os
import re

import pandas as pd
import requests

BASE_URL = "https://data-dbg.krx.co.kr/svc/apis/etp/etf_bydd_trd"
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
    "기초지수종가", "기초지수대비", "기초지수등락률",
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
