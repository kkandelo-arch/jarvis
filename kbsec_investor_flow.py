"""Optional KB Securities Open API adapter for per-stock investor net-buy data.

This module is deliberately separate from the daily pipeline. It requires a
user-owned KB Securities account and API credentials, never places orders, and
does not infer investor flows from price/volume or ETF-level flows.

The public IVU10430 request contract is documented by KB Securities' official
sample repository. The response field schema must be confirmed against an
authorized live response before any values are normalized or used in decisions.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from typing import Any

import requests

DEFAULT_BASE_URL = "https://developer.kbsec.com:32484"
TOKEN_PATH = "/oauth2/token"
INVESTOR_FLOW_PATH = "/api/v1/ivu10430"
DATE_RE = re.compile(r"^\d{8}$")
TICKER_RE = re.compile(r"^\d{6}$")


def _check_business_status(payload: dict[str, Any], context: str) -> None:
    """Check KB's application-level status; HTTP 200 alone is not success."""
    header = payload.get("dataHeader") or {}
    if not isinstance(header, dict):
        raise RuntimeError(f"KB {context}: dataHeader schema is invalid")
    result_code = str(header.get("resultCode") or "")
    process_code = str(header.get("processCode") or "")
    if result_code and result_code not in {"200", "0000"}:
        message = header.get("processMessage") or header.get("resultMessage") or "unknown error"
        raise RuntimeError(f"KB {context} failed ({result_code}): {message}")
    if process_code and process_code != "0000":
        message = header.get("processMessage") or header.get("resultMessage") or "unknown error"
        raise RuntimeError(f"KB {context} failed ({process_code}): {message}")


def issue_access_token(app_key: str, app_secret: str, session=None, base_url: str = DEFAULT_BASE_URL, timeout: int = 15) -> str:
    """Issue an OAuth2 client-credentials token using KB's official B2C contract."""
    if not app_key or not app_secret:
        raise RuntimeError("KB_OPENAPI_APP_KEY and KB_OPENAPI_APP_SECRET are required.")
    client = session or requests
    response = client.post(
        base_url.rstrip("/") + TOKEN_PATH,
        headers={"Content-Type": "application/json"},
        json={
            "dataHeader": {"ipAddr": "", "macAddr": ""},
            "dataBody": {
                "appKey": app_key,
                "appSecret": app_secret,
                "grantType": "client_credentials",
            },
        },
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    _check_business_status(payload, "token request")
    body = payload.get("dataBody") or {}
    token = body.get("access_token") or body.get("accessToken")
    if not token:
        raise RuntimeError("KB token response did not contain dataBody.access_token.")
    return str(token)


def fetch_investor_flow_raw(
    stock_code: str,
    start_date: str,
    end_date: str,
    app_key: str | None = None,
    app_secret: str | None = None,
    session=None,
    base_url: str = DEFAULT_BASE_URL,
    market: str = "1",
    by_amount: bool = True,
    cumulative: bool = False,
    timeout: int = 20,
) -> dict[str, Any]:
    """Fetch raw IVU10430 response for one domestic stock; does not normalize it.

    market: 0=integrated, 1=KRX, 2=NXT.
    IVU10430 trade type is fixed to 1 (net buy); amount is the default.
    """
    ticker = str(stock_code or "").strip()
    start = str(start_date or "").strip()
    end = str(end_date or "").strip()
    if not TICKER_RE.fullmatch(ticker):
        raise ValueError("stock_code must be a six-digit domestic stock ticker.")
    if not DATE_RE.fullmatch(start) or not DATE_RE.fullmatch(end):
        raise ValueError("start_date and end_date must use YYYYMMDD.")
    if start > end:
        raise ValueError("start_date must not be later than end_date.")
    if market not in {"0", "1", "2"}:
        raise ValueError("market must be 0 (integrated), 1 (KRX), or 2 (NXT).")

    key = app_key if app_key is not None else os.getenv("KB_OPENAPI_APP_KEY", "")
    secret = app_secret if app_secret is not None else os.getenv("KB_OPENAPI_APP_SECRET", "")
    client = session or requests
    token = issue_access_token(key, secret, session=client, base_url=base_url, timeout=timeout)
    response = client.post(
        base_url.rstrip("/") + INVESTOR_FLOW_PATH,
        headers={
            "Content-Type": "application/json",
            "appKey": key,
            "Authorization": f"bearer {token}",
        },
        json={
            "dataHeader": {"ipAddr": "", "macAddr": ""},
            "dataBody": {
                "excg_clsf": market,
                "is_cd": ticker,
                "strt_dt": start,
                "end_dt": end,
                "amt_q_clsf": "1" if by_amount else "2",
                "trd_clsf": "1",
                "acml_clsf": "1" if cumulative else "0",
            },
        },
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    _check_business_status(payload, "IVU10430 investor-flow request")
    if not isinstance(payload.get("dataBody"), (dict, list)):
        raise RuntimeError("KB IVU10430 response has no recognizable dataBody.")
    return payload


def inspect_response_schema(payload: dict[str, Any]) -> dict[str, Any]:
    """Return field/container metadata only; never guess undocumented field meanings."""
    body = payload.get("dataBody")
    containers = []

    def walk(value, path):
        if isinstance(value, dict):
            if value and all(not isinstance(v, (dict, list)) for v in value.values()):
                containers.append({"path": path, "kind": "record", "fields": sorted(value.keys())})
            else:
                for key, child in value.items():
                    walk(child, f"{path}.{key}" if path else str(key))
        elif isinstance(value, list):
            if value and all(isinstance(item, dict) for item in value):
                fields = sorted({key for item in value for key in item.keys()})
                containers.append({"path": path, "kind": "records", "count": len(value), "fields": fields})
            else:
                for index, child in enumerate(value[:3]):
                    walk(child, f"{path}[{index}]")

    walk(body, "dataBody")
    return {
        "source": "KB Securities Open API IVU10430",
        "response_schema_status": "received_fields_require_official_mapping",
        "top_level_keys": sorted(payload.keys()),
        "data_body_type": type(body).__name__,
        "containers": containers,
        "normalization_status": "not_normalized",
        "decision_use": "blocked_until_response_fields_are_verified",
    }


def main() -> None:
    """Manually inspect the official response field schema for one stock."""
    parser = argparse.ArgumentParser(description="Inspect KB IVU10430 investor-flow response schema.")
    parser.add_argument("stock_code", help="Six-digit domestic stock ticker, e.g. 005930")
    parser.add_argument("start_date", help="Start date YYYYMMDD")
    parser.add_argument("end_date", help="End date YYYYMMDD")
    parser.add_argument("--market", choices=("0", "1", "2"), default="1")
    parser.add_argument("--quantity", action="store_true", help="Request net-buy quantity instead of amount")
    parser.add_argument("--cumulative", action="store_true", help="Request cumulative rather than daily values")
    args = parser.parse_args()
    payload = fetch_investor_flow_raw(
        args.stock_code,
        args.start_date,
        args.end_date,
        market=args.market,
        by_amount=not args.quantity,
        cumulative=args.cumulative,
    )
    report = inspect_response_schema(payload)
    report.update({
        "stock_code": args.stock_code,
        "requested_period": {"start": args.start_date, "end": args.end_date},
        "market": args.market,
        "measure": "amount" if not args.quantity else "quantity",
        "aggregation": "cumulative" if args.cumulative else "daily",
    })
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
