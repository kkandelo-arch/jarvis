"""
DC 자비스 - DART 스마트발굴 (v1.4 - 개별 종목 증가율 극단치 클리핑 추가)
반기(가장 최신) -> 1분기 -> 작년 3분기 -> 작년 연간 순으로 시도해 가장 최근 실적을 우선 사용
전기 금액이 0에 가까워 증가율(%)이 비정상적으로 폭발하는 걸 막기 위해
개별 종목 단위에서 -100%~+300% 범위로 먼저 클리핑한 뒤 가중평균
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
DART_FINANCIAL_CACHE = {}

CUR_YEAR = datetime.now().year
REPORT_ATTEMPTS = [
    (CUR_YEAR, "11014"),       # 올해 3분기보고서 (11월 공시)
    (CUR_YEAR, "11012"),       # 올해 반기보고서
    (CUR_YEAR, "11013"),       # 올해 1분기보고서
    (CUR_YEAR - 1, "11011"),   # 작년 사업보고서(연간)
]
FS_DIV_ATTEMPTS = ["CFS", "OFS"]


def load_universe():
    universe = []
    try:
        with open("data/etf_top30.json", "r", encoding="utf-8") as f:
            ranking = json.load(f)
        for item in ranking.get("top30", []):
            universe.append((item["ticker"], item["name"]))
    except Exception as e:
        print(f"[경고] etf_top30.json 로드 실패: {e}")
    seen = {ticker for ticker, _ in universe}
    try:
        with open("data/holdings.json", "r", encoding="utf-8") as f:
            held = json.load(f)
        for item in held if isinstance(held, list) else []:
            ticker = str(item.get("ticker") or "").strip()
            if ticker and ticker not in seen:
                universe.append((ticker, item.get("name") or ticker))
                seen.add(ticker)
        print(f"[디버그] DART 분석 유니버스: 거래대금 상위 + 보유종목, 총 {len(universe)}개")
    except FileNotFoundError:
        pass
    return universe


def load_corp_map():
    with open("data/dart_corp_map.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("mapping", {})


def find_holdings_date(ticker):
    for i in range(10):
        candidate = (datetime.now() - timedelta(days=i)).strftime("%Y%m%d")
        try:
            df = stock.get_etf_portfolio_deposit_file(ticker, candidate)
            if not df.empty:
                return df
        except Exception:
            continue
    return None


def get_top_holdings(etf_ticker):
    df = find_holdings_date(etf_ticker)
    if df is None or df.empty:
        return []

    df = df.copy()
    df["금액"] = df["금액"].astype(float)
    total = df["금액"].sum()
    if total <= 0:
        return []

    df["계산비중"] = df["금액"] / total
    df = df.sort_values("계산비중", ascending=False).head(TOP_N_HOLDINGS)

    return [(idx, round(row["계산비중"], 4)) for idx, row in df.iterrows()]


def parse_amount(raw):
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def get_net_income_growth(corp_code, corp_name, debug_shown):
    if corp_code in DART_FINANCIAL_CACHE:
        return DART_FINANCIAL_CACHE[corp_code]
    for year, reprt_code in REPORT_ATTEMPTS:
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
                    print(f"[DART 조회상태] {corp_name} {year}/{reprt_code}/{fs_div}: {data.get('status')} {data.get('message', '')}")
                    continue

                rows = [r for r in data.get("list", []) if r.get("account_nm") == "당기순이익"]
                if not rows:
                    rows = [r for r in data.get("list", []) if "당기순이익" in (r.get("account_nm") or "")]
                if not rows:
                    # 3분기 보고서에서는 '분기순이익' 명칭으로 제공되는 회사가 있어 보완
                    rows = [r for r in data.get("list", []) if "분기순이익" in (r.get("account_nm") or "")]
                if not rows:
                    if reprt_code == "11014":
                        account_names = sorted({r.get("account_nm", "") for r in data.get("list", []) if r.get("account_nm")})
                        print(f"[DART 3분기 계정 미확인] {corp_name}: 계정명 일부={account_names[:18]}")
                    continue

                row = rows[0]
                this_term = parse_amount(row.get("thstrm_amount"))
                prev_term = parse_amount(row.get("frmtrm_amount"))

                if this_term is None or prev_term is None or prev_term == 0:
                    if reprt_code == "11014":
                        print(
                            f"[DART 3분기 금액 미사용] {corp_name}: "
                            f"계정={row.get('account_nm')}, 당기={row.get('thstrm_amount')}, "
                            f"전기={row.get('frmtrm_amount')}"
                        )
                    continue

                growth_pct = (this_term - prev_term) / abs(prev_term) * 100
                # 전기 금액이 0에 가까우면 %가 수천~수만%로 폭발하는 착시가 생기므로,
                # 개별 종목 단위에서 먼저 상한선을 씌워 가중평균 왜곡을 방지
                growth_pct = max(-100, min(300, growth_pct))
                period_label = f"{year}년 보고서{reprt_code} {fs_div} ({row.get('thstrm_nm')} vs {row.get('frmtrm_nm')})"
                result = (round(growth_pct, 2), period_label)
                DART_FINANCIAL_CACHE[corp_code] = result
                return result

            except Exception as e:
                print(f"[경고] {corp_code} DART 조회 실패({year}/{reprt_code}/{fs_div}): {e}")
                continue

    DART_FINANCIAL_CACHE[corp_code] = (None, None)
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
            holdings = get_top_holdings(etf_ticker)
            if not holdings:
                print(f"[경고] {etf_name}({etf_ticker}) 구성종목 조회 실패: DART 점수 미산출로 결과에 보존")
                results.append({
                    "ticker": etf_ticker,
                    "name": etf_name,
                    "smart_score": None,
                    "weighted_avg_growth_pct": None,
                    "scored_holdings_count": 0,
                    "coverage_pct": 0,
                    "top_holdings_count": 0,
                    "dart_applicable": None,
                    "dart_applicable_weight_pct": None,
                    "report_periods": [],
                    "holdings": [],
                    "status": "구성종목 데이터 미확보: DART 점수 미반영"
                })
                continue

            holding_scores = []
            dart_eligible = [(stock_code, weight, corp_map.get(stock_code)) for stock_code, weight in holdings]
            dart_eligible = [(code, weight, info) for code, weight, info in dart_eligible if info]
            total_top_weight = sum(weight for _, weight in holdings)
            eligible_weight = sum(weight for _, weight, _ in dart_eligible)
            applicable_weight_pct = round(eligible_weight / total_top_weight * 100, 1) if total_top_weight else 0
            if not dart_eligible:
                results.append({
                    "ticker": etf_ticker, "name": etf_name, "smart_score": None,
                    "weighted_avg_growth_pct": None, "scored_holdings_count": 0,
                    "coverage_pct": 0, "top_holdings_count": len(holdings),
                    "dart_applicable": False, "dart_applicable_weight_pct": 0,
                    "holdings": [], "status": "DART 비적용: 국내 DART 대상 구성종목 없음"
                })
                print(f"[정보] {etf_name}({etf_ticker}) 국내 DART 대상 구성종목 없음")
                continue

            for stock_code, weight, corp_info in dart_eligible:

                growth_pct, source = get_net_income_growth(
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
                        "source": source,
                    }
                )
                print(f"[디버그] {corp_info['corp_name']} 사용된 기준: {source}, 증가율 {growth_pct}%")

            if not holding_scores:
                results.append({
                    "ticker": etf_ticker, "name": etf_name, "smart_score": None,
                    "weighted_avg_growth_pct": None, "scored_holdings_count": 0,
                    "coverage_pct": 0, "top_holdings_count": len(holdings),
                    "dart_applicable": applicable_weight_pct >= 30,
                    "dart_applicable_weight_pct": applicable_weight_pct,
                    "holdings": [], "status": "DART 대상 종목의 재무데이터 미확보"
                })
                print(f"[경고] {etf_name}({etf_ticker}) 유효한 재무데이터 없음")
                continue

            scored_weight = sum(h["weight"] for h in holding_scores)
            coverage_pct = round(scored_weight / eligible_weight * 100, 1) if eligible_weight else 0
            total_weight = scored_weight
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
                    "coverage_pct": coverage_pct,
                    "top_holdings_count": len(holdings),
                    "dart_applicable": applicable_weight_pct >= 30,
                    "dart_applicable_weight_pct": applicable_weight_pct,
                    "report_periods": sorted({h["source"] for h in holding_scores}),
                    "status": "정상" if coverage_pct >= 60 and len(holding_scores) >= 2 and applicable_weight_pct >= 30 else "커버리지 부족",
                    "holdings": holding_scores,
                }
            )
            print(f"[디버그] {etf_name}({etf_ticker}) 스마트점수 {smart_score} (가중평균 증가율 {round(weighted_growth,2)}%)")

        except Exception as e:
            print(f"[경고] {etf_name}({etf_ticker}) 처리 중 오류, 스킵: {e}")
            continue

    output = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scored_count": len(results),
        "results": results,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/dart_smart_scores.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"[디버그] 총 {len(results)}개 ETF 스마트점수 산출 완료")


if __name__ == "__main__":
    main()
