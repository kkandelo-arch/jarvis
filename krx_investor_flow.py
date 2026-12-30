"""KRX 무료 공식 투자자별 순매수 수집기 (API 키·로그인 불필요).

수집 항목:
1. 국내 전 상장주식(KOSPI/KOSDAQ) 기관·외국인 순매수 (KRX MDCSTAT02401)
2. ETF 전체 시장 투자자별(기관·외국인·개인) 순매수 합계 (KRX MDCSTAT04901)
3. 보유 및 매수검토 ETF 개별 투자자별 순매수 (KRX MDCSTAT04801)
4. ETFRO 전체 구성종목(full_list=True) 기반 ETF별 국내 편입기업 기관·외국인 순매수 교차 요약

주의: 수급 데이터는 참고·우선순위 관찰 자료이며 ETF 자체 판정 모델 점수를 임의로 변경하지 않는다.
"""
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from krx_web_session import create_krx_session_or_anonymous

KRX_JSON_URL = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
KRX_REFERER = "https://data.krx.co.kr/contents/MDC/MDI/mdiLoader/index.cmd?menuId=MDC0201020303"
ETF_MASTER_PATH = Path("data/etf_master_list.json")
HOLDINGS_PATH = Path("data/holdings.json")
ACTIONS_PATH = Path("data/investment_actions.json")
ETFRO_PATH = Path("data/etfro_holdings.json")
OUTPUT_PATH = Path("data/krx_investor_flow.json")
REQUEST_DELAY = 0.12
TIMEOUT = 20
KST = timezone(timedelta(hours=9))


def _now_timestamps():
    now_utc = datetime.now(timezone.utc)
    now_kst = now_utc.astimezone(KST)
    return now_utc.isoformat(), now_kst.strftime("%Y-%m-%d %H:%M:%S KST")


def _load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _to_int(val):
    if val is None:
        return None
    s = str(val).replace(",", "").strip()
    if not s or s == "-":
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _to_eok(krw):
    return round(krw / 1e8, 2) if krw is not None else None


