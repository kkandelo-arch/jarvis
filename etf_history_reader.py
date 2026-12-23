"""W14-1: Release etf-history-v1 ETF 일별 자료를 분석용으로 읽는다.

수집 파일(collect_etf_history_archive.py)은 요청한 평일마다 받은 행을 그대로 저장한다.
KRX는 평일 휴장일에도 기준일=요청일로 전종목 행을 주고 그날 거래대금은 0이다(기록 F101, 335차).
이 모듈은 그날 전종목 거래대금 합이 0인 기준일을 휴장일로 보고 뺀다. 원본 파일은 바꾸지 않는다.
"""
from __future__ import annotations

import glob
import os
import re

import pandas as pd

DATE_COL = "기준일"
TICKER_COL = "ticker"
VALUE_COL = "거래대금"
NUMERIC_COLS = (
    "종가", "대비", "등락률", "NAV", "시가", "고가", "저가", "거래량", "거래대금",
    "시가총액", "순자산총액", "상장좌수", "기초지수종가", "기초지수대비", "기초지수등락률",
)
FILE_PATTERN = re.compile(r"^etf_daily_(\d{4})\.csv\.gz$")


def to_number(series):
    """'1,234'·'-'·빈 값을 숫자 또는 NaN으로 바꾼다."""
    text = series.astype(str).str.replace(",", "", regex=False).str.strip()
    text = text.mask(text.isin(["", "-", "nan", "NaN", "None"]))
    return pd.to_numeric(text, errors="coerce")


def normalize_date(series):
    """'2024/01/02'·'2024-01-02'·'20240102'을 'YYYYMMDD'로 맞춘다."""
    return series.astype(str).str.replace(r"\D", "", regex=True).str[:8]


def archive_files(directory, years=None):
    wanted = None if years is None else {int(y) for y in years}
    out = []
    for path in sorted(glob.glob(os.path.join(directory, "etf_daily_*.csv.gz"))):
        m = FILE_PATTERN.match(os.path.basename(path))
        if not m:
            continue
        if wanted is not None and int(m.group(1)) not in wanted:
            continue
        out.append(path)
    return out


def read_year_file(path, columns=None):
    usecols = None
    if columns is not None:
        need = set([DATE_COL, TICKER_COL, VALUE_COL, *columns])
        usecols = lambda c: c in need  # noqa: E731
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig", usecols=usecols)
    missing = [c for c in (DATE_COL, TICKER_COL, VALUE_COL) if c not in df.columns]
    if missing:
        raise KeyError(f"열 없음 {missing}: {path}")
    df[DATE_COL] = normalize_date(df[DATE_COL])
    for col in NUMERIC_COLS:
        if col in df.columns:
            df[col] = to_number(df[col])
    return df


def split_closed_days(df):
    """(거래일 행, 휴장일 목록, 거래대금 값이 하나도 없던 날 목록)을 돌려준다.

    휴장일: 그날 전종목 거래대금 합이 0 이하인 기준일. 값이 하나도 없던 날도 합이 0이라 휴장일에 들어가며 따로 알린다.
    거래일에 거래대금이 0인 개별 종목 행은 남긴다.
    """
    dates = normalize_date(df[DATE_COL])
    value = df[VALUE_COL]
    if not pd.api.types.is_numeric_dtype(value):
        value = to_number(value)
    day_sum = value.fillna(0).groupby(dates).sum()
    day_count = value.notna().groupby(dates).sum()
    closed = sorted(day_sum.index[(day_sum <= 0).to_numpy()].tolist())
    no_value = sorted(day_count.index[(day_count == 0).to_numpy()].tolist())
    keep = ~dates.isin(closed)
    rows = df.loc[keep].copy()
    rows[DATE_COL] = dates.loc[keep]
    return rows.reset_index(drop=True), closed, no_value


def load_trading_rows(directory, years=None, columns=None):
    """연도별 파일을 읽어 휴장일을 뺀 행과 휴장일·값 없는 날 목록을 돌려준다."""
    paths = archive_files(directory, years)
    if not paths:
        raise FileNotFoundError(f"etf_daily_YYYY.csv.gz 없음: {directory}")
    kept, closed_all, no_value_all = [], [], []
    for path in paths:
        rows, closed, no_value = split_closed_days(read_year_file(path, columns))
        kept.append(rows)
        closed_all += closed
        no_value_all += no_value
    return pd.concat(kept, ignore_index=True), sorted(closed_all), sorted(no_value_all)
