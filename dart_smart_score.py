"""
DC 자비스 - DART 스마트발굴 v1.7
기업별 DART 공시검색(list.json)으로 최신 유효 정기보고서를 탐색한다.
정기보고서의 사업연도·보고서 종류·접수일을 확인한 뒤 재무 API를 조회한다.
분기·반기 손익은 당기 3개월(thstrm_amount)과 전년 동기(frmtrm_q_amount)를 비교한다.
실제 접수번호·접수일·보고서명·연결/별도 구분을 구성종목별로 보존한다.
흑자 기준 성장률만 점수화하고 적자·흑자 전환은 별도 상태로 보존한다.
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests
from pykrx import stock

DART_API_KEY = os.environ["DART_API_KEY"]
DART_FINANCIAL_URL = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"
DART_DISCLOSURE_URL = "https://opendart.fss.or.kr/api/list.json"

TOP_N_HOLDINGS = 5
REQUEST_DELAY_SEC = 0.3
HOLDINGS_RETRY_DELAYS = (1.0, 2.0)
MIN_COMPARABLE_WEIGHT_COVERAGE_PCT = 50.0
MAX_REPORT_AGE_DAYS = 450

FS_DIV_ATTEMPTS = ["CFS", "OFS"]
CORP_MAP_TIMESTAMP = None


def load_universe():
    universe = []
    try:
        with open("data/etf_top30.json", "r", encoding="utf-8") as f:
            ranking = json.load(f)
        for item in ranking.get("top30", []):
            universe.append((item["ticker"], item["name"]))
    except Exception as e:
        print(f"[경고] etf_top30.json 로드 실패: {e}")
    return universe


def load_corp_map():
    global CORP_MAP_TIMESTAMP
    with open("data/dart_corp_map.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    CORP_MAP_TIMESTAMP = data.get("timestamp")
    return data.get("mapping", {})


def find_holdings_date(ticker):
    last_error = None
    for i in range(10):
        candidate = (datetime.now() - timedelta(days=i)).strftime("%Y%m%d")
        for attempt, delay in enumerate((0.0, *HOLDINGS_RETRY_DELAYS)):
            if delay:
                time.sleep(delay)
            try:
                df = stock.get_etf_portfolio_deposit_file(ticker, candidate)
                if df is not None and not df.empty:
                    df.attrs["holdings_date"] = candidate
                    return df
                break
            except Exception as exc:
                last_error = exc
                print(
                    f"[경고] {ticker} 구성종목 조회 실패 "
                    f"(기준일 {candidate}, 재시도 {attempt + 1}/3): {exc}"
                )
                continue
        time.sleep(REQUEST_DELAY_SEC)
    if last_error:
        print(f"[경고] {ticker} 최근 10일 구성종목 최종 조회 실패: {last_error}")
    return None


def get_top_holdings(etf_ticker):
    df = find_holdings_date(etf_ticker)
    if df is None or df.empty:
        return [], {"holding_count": 0, "top_n_weight_pct": 0.0, "holdings_date": None}

    df = df.copy()
    df["금액"] = df["금액"].astype(float)
    total = df["금액"].sum()
    if total <= 0:
        return [], {"holding_count": 0, "top_n_weight_pct": 0.0, "holdings_date": None}

    df["계산비중"] = df["금액"] / total
    df = df.sort_values("계산비중", ascending=False)
    all_count = len(df)
    selected = df.head(TOP_N_HOLDINGS)
    meta = {
        "holding_count": all_count,
        "top_n_weight_pct": round(float(selected["계산비중"].sum()) * 100, 2),
        "holdings_date": df.attrs.get("holdings_date"),
    }
    return [(idx, round(row["계산비중"], 6)) for idx, row in selected.iterrows()], meta


def parse_amount(raw):
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def _report_period(report_name):
    """DART 공시명에서 정기보고서 종류와 대상 사업연도를 추출한다."""
    import re

    name = (report_name or "").strip()
    match = re.search(r"\((20\d{2})[./-](0[369]|12)\)", name)
    if not match:
        match = re.search(r"(20\d{2})\s*년?\s*(3분기|반기|1분기|사업)", name)
        if not match:
            return None
        year = int(match.group(1))
        label = match.group(2)
        code = {
            "3분기": "11014", "반기": "11012",
            "1분기": "11013", "사업": "11011",
        }[label]
        period_month = {"11014": 9, "11012": 6, "11013": 3, "11011": 12}[code]
    else:
        year = int(match.group(1))
        month = int(match.group(2))
        if "사업보고서" in name and month == 12:
            code = "11011"
        elif "반기보고서" in name and month == 6:
            code = "11012"
        elif "분기보고서" in name and month == 3:
            code = "11013"
        elif "분기보고서" in name and month == 9:
            code = "11014"
        else:
            return None
        period_month = month

    report_label = {
        "11011": "사업보고서", "11012": "반기보고서",
        "11013": "1분기보고서", "11014": "3분기보고서",
    }[code]
    period_label = {
        "11011": "연간", "11012": "4~6월",
        "11013": "1~3월", "11014": "7~9월",
    }[code]
    return {
        "year": year,
        "report_code": code,
        "report_name": report_label,
        "period_label": period_label,
        "period_key": year * 100 + period_month,
    }


def get_latest_periodic_reports(corp_code):
    """
    공시검색 API에서 회사별 최신 정기보고서를 찾는다.
    last_reprt_at=Y로 DART가 제공하는 최종보고서 기준으로 조회한다.
    """
    today = datetime.now()
    params = {
        "crtfc_key": DART_API_KEY,
        "corp_code": corp_code,
        "bgn_de": (today - timedelta(days=800)).strftime("%Y%m%d"),
        "end_de": today.strftime("%Y%m%d"),
        "last_reprt_at": "Y",
        "pblntf_ty": "A",
        "sort": "date",
        "sort_mth": "desc",
        "page_no": "1",
        "page_count": "100",
    }
    try:
        response = requests.get(DART_DISCLOSURE_URL, params=params, timeout=20)
        data = response.json()
    except Exception as exc:
        print(f"[경고] {corp_code} DART 공시목록 조회 실패: {exc}")
        return []

    if data.get("status") != "000":
        if data.get("status") != "013":
            print(f"[경고] {corp_code} DART 공시목록 오류: {data.get('status')} {data.get('message')}")
        return []

    candidates = []
    for item in data.get("list", []):
        report_name = item.get("report_nm", "")
        period = _report_period(report_name)
        if not period:
            continue
        receipt_no = item.get("rcept_no") or ""
        receipt_date = item.get("rcept_dt") or (receipt_no[:8] if len(receipt_no) >= 8 else "")
        if not receipt_date:
            continue
        candidates.append({
            **period,
            "filing_date": receipt_date,
            "receipt_no": receipt_no or None,
            "disclosure_name": report_name,
        })

    # 대상기간이 가장 최신인 보고서를 우선하고, 동일 기간이면 최근 접수본을 우선한다.
    candidates.sort(
        key=lambda item: (item["period_key"], item["filing_date"]),
        reverse=True,
    )
    return candidates


def get_net_income_growth(corp_code, corp_name, debug_shown):
    reports = get_latest_periodic_reports(corp_code)
    if not reports:
        return None, None

    for report in reports:
        filing_date = report.get("filing_date")
        try:
            filing_age_days = (datetime.now() - datetime.strptime(filing_date, "%Y%m%d")).days
        except (TypeError, ValueError):
            continue
        if filing_age_days > MAX_REPORT_AGE_DAYS:
            print(
                f"[정보] {corp_name} 최신 유효 후보가 {filing_age_days}일 전 공시로 "
                f"기준 초과({MAX_REPORT_AGE_DAYS}일), 오래된 실적 사용 중단"
            )
            break

        year = report["year"]
        reprt_code = report["report_code"]
        report_name = report["report_name"]
        period_label = report["period_label"]

        for fs_div in FS_DIV_ATTEMPTS:
            try:
                params = {
                    "crtfc_key": DART_API_KEY,
                    "corp_code": corp_code,
                    "bsns_year": str(year),
                    "reprt_code": reprt_code,
                    "fs_div": fs_div,
                }
                resp = requests.get(DART_FINANCIAL_URL, params=params, timeout=15)
                data = resp.json()

                if not debug_shown[0]:
                    print(
                        f"[디버그] DART 재무응답 예시(연도{year}, 보고서{reprt_code}, {fs_div}): "
                        f"status={data.get('status')}"
                    )
                    debug_shown[0] = True

                if data.get("status") != "000":
                    continue

                rows = [
                    row for row in data.get("list", [])
                    if row.get("sj_div") in ("IS", "CIS")
                    and row.get("account_nm") == "당기순이익"
                ]
                if not rows:
                    rows = [
                        row for row in data.get("list", [])
                        if row.get("sj_div") in ("IS", "CIS")
                        and "당기순이익" in (row.get("account_nm") or "")
                    ]
                if not rows:
                    continue

                row = next((item for item in rows if item.get("sj_div") == "CIS"), rows[0])
                this_term = parse_amount(row.get("thstrm_amount"))
                if reprt_code == "11011":
                    prev_raw = row.get("frmtrm_amount")
                    comparison_basis = "전년 연간"
                else:
                    prev_raw = row.get("frmtrm_q_amount")
                    comparison_basis = "전년 동기 3개월"
                    if prev_raw in (None, "", "-"):
                        continue

                prev_term = parse_amount(prev_raw)
                if this_term is None or prev_term is None:
                    continue

                # 순이익의 기준값이 0 이하이면 통상적인 성장률(%)은 경제적으로 유효하지 않다.
                # 절댓값 분모로 나누면 적자→흑자 전환이 수백 % 성장으로 왜곡되므로
                # 흑자성장과 손익전환을 별도 상태로 보존한다.
                growth_pct = None
                if prev_term > 0 and this_term > 0:
                    growth_pct = (this_term - prev_term) / prev_term * 100
                    growth_pct = max(-100, min(300, growth_pct))
                    growth_status = "흑자기준 성장률 계산"
                elif prev_term > 0 and this_term < 0:
                    growth_status = "적자전환"
                elif prev_term > 0 and this_term == 0:
                    growth_status = "순이익 0"
                elif prev_term <= 0 and this_term > 0:
                    growth_status = "흑자전환"
                elif prev_term < 0 and this_term == 0:
                    growth_status = "손익분기 도달"
                elif prev_term == 0 and this_term < 0:
                    growth_status = "적자전환"
                elif prev_term == 0 and this_term == 0:
                    growth_status = "순이익 0 유지"
                elif prev_term < 0 and this_term < 0:
                    if abs(this_term) < abs(prev_term):
                        growth_status = "적자지속·손실축소"
                    elif abs(this_term) > abs(prev_term):
                        growth_status = "적자지속·손실확대"
                    else:
                        growth_status = "적자지속·변동없음"
                else:
                    growth_status = "비교불가"

                metadata = {
                    "source": f"{year}년 {report_name} {fs_div} ({period_label})",
                    "report_year": year,
                    "report_code": reprt_code,
                    "report_name": report_name,
                    "disclosure_name": report.get("disclosure_name"),
                    "period_label": period_label,
                    "filing_date": report.get("filing_date"),
                    "filing_age_days": filing_age_days,
                    "receipt_no": report.get("receipt_no"),
                    "fs_div": fs_div,
                    "comparison_basis": comparison_basis,
                    "growth_status": growth_status,
                    "current_net_income_amount": this_term,
                    "prior_net_income_amount": prev_term,
                    "account_name": row.get("account_nm"),
                }
                return (round(growth_pct, 2) if growth_pct is not None else None), metadata

            except Exception as exc:
                print(
                    f"[경고] {corp_code} 재무조회 실패"
                    f"({year}/{reprt_code}/{fs_div}): {exc}"
                )
                continue

    return None, None

def score_growth(growth_pct):
    """순이익 성장률 점수: 0% 성장=50점, -100% 이하=0점, +100% 이상=100점."""
    if growth_pct is None:
        return None
    clipped = max(-100, min(100, growth_pct))
    return round(50 + clipped / 2)


def main():
    universe = load_universe()
    corp_map = load_corp_map()
    print(f"[디버그] 스캔 대상 {len(universe)}개 ETF, DART 매핑 {len(corp_map)}개 종목")

    debug_shown = [False]
    results = []

    for etf_ticker, etf_name in universe:
        try:
            holdings, holdings_meta = get_top_holdings(etf_ticker)
            if not holdings:
                print(f"[경고] {etf_name}({etf_ticker}) 구성종목 조회 실패")
                results.append({
                    "ticker": etf_ticker,
                    "name": etf_name,
                    "smart_score": None,
                    "analysis_status": "구성종목 미확보",
                    "analysis_reason": "KRX 구성종목 원천 조회 실패로 편입종목을 확인하지 못함",
                    "holdings_total_count": holdings_meta.get("holding_count", 0),
                    "top_n_holdings_count": 0,
                    "top_n_weight_coverage_pct": 0.0,
                    "mapped_weight_coverage_pct": 0.0,
                    "financial_data_weight_coverage_pct": 0.0,
                    "growth_comparable_weight_coverage_pct": 0.0,
                    "holdings_date": holdings_meta.get("holdings_date"),
                    "holdings": [],
                })
                continue

            holding_scores = []
            mapped_weight = 0.0
            for stock_code, weight in holdings:
                corp_info = corp_map.get(stock_code)
                if not corp_info:
                    print(f"[정보] {etf_name} 구성종목 {stock_code} DART 매핑 없음(상장사 아닐 수 있음), 스킵")
                    continue
                mapped_weight += weight

                growth_pct, source_meta = get_net_income_growth(
                    corp_info["corp_code"], corp_info["corp_name"], debug_shown
                )
                time.sleep(REQUEST_DELAY_SEC)

                if source_meta is None:
                    print(f"[정보] {corp_info['corp_name']}({stock_code}) 유효한 순이익 자료 미확보")
                    continue

                holding_scores.append(
                    {
                        "stock_code": stock_code,
                        "corp_name": corp_info["corp_name"],
                        "weight": weight,
                        "net_income_growth_pct": growth_pct,
                        **source_meta,
                    }
                )
                print(
                    f"[디버그] {corp_info['corp_name']} 사용된 기준: {source_meta['source']} "
                    f"· 접수일 {source_meta['filing_date']} · "
                    f"손익상태 {source_meta['growth_status']} · 성장률 {growth_pct}"
                )

            if not holding_scores:
                status = "DART 매핑없음" if mapped_weight <= 0 else "재무자료 미확보"
                print(f"[경고] {etf_name}({etf_ticker}) {status}")
                results.append({
                    "ticker": etf_ticker,
                    "name": etf_name,
                    "smart_score": None,
                    "analysis_status": status,
                    "analysis_reason": "상위 구성종목에서 DART 재무자료를 확보하지 못함",
                    "holdings_total_count": holdings_meta["holding_count"],
                    "top_n_holdings_count": len(holdings),
                    "top_n_weight_coverage_pct": holdings_meta["top_n_weight_pct"],
                    "mapped_weight_coverage_pct": round(mapped_weight * 100, 2),
                    "financial_data_weight_coverage_pct": 0.0,
                    "growth_comparable_weight_coverage_pct": 0.0,
                    "holdings_date": holdings_meta["holdings_date"],
                    "holdings": [],
                })
                continue

            financial_weight = sum(h["weight"] for h in holding_scores)
            comparable = [h for h in holding_scores if h.get("net_income_growth_pct") is not None]
            comparable_weight = sum(h["weight"] for h in comparable)
            financial_coverage_pct = round(financial_weight * 100, 2)
            comparable_coverage_pct = round(comparable_weight * 100, 2)

            weighted_growth = None
            smart_score = None
            score_capped = None
            if comparable_weight > 0:
                weighted_growth = sum(
                    h["net_income_growth_pct"] * (h["weight"] / comparable_weight)
                    for h in comparable
                )
            if comparable_coverage_pct >= MIN_COMPARABLE_WEIGHT_COVERAGE_PCT:
                smart_score = score_growth(weighted_growth)
                score_capped = "상단" if weighted_growth >= 100 else "하단" if weighted_growth <= -100 else None
                analysis_status = "부분분석 참고가능"
            elif comparable_weight > 0:
                analysis_status = "대표성 부족"
            else:
                analysis_status = "손익전환·적자 상태로 성장률 비교불가"

            results.append(
                {
                    "ticker": etf_ticker,
                    "name": etf_name,
                    "smart_score": smart_score,
                    "weighted_avg_growth_pct": round(weighted_growth, 2) if weighted_growth is not None else None,
                    "scored_holdings_count": len(comparable),
                    "financial_holdings_count": len(holding_scores),
                    "holdings_total_count": holdings_meta["holding_count"],
                    "top_n_holdings_count": len(holdings),
                    "top_n_weight_coverage_pct": holdings_meta['top_n_weight_pct'],
                    "mapped_weight_coverage_pct": round(mapped_weight * 100, 2),
                    "financial_data_weight_coverage_pct": financial_coverage_pct,
                    "growth_comparable_weight_coverage_pct": comparable_coverage_pct,
                    "scored_weight_coverage_pct": comparable_coverage_pct,
                    "analysis_status": analysis_status,
                    "analysis_reason": (
                        f"흑자 기준 성장률 비교 가능 편입비중 {comparable_coverage_pct}% "
                        f"(최소 기준 {MIN_COMPARABLE_WEIGHT_COVERAGE_PCT}%)"
                    ),
                    "score_capped": score_capped,
                    "analysis_scope": f"상위 {TOP_N_HOLDINGS}개 구성종목 부분분석",
                    "holdings_date": holdings_meta["holdings_date"],
                    "financial_data_as_of": max(
                        (h["filing_date"] for h in holding_scores if h.get("filing_date")),
                        default=None,
                    ),
                    "oldest_financial_data_as_of": min(
                        (h["filing_date"] for h in holding_scores if h.get("filing_date")),
                        default=None,
                    ),
                    "stale_financial_holding_count": sum(
                        1 for h in holding_scores if h.get("filing_age_days", 0) > MAX_REPORT_AGE_DAYS
                    ),
                    "report_periods": sorted({
                        f"{h['report_year']} {h['report_name']} ({h['period_label']})"
                        for h in holding_scores
                    }),
                    "holdings": holding_scores,
                }
            )
            print(f"[디버그] {etf_name}({etf_ticker}) 부분분석 점수 {smart_score} · 상위{TOP_N_HOLDINGS} 비중 {holdings_meta['top_n_weight_pct']}% · 분석완료 비중 {round(sum(h['weight'] for h in holding_scores)*100,2)}%")

        except Exception as e:
            print(f"[경고] {etf_name}({etf_ticker}) 처리 중 오류: {e}")
            results.append({
                "ticker": etf_ticker,
                "name": etf_name,
                "smart_score": None,
                "analysis_status": "분석오류",
                "analysis_reason": f"처리 중 예외 발생: {type(e).__name__}",
                "financial_data_weight_coverage_pct": 0.0,
                "growth_comparable_weight_coverage_pct": 0.0,
                "holdings": [],
            })

    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "corp_map_timestamp": CORP_MAP_TIMESTAMP,
        "universe_count": len(universe),
        "scored_count": sum(1 for item in results if item.get("smart_score") is not None),
        "analyzed_count": sum(1 for item in results if item.get("holdings")),
        "unavailable_count": sum(1 for item in results if item.get("smart_score") is None),
        "status_counts": {
            status: sum(1 for item in results if item.get("analysis_status") == status)
            for status in sorted({item.get("analysis_status", "상태미분류") for item in results})
        },
        "results": results,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/dart_smart_scores.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"[디버그] 총 {len(results)}개 ETF 스마트점수 산출 완료")


if __name__ == "__main__":
    main()
