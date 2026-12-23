"""W4(S3-3) read-only comparison between KRX Open API and data.go.kr portal ETF data.

Fetches both sources directly (without fallback) for the same trading date (basDd)
and compares ticker overlap and core numeric fields:
  종가, NAV, 순자산총액, 상장좌수, 거래대금 (plus secondary OHLCV/market cap fields).
Never writes to repository data/ files.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import krx_openapi as ko

PRIMARY_COLUMNS = ["종가", "NAV", "순자산총액", "상장좌수", "거래대금"]
SECONDARY_COLUMNS = ["시가", "고가", "저가", "거래량", "시가총액", "등락률"]
SAMPLE_TICKERS = ["069500", "102110", "360750", "133690"]


def _to_float(val):
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


def compare_frames(krx_df: pd.DataFrame, portal_df: pd.DataFrame, bas_dd: str) -> dict:
    """Compare normalized KRX and portal ETF DataFrames indexed by ticker."""
    k_tickers = set(krx_df.index.astype(str)) if len(krx_df) else set()
    p_tickers = set(portal_df.index.astype(str)) if len(portal_df) else set()
    common = sorted(k_tickers & p_tickers)
    krx_only = sorted(k_tickers - p_tickers)
    portal_only = sorted(p_tickers - k_tickers)

    col_stats = {}
    all_cols = PRIMARY_COLUMNS + SECONDARY_COLUMNS
    for col in all_cols:
        in_k = col in krx_df.columns
        in_p = col in portal_df.columns
        compared = 0
        exact_match = 0
        tol_match = 0
        both_missing = 0
        one_missing = 0
        max_abs_diff = 0.0
        max_rel_pct = 0.0
        ratios = []
        top_diffs = []

        if in_k and in_p:
            for t in common:
                kv = _to_float(krx_df.at[t, col])
                pv = _to_float(portal_df.at[t, col])
                if kv is None and pv is None:
                    both_missing += 1
                    continue
                if kv is None or pv is None:
                    one_missing += 1
                    continue
                compared += 1
                diff = abs(pv - kv)
                if kv == 0 and pv == 0:
                    rel_pct = 0.0
                elif kv == 0:
                    rel_pct = 100.0
                else:
                    rel_pct = (diff / abs(kv)) * 100.0
                    ratios.append(pv / kv)

                if diff <= 1e-9:
                    exact_match += 1
                if diff <= 1e-6 or rel_pct <= 0.01:
                    tol_match += 1

                if diff > max_abs_diff:
                    max_abs_diff = diff
                if rel_pct > max_rel_pct:
                    max_rel_pct = rel_pct

                if diff > 1e-6:
                    top_diffs.append((rel_pct, diff, t, kv, pv))

        top_diffs.sort(key=lambda x: (-x[0], -x[1]))
        median_ratio = None
        if ratios:
            ratios.sort()
            mid = len(ratios) // 2
            median_ratio = ratios[mid] if len(ratios) % 2 == 1 else (ratios[mid - 1] + ratios[mid]) / 2.0

        col_stats[col] = {
            "in_krx": in_k,
            "in_portal": in_p,
            "compared": compared,
            "exact_match": exact_match,
            "tol_match": tol_match,
            "both_missing": both_missing,
            "one_missing": one_missing,
            "exact_pct": (exact_match / compared * 100.0) if compared else 0.0,
            "tol_pct": (tol_match / compared * 100.0) if compared else 0.0,
            "max_abs_diff": max_abs_diff,
            "max_rel_pct": max_rel_pct,
            "median_ratio": median_ratio,
            "top_diffs": top_diffs[:5],
        }

    # Choose representative sample tickers
    samples = [t for t in SAMPLE_TICKERS if t in k_tickers and t in p_tickers]
    if len(samples) < 4 and common:
        # Fill with highest trading value ETFs from KRX
        ranked = sorted(
            [t for t in common if t not in samples],
            key=lambda t: _to_float(krx_df.at[t, "거래대금"]) or 0.0 if "거래대금" in krx_df.columns else 0.0,
            reverse=True,
        )
        samples.extend(ranked[: 4 - len(samples)])

    sample_rows = []
    for t in samples:
        name = str(krx_df.at[t, "name"]) if "name" in krx_df.columns else t
        fields = {}
        for col in PRIMARY_COLUMNS:
            kv = _to_float(krx_df.at[t, col]) if col in krx_df.columns else None
            pv = _to_float(portal_df.at[t, col]) if col in portal_df.columns else None
            fields[col] = (kv, pv)
        sample_rows.append({"ticker": t, "name": name, "fields": fields})

    return {
        "bas_dd": bas_dd,
        "krx_count": len(k_tickers),
        "portal_count": len(p_tickers),
        "common_count": len(common),
        "krx_only": krx_only,
        "portal_only": portal_only,
        "columns": col_stats,
        "samples": sample_rows,
    }


def format_report(report: dict) -> list[str]:
    lines = []
    lines.append(
        f"[W4-CMP-SUMMARY] bas_dd={report['bas_dd']} | KRX={report['krx_count']} | "
        f"Portal={report['portal_count']} | 공통={report['common_count']} | "
        f"KRX단독={len(report['krx_only'])} | Portal단독={len(report['portal_only'])}"
    )
    if report["krx_only"]:
        lines.append(f"[W4-CMP-ONLY-KRX] count={len(report['krx_only'])} | sample={','.join(report['krx_only'][:10])}")
    if report["portal_only"]:
        lines.append(f"[W4-CMP-ONLY-PORTAL] count={len(report['portal_only'])} | sample={','.join(report['portal_only'][:10])}")

    for col in PRIMARY_COLUMNS:
        st = report["columns"][col]
        ratio_str = f"{st['median_ratio']:.6f}" if st["median_ratio"] is not None else "N/A"
        lines.append(
            f"[W4-CMP-PRIMARY] col={col} | 비교={st['compared']} | 정확일치={st['exact_match']}({st['exact_pct']:.2f}%) | "
            f"0.01%이내={st['tol_match']}({st['tol_pct']:.2f}%) | 한쪽결측={st['one_missing']} | "
            f"중앙배율(P/K)={ratio_str} | 최대절대오차={st['max_abs_diff']:.4f} | 최대상대오차={st['max_rel_pct']:.4f}%"
        )
        for rel_pct, diff, t, kv, pv in st["top_diffs"][:3]:
            lines.append(
                f"[W4-CMP-DIFF] col={col} | ticker={t} | KRX={kv} | Portal={pv} | abs={diff:.4f} | rel={rel_pct:.4f}%"
            )

    for col in SECONDARY_COLUMNS:
        st = report["columns"][col]
        ratio_str = f"{st['median_ratio']:.6f}" if st["median_ratio"] is not None else "N/A"
        lines.append(
            f"[W4-CMP-SECONDARY] col={col} | 비교={st['compared']} | 정확일치={st['exact_match']}({st['exact_pct']:.2f}%) | "
            f"0.01%이내={st['tol_match']}({st['tol_pct']:.2f}%) | 한쪽결측={st['one_missing']} | "
            f"중앙배율(P/K)={ratio_str} | 최대상대오차={st['max_rel_pct']:.4f}%"
        )

    for row in report["samples"]:
        parts = []
        for col in PRIMARY_COLUMNS:
            kv, pv = row["fields"][col]
            parts.append(f"{col}(K={kv}/P={pv})")
        lines.append(f"[W4-CMP-SAMPLE] {row['ticker']} {row['name']} | " + " | ".join(parts))

    return lines


def run_live_comparison(bas_dd: str, timeout: int = 30) -> int:
    date_str = ko._require_date(bas_dd)
    krx_key = os.environ.get("KRX_OPEN_API_KEY", "").strip()
    portal_key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    print(f"[W4-CMP-INIT] bas_dd={date_str} | krx_key_set={bool(krx_key)} | portal_key_set={bool(portal_key)}")
    if not krx_key or not portal_key:
        print("[W4-CMP-ERR] KRX_OPEN_API_KEY 또는 DATA_GO_KR_SERVICE_KEY 환경변수가 비어 있습니다.")
        return 1

    krx_df = ko._fetch_etf_daily_trade_krx(date_str, api_key=krx_key, session=None, timeout=timeout)
    portal_df = ko._etf_portal_frame(date_str, session=None, timeout=timeout)
    report = compare_frames(krx_df, portal_df, date_str)
    for line in format_report(report):
        print(line)

    if report["krx_count"] == 0 or report["portal_count"] == 0:
        print("[W4-CMP-WARN] 한쪽 이상에서 0건이 반환되었습니다.")
        return 2
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="W4 read-only KRX vs data.go.kr ETF comparison")
    parser.add_argument("--bas-dd", required=True, help="Trading date YYYYMMDD (e.g. 20261222)")
    parser.add_argument("--timeout", type=int, default=30, help="HTTP timeout in seconds")
    args = parser.parse_args(argv)
    return run_live_comparison(args.bas_dd, timeout=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
