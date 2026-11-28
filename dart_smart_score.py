"""
DC 자비스 - DART 스마트발굴 v1.5
당해 연도 3분기 -> 반기 -> 1분기 -> 전년도 연간 순으로 최신 공시를 우선 사용한다.
분기·반기 손익은 당기 3개월(thstrm_amount)과 전년 동기(frmtrm_q_amount)를 비교한다.
실제 접수일과 보고서 코드, 연결/별도 구분을 구성종목별로 보존한다.
개별 종목 증가율은 -100%~+300% 범위로 클리핑한 뒤 가중평균한다.
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests
from pykrx import stock

DART_API_KEY = os.environ["DART_API_KEY"]
DART_FINANCIAL_URL = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"

TOP_N_HOLDINGS = 5
REQUEST_DELAY_SEC = 0.3

CUR_YEAR = datetime.now().year
REPORT_ATTEMPTS = [
    (CUR_YEAR, "11014", "3분기보고서", "7~9월"),
    (CUR_YEAR, "11012", "반기보고서", "4~6월"),
    (CUR_YEAR, "11013", "1분기보고서", "1~3월"),
    (CUR_YEAR - 1, "11011", "사업보고서", "연간"),
]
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
    for i in range(10):
        candidate = (datetime.now() - timedelta(days=i)).strftime("%Y%m%d")
        try:
            df = stock.get_etf_portfolio_deposit_file(ticker, candidate)
            if not df.empty:
                df.attrs["holdings_date"] = candidate
                return df
        except Exception:
            continue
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


def get_net_income_growth(corp_code, corp_name, debug_shown):
    for year, reprt_code, report_name, period_label in REPORT_ATTEMPTS:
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
                    print(f"[디버그] DART 응답 예시(연도{year}, 보고서{reprt_code}, {fs_div}): status={data.get('status')}")
                    debug_shown[0] = True

                if data.get("status") != "000":
                    continue

                rows = [
                    r for r in data.get("list", [])
                    if r.get("sj_div") in ("IS", "CIS")
                    and r.get("account_nm") == "당기순이익"
                ]
                if not rows:
                    rows = [
                        r for r in data.get("list", [])
                        if r.get("sj_div") in ("IS", "CIS")
                        and "당기순이익" in (r.get("account_nm") or "")
                    ]
                if not rows:
                    continue

                # 연결 손익계산서의 당기순이익 행을 우선 선택한다.
                row = next((r for r in rows if r.get("sj_div") == "CIS"), rows[0])
                this_term = parse_amount(row.get("thstrm_amount"))
                if reprt_code == "11011":
                    prev_raw = row.get("frmtrm_amount")
                    comparison_basis = "전년 연간"
                else:
                    # 분기·반기 손익계산서의 전년 동기 3개월 금액을 우선 사용한다.
                    prev_raw = row.get("frmtrm_q_amount")
                    comparison_basis = "전년 동기 3개월"
                    # 전년 동기 3개월 값이 없으면 연간/누적 값으로 대체하지 않는다.
                    if prev_raw in (None, "", "-"):
                        continue

                prev_term = parse_amount(prev_raw)
                if this_term is None or prev_term is None or prev_term == 0:
                    continue

                growth_pct = (this_term - prev_term) / abs(prev_term) * 100
                growth_pct = max(-100, min(300, growth_pct))
                receipt_no = row.get("rcept_no") or ""
                filing_date = receipt_no[:8] if len(receipt_no) >= 8 else None
                source = f"{year}년 {report_name} {fs_div} ({period_label})"
                metadata = {
                    "source": source,
                    "report_year": year,
                    "report_code": reprt_code,
                    "report_name": report_name,
                    "period_label": period_label,
                    "filing_date": filing_date,
                    "receipt_no": receipt_no or None,
                    "fs_div": fs_div,
                    "comparison_basis": comparison_basis,
                }
                return round(growth_pct, 2), metadata

            except Exception as e:
                print(f"[경고] {corp_code} DART 조회 실패({year}/{reprt_code}/{fs_div}): {e}")
                continue

    return None, None

def score_growth(growth_pct):
    if growth_pct is None:
        return None
    clipped = max(-30, min(100, growth_pct))
    return round((clipped + 30) * 100 / 130)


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
                print(f"[경고] {etf_name}({etf_ticker}) 구성종목 조회 실패, 스킵")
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

                if growth_pct is None:
                    print(f"[정보] {corp_info['corp_name']}({stock_code}) 순이익 데이터 조회 실패, 스킵")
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
                print(f"[디버그] {corp_info['corp_name']} 사용된 기준: {source_meta['source']} · 접수일 {source_meta['filing_date']}, 증가율 {growth_pct}%")

            if not holding_scores:
                print(f"[경고] {etf_name}({etf_ticker}) 유효한 재무데이터 없음, 스킵")
                continue

            total_weight = sum(h["weight"] for h in holding_scores)
            weighted_growth = sum(
                h["net_income_growth_pct"] * (h["weight"] / total_weight) for h in holding_scores
            )
            smart_score = score_growth(weighted_growth)

            results.append(
                {
                    "ticker": etf_ticker,
                    "name": etf_name,
                    "smart_score": smart_score,
                    "weighted_avg_growth_pct": round(weighted_growth, 2),
                    "scored_holdings_count": len(holding_scores),
                    "holdings_total_count": holdings_meta["holding_count"],
                    "top_n_holdings_count": len(holdings),
                    "top_n_weight_coverage_pct": holdings_meta['top_n_weight_pct'],
                    "mapped_weight_coverage_pct": round(mapped_weight * 100, 2),
                    "scored_weight_coverage_pct": round(sum(h["weight"] for h in holding_scores) * 100, 2),
                    "analysis_scope": f"상위 {TOP_N_HOLDINGS}개 구성종목 부분분석",
                    "holdings_date": holdings_meta["holdings_date"],
                    "financial_data_as_of": max(
                        (h["filing_date"] for h in holding_scores if h.get("filing_date")),
                        default=None,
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
            print(f"[경고] {etf_name}({etf_ticker}) 처리 중 오류, 스킵: {e}")
            continue

    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "corp_map_timestamp": CORP_MAP_TIMESTAMP,
        "scored_count": len(results),
        "results": results,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/dart_smart_scores.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"[디버그] 총 {len(results)}개 ETF 스마트점수 산출 완료")


if __name__ == "__main__":
    main()