def _krx_post(session, payload):
    resp = session.post(
        KRX_JSON_URL,
        data=payload,
        headers={"Referer": KRX_REFERER, "X-Requested-With": "XMLHttpRequest"},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_stock_investor_net_buy(session, target_date_yyyymmdd):
    """전 종목 기관(7050)·외국인(9000) 당일 순매수 금액/수량 수집."""
    stocks = {}
    errors = []
    for inv_code, key_prefix in (("7050", "institution"), ("9000", "foreign")):
        try:
            data = _krx_post(session, {
                "bld": "dbms/MDC/STAT/standard/MDCSTAT02401",
                "locale": "ko_KR",
                "mktId": "ALL",
                "invstTpCd": inv_code,
                "strtDd": target_date_yyyymmdd,
                "endDd": target_date_yyyymmdd,
                "share": "1",
                "money": "1",
                "csvxls_isNo": "false",
            })
            rows = data.get("output") or []
            for r in rows:
                code = str(r.get("ISU_SRT_CD") or "").strip().zfill(6)
                if not code or code == "000000":
                    continue
                entry = stocks.setdefault(code, {"name": str(r.get("ISU_NM") or "").strip()})
                if not entry["name"] and r.get("ISU_NM"):
                    entry["name"] = str(r.get("ISU_NM")).strip()
                net_val = _to_int(r.get("NETBID_TRDVAL"))
                net_vol = _to_int(r.get("NETBID_TRDVOL"))
                entry[f"{key_prefix}_net_krw"] = net_val
                entry[f"{key_prefix}_net_eok"] = _to_eok(net_val)
                entry[f"{key_prefix}_net_vol"] = net_vol
        except Exception as exc:
            errors.append({"endpoint": f"MDCSTAT02401:{inv_code}", "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        time.sleep(REQUEST_DELAY)

    for entry in stocks.values():
        inst = entry.get("institution_net_krw")
        frgn = entry.get("foreign_net_krw")
        if inst is not None or frgn is not None:
            entry["combined_net_eok"] = _to_eok((inst or 0) + (frgn or 0))
    return stocks, errors


def _parse_int(val):
    if val is None:
        return 0
    s = str(val).replace(",", "").strip()
    if not s or s == "-":
        return 0
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return 0


def _parse_investor_breakdown(rows):
    """KRX 투자자별 거래실적(04801/04901) 행을 기관/외국인/개인/기타법인 순매수로 정확히 집계."""
    by_name = {}
    for row in rows or []:
        name = str(row.get("INVST_TP_NM") or row.get("INVST_NM") or "").strip()
        if not name:
            continue
        val = _parse_int(row.get("NETBID_TRDVAL"))
        by_name[name] = val

    inst_detail_keys = ("금융투자", "보험", "투신", "사모", "은행", "기타금융", "연기금", "연기금 등", "연기금등")
    if "기관합계" in by_name:
        inst_krw = by_name["기관합계"]
    elif "기관" in by_name:
        inst_krw = by_name["기관"]
    else:
        inst_krw = sum(by_name[k] for k in inst_detail_keys if k in by_name)

    if "외국인합계" in by_name:
        for_krw = by_name["외국인합계"]
    else:
        for_krw = by_name.get("외국인", 0) + by_name.get("기타외국인", 0)

    ind_krw = by_name.get("개인", 0)
    other_krw = by_name.get("기타법인", 0)

    return {
        "institution_net_krw": inst_krw,
        "institution_net_eok": round(inst_krw / 1e8, 2),
        "foreign_net_krw": for_krw,
        "foreign_net_eok": round(for_krw / 1e8, 2),
        "individual_net_krw": ind_krw,
        "individual_net_eok": round(ind_krw / 1e8, 2),
        "other_corp_net_krw": other_krw,
        "other_corp_net_eok": round(other_krw / 1e8, 2),
    }


def fetch_etf_isin_map(session):
    """KRX ETF 전종목 기본정보(MDCSTAT04601)에서 ticker -> ISIN 매핑 조회."""
    data = _krx_post(session, {
        "bld": "dbms/MDC/STAT/standard/MDCSTAT04601",
        "locale": "ko_KR",
        "share": "1",
        "csvxls_isNo": "false",
    })
    mapping = {}
    for row in data.get("output") or []:
        tk = str(row.get("ISU_SRT_CD") or "").strip().upper()
        isin = str(row.get("ISU_CD") or "").strip()
        if tk and isin:
            mapping[tk] = isin
    return mapping


def fetch_etf_market_investor_flow(session, target_date_yyyymmdd):
    """ETF 전체 시장 투자자별 거래실적 (KRX MDCSTAT04801)."""
    data = _krx_post(session, {
        "bld": "dbms/MDC/STAT/standard/MDCSTAT04801",
        "locale": "ko_KR",
        "inqTpCd": "1",
        "trdVolVal": "2",
        "askBid": "3",
        "strtDd": target_date_yyyymmdd,
        "endDd": target_date_yyyymmdd,
        "money": "1",
        "csvxls_isNo": "false",
    })
    return _parse_investor_breakdown(data.get("output") or [])


def fetch_single_etf_investor_flow(session, isin, target_date_yyyymmdd):
    """개별 ETF 종목 투자자별 거래실적 (KRX MDCSTAT04901)."""
    data = _krx_post(session, {
        "bld": "dbms/MDC/STAT/standard/MDCSTAT04901",
        "locale": "ko_KR",
        "inqTpCd": "1",
        "trdVolVal": "2",
        "askBid": "3",
        "isuCd": isin,
        "strtDd": target_date_yyyymmdd,
        "endDd": target_date_yyyymmdd,
        "money": "1",
        "csvxls_isNo": "false",
    })
    return _parse_investor_breakdown(data.get("output") or [])


def _collect_priority_etf_tickers():
    tickers = []
    seen = set()

    def add(tk):
        tk = str(tk or "").strip().upper()
        if tk and tk not in seen:
            seen.add(tk)
            tickers.append(tk)

    holdings = _load(HOLDINGS_PATH, [])
    if isinstance(holdings, list):
        for h in holdings:
            add(h.get("ticker"))

    actions_doc = _load(ACTIONS_PATH, {})
    for a in actions_doc.get("actions") or []:
        if a.get("action") in ("매수 검토", "매수 검토(가격 주의)", "분할 매수 검토") or a.get("holding") is True:
            add(a.get("ticker"))
    return tickers[:40]


def build_etf_constituent_flow_summaries(etfro_data, stocks_flow):
    """ETFRO full_list=True 국내 편입기업과 KRX 전종목 수급을 교차 매핑."""
    records = (etfro_data or {}).get("records") or {}
    if not isinstance(records, dict) or not stocks_flow:
        return {}
    summaries = {}
    for etf_ticker, rec in records.items():
        if rec.get("status") != "OK" or rec.get("full_list") is not True:
            continue
        matched = []
        matched_weight = 0.0
        weighted_inst = 0.0
        weighted_frgn = 0.0
        sum_inst_eok = 0.0
        sum_frgn_eok = 0.0
        for row in rec.get("rows") or []:
            code = str(row.get("code") or row.get("symbol") or "").strip().zfill(6)
            if len(code) != 6 or not code.isdigit():
                continue
            sf = stocks_flow.get(code)
            if not sf:
                continue
            try:
                w = float(row.get("weight_pct") or 0.0)
            except (TypeError, ValueError):
                w = 0.0
            if w <= 0:
                continue
            inst = sf.get("institution_net_eok") or 0.0
            frgn = sf.get("foreign_net_eok") or 0.0
            matched_weight += w
            sum_inst_eok += inst
            sum_frgn_eok += frgn
            weighted_inst += inst * (w / 100.0)
            weighted_frgn += frgn * (w / 100.0)
            matched.append({
                "code": code,
                "name": sf.get("name") or row.get("name") or code,
                "weight_pct": round(w, 2),
                "institution_net_eok": sf.get("institution_net_eok"),
                "foreign_net_eok": sf.get("foreign_net_eok"),
                "combined_net_eok": sf.get("combined_net_eok"),
            })
        if not matched:
            continue
        matched.sort(key=lambda x: abs(x.get("combined_net_eok") or 0.0), reverse=True)
        summaries[str(etf_ticker)] = {
            "holdings_source": "ETFRO_JSON(full_list)",
            "holdings_as_of": rec.get("as_of"),
            "matched_domestic_count": len(matched),
            "matched_domestic_weight_pct": round(matched_weight, 2),
            "sum_institution_net_eok": round(sum_inst_eok, 2),
            "sum_foreign_net_eok": round(sum_frgn_eok, 2),
            "weighted_institution_net_eok": round(weighted_inst, 2),
            "weighted_foreign_net_eok": round(weighted_frgn, 2),
            "top_movers": matched[:5],
        }
    return summaries


def main():
    etf_master = _load(ETF_MASTER_PATH, {})
    raw_date = str(etf_master.get("date_used") or "")[:10]
    target_yyyymmdd = raw_date.replace("-", "")
    date_used = f"{target_yyyymmdd[:4]}-{target_yyyymmdd[4:6]}-{target_yyyymmdd[6:8]}" if len(target_yyyymmdd) == 8 else raw_date
    ts_utc, ts_kst = _now_timestamps()
    if len(target_yyyymmdd) != 8:
        report = {
            "timestamp": ts_utc,
            "collected_at_kst": ts_kst,
            "status": "master_date_missing",
            "date_used": None,
            "source": "KRX 정보데이터시스템 무료 공식 조회 (MDCSTAT02401/04801/04901)",
            "stock_count": 0,
            "stocks": {},
            "etf_market_flow": {},
            "etf_flows": {},
            "etf_constituent_flows": {},
            "errors": ["etf_master_list.json date_used missing"],
        }
        _save(OUTPUT_PATH, report)
        print(json.dumps({"status": report["status"]}, ensure_ascii=False))
        return

    _sess_res = create_krx_session_or_anonymous()
    session = _sess_res[0] if isinstance(_sess_res, tuple) else _sess_res
    errors = []

    stocks, stock_errors = fetch_stock_investor_net_buy(session, target_yyyymmdd)
    errors.extend(stock_errors)

    etf_market_flow = {}
    try:
        etf_market_flow = fetch_etf_market_investor_flow(session, target_yyyymmdd)
    except Exception as exc:
        errors.append({"endpoint": "MDCSTAT04801", "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
    time.sleep(REQUEST_DELAY)

    isin_by_ticker = {}
    for row in etf_master.get("etfs") or []:
        if not isinstance(row, dict):
            continue
        tk = str(row.get("ticker") or row.get("ISU_SRT_CD") or "").strip().upper()
        isin = str(row.get("isin") or row.get("ISU_CD") or "").strip()
        if tk and isin:
            isin_by_ticker[tk] = isin
    if len(isin_by_ticker) < 10:
        try:
            isin_by_ticker.update(fetch_etf_isin_map(session))
        except Exception as exc:
            errors.append({"endpoint": "MDCSTAT04601", "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        time.sleep(REQUEST_DELAY)

    etf_flows = {}
    for tk in _collect_priority_etf_tickers():
        isin = isin_by_ticker.get(tk)
        if not isin:
            continue
        try:
            etf_flows[tk] = fetch_single_etf_investor_flow(session, isin, target_yyyymmdd)
        except Exception as exc:
            errors.append({"endpoint": f"MDCSTAT04901:{tk}", "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        time.sleep(REQUEST_DELAY)

    etfro_data = _load(ETFRO_PATH, {})
    etf_constituent_flows = build_etf_constituent_flow_summaries(etfro_data, stocks)

    ts_utc_done, ts_kst_done = _now_timestamps()
    status = "success" if stocks and not errors else ("success_with_warnings" if stocks else "source_unavailable")
    report = {
        "timestamp": ts_utc_done,
        "collected_at_kst": ts_kst_done,
        "status": status,
        "date_used": date_used,
        "source": "KRX 정보데이터시스템 무료 공식 조회 (MDCSTAT02401/04801/04901)",
        "auth_required": False,
        "stock_count": len(stocks),
        "etf_flow_count": len(etf_flows),
        "etf_constituent_flow_count": len(etf_constituent_flows),
        "etf_market_flow": etf_market_flow,
        "etf_flows": etf_flows,
        "etf_constituent_flows": etf_constituent_flows,
        "stocks": stocks,
        "errors": errors,
    }
    _save(OUTPUT_PATH, report)
    print(json.dumps({
        "status": status,
        "date_used": date_used,
        "collected_at_kst": ts_kst_done,
        "stock_count": len(stocks),
        "etf_flow_count": len(etf_flows),
        "etf_constituent_flow_count": len(etf_constituent_flows),
        "errors_count": len(errors),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
