"""
DC 자비스 - ETF 랭킹 수집 (v1.5 - 레이트리밋 방지: 요청 간격 + 재시도)
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone

from pykrx import stock

EXCLUDE_KEYWORDS = [
    "레버리지", "인버스", "곱버스",
    "국고채", "국채", "미국채", "회사채", "단기채", "종합채권", "채권혼합", "채권",
    "머니마켓", "금리", "(H)", "커버드콜",
]

TODAY = datetime.now()
FROM_5D = (TODAY - timedelta(days=10)).strftime("%Y%m%d")
TO = TODAY.strftime("%Y%m%d")

REQUEST_DELAY_SEC = 0.3   # 요청 사이 대기시간 (KRX 차단 방지)
RETRY_DELAY_SEC = 3.0     # 실패 시 재시도 전 대기시간


def load_master_list():
    with open("data/etf_master_list.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("etfs", [])


def get_latest_metrics(ticker, debug_columns_shown, retry=True):
    try:
        ohlcv = stock.get_etf_ohlcv_by_date(FROM_5D, TO, ticker)
        if ohlcv.empty:
            return None, None, debug_columns_shown

        if not debug_columns_shown:
            print(f"[디버그] ETF OHLCV 컬럼 예시({ticker}): {list(ohlcv.columns)}")
            debug_columns_shown = True

        last_row = ohlcv.iloc[-1]

        trading_value = None
        for col in ["거래대금"]:
            if col in ohlcv.columns:
                trading_value = float(last_row[col])
                break

        market_cap = None
        for col in ["시가총액", "순자산총액", "NAV"]:
            if col in ohlcv.columns:
                market_cap = float(last_row[col])
                break

        return trading_value, market_cap, debug_columns_shown

    except Exception as e:
        if retry:
            print(f"[경고] {ticker} 조회 실패, {RETRY_DELAY_SEC}초 대기 후 1회 재시도: {e}")
            time.sleep(RETRY_DELAY_SEC)
            return get_latest_metrics(ticker, debug_columns_shown, retry=False)
        print(f"[경고] {ticker} 재시도도 실패, 최종 스킵: {e}")
        return None, None, debug_columns_shown


def classify_exposure(name):
    """동일 지수·테마의 운용사별 중복을 줄이기 위한 기초노출 분류."""
    n = name.upper().replace(" ", "")
    if "코스닥150" in n: return "국내지수", "KOSDAQ150"
    if "200" in n and any(x in n for x in ["KODEX", "TIGER", "RISE", "PLUS", "ACE", "KIWOOM", "SOL", "HANARO", "ARIRANG", "1Q"]): return "국내지수", "KOSPI200"
    if "코스피" in n: return "국내지수", "KOSPI_COMPOSITE"
    if "S&P500" in n or "S&P" in n: return "미국대표지수", "SP500"
    if "나스닥100" in n: return "미국대표지수", "NASDAQ100"
    if "필라델피아반도체" in n: return "반도체", "PHLX_SEMI"
    if "반도체" in n:
        if "AI" in n:
            if "TOP2" in n: return "AI반도체", "AI_SEMI_TOP2"
            if any(x in n for x in ["소부장", "핵심장비", "장비"]): return "AI반도체", "AI_SEMI_EQUIP"
            return "AI반도체", "AI_SEMI_BROAD"
        return "반도체", "SEMI_" + ("TOP10" if "TOP10" in n else "BROAD")
    if "휴머노이드" in n or "로봇" in n: return "로봇", "ROBOTICS"
    if "전력" in n or "전력설비" in n: return "전력인프라", "POWER"
    if "2차전지" in n or "배터리" in n: return "2차전지", "BATTERY"
    if "광통신" in n: return "통신인프라", "OPTICAL_NETWORK"
    if "AI" in n: return "AI", "AI_GENERAL"
    if "바이오" in n or "헬스케어" in n: return "바이오헬스", "BIO_HEALTH"
    if "방산" in n or "우주" in n: return "방산우주", "DEFENSE_SPACE"
    if "금현물" in n or "골드" in n: return "금", "GOLD"
    if "삼성그룹" in n: return "국내그룹주", "SAMSUNG_GROUP"
    if "리츠" in n: return "리츠", "REIT"
    if "화장품" in n: return "뷰티", "BEAUTY"
    if "조선" in n: return "조선", "SHIPBUILDING"
    if "증권" in n: return "금융", "SECURITIES"
    if "KPOP" in n or "K-POP" in n: return "엔터테인먼트", "KPOP"
    if "미국테크TOP10" in n or "미국빅테크" in n: return "미국빅테크", "US_MEGA_TECH"
    if "엔비디아" in n: return "AI반도체", "NVIDIA_VALUE_CHAIN"
    if "태양광" in n or "ESS" in n: return "에너지전환", "SOLAR_ESS"
    if "나스닥성장" in n: return "미국성장", "US_GROWTH"
    if "은행" in n: return "금융", "BANKS"
    if "일본" in n or "니케이" in n: return "일본대표지수", "NIKKEI225"
    if "배당" in n: return "배당", "DIVIDEND"
    return "기타", "NAME:" + n


def select_diversified_top30(ranked, limit=30):
    """거래대금 순위를 유지하되 동일 기초노출 중복과 단일 테마 쏠림을 제한."""
    selected, seen, counts = [], set(), {}
    for item in ranked:
        category, exposure = classify_exposure(item["name"])
        if exposure in seen or counts.get(category, 0) >= 5:
            continue
        row = dict(item)
        row["category"] = category
        row["exposure_key"] = exposure
        row["selection_reason"] = "거래대금순위·기초노출분산"
        selected.append(row)
        seen.add(exposure)
        counts[category] = counts.get(category, 0) + 1
        if len(selected) >= limit:
            break
    # 카테고리 상한 때문에 30개 미만이면 중복 노출만 제외하고 추가 충원
    if len(selected) < limit:
        for item in ranked:
            category, exposure = classify_exposure(item["name"])
            if exposure in seen:
                continue
            row = dict(item)
            row["category"] = category
            row["exposure_key"] = exposure
            row["selection_reason"] = "거래대금순위·부족분충원"
            selected.append(row)
            seen.add(exposure)
            if len(selected) >= limit:
                break
    return selected


def main():
    etfs = load_master_list()
    if not etfs:
        raise SystemExit("[중단] ETF 마스터 목록이 비어 있습니다. 기존 랭킹 파일은 보존합니다.")
    print(f"[디버그] 전체목록 {len(etfs)}개 로드, 랭킹 수집 시작 (요청간격 {REQUEST_DELAY_SEC}초)")

    ranked = []
    debug_shown = False
    fail_count = 0

    for i, item in enumerate(etfs):
        ticker, name = item["ticker"], item["name"]

        if any(kw in name for kw in EXCLUDE_KEYWORDS):
            continue

        trading_value, market_cap, debug_shown = get_latest_metrics(ticker, debug_shown)
        time.sleep(REQUEST_DELAY_SEC)

        if trading_value is None:
            fail_count += 1
            continue

        ranked.append(
            {
                "ticker": ticker,
                "name": name,
                "trading_value": trading_value,
                "market_cap": market_cap,
            }
        )

        if (i + 1) % 100 == 0:
            print(f"[디버그] {i + 1}/{len(etfs)} 처리 완료, 현재 {len(ranked)}개 확보, 실패 {fail_count}건")

    print(f"[디버그] 전체 처리 완료. 성공 {len(ranked)}개, 최종 실패 {fail_count}개")
    if not ranked:
        raise SystemExit("[중단] ETF 시세 수집 결과가 0개입니다. 기존 랭킹 파일은 보존합니다.")

    ranked.sort(key=lambda x: x["trading_value"], reverse=True)
    top30 = select_diversified_top30(ranked, 30)

    output_full = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data_as_of": TO,
        "ranking_basis": "최근 거래대금 후보 풀. 최종 30개는 기초노출 중복과 카테고리 쏠림을 제한해 선정.",
        "total_ranked": len(ranked),
        "failed_count": fail_count,
        "ranking": ranked,
    }
    output_top30 = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data_as_of": TO,
        "ranking_basis": "거래대금 상위 후보 중 동일 기초지수·테마 중복 및 단일 카테고리 쏠림(최대 5개)을 제한한 분산 감시목록. 투자추천 순위가 아님.",
        "selection_policy": "거래대금 내림차순 + 기초노출 중복 제거 + 카테고리별 최대 5개. 동일 지수의 운용사별 ETF는 대표 1개만 우선 선정.",
        "category_counts": {k: sum(1 for x in top30 if x.get("category") == k) for k in sorted(set(x.get("category") for x in top30))},
        "top30": top30,
    }

    os.makedirs("data", exist_ok=True)
    with open("data/etf_ranking.json", "w", encoding="utf-8") as f:
        json.dump(output_full, f, ensure_ascii=False, indent=2)
    with open("data/etf_top30.json", "w", encoding="utf-8") as f:
        json.dump(output_top30, f, ensure_ascii=False, indent=2)

    print(f"[디버그] 총 {len(ranked)}개 순위 산정 완료, 상위 30개 저장")
    print(json.dumps(top30[:10], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
