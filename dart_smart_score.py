"""DC 자비스 - DART 분기 재무품질 평가 엔진.

재무점수와 자료 신뢰도를 분리한다. 최신 공시부터 조회하고 실제 접수일/회계기간을
함께 저장한다. 결측 재무지표는 0점으로 넣지 않고 가용 차원만 재가중한다.
"""
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone

import requests
from sec_company_facts import get_sec_company_quality
from krx_etf_holdings import fetch_krx_etf_holdings
from zoneinfo import ZoneInfo
from json_io import atomic_write_json
from json_io import sanitize_json_value

DART_API_KEY = os.environ.get("DART_API_KEY", "").strip()
BASE_URL = "https://opendart.fss.or.kr/api"
FINANCIAL_URL = f"{BASE_URL}/fnlttSinglAcntAll.json"
MULTI_FINANCIAL_URL = f"{BASE_URL}/fnlttMultiAcnt.json"
DISCLOSURE_URL = f"{BASE_URL}/list.json"
REQUEST_DELAY_SEC = 0.15
REQUEST_TIMEOUT_SEC = 12
CACHE_PATH = "data/company_financial_cache.json"
CACHE_SCHEMA_VERSION = 1
CACHE_RECHECK_DAYS = 7
HOLDINGS_CACHE_PATH = "data/etf_holdings_cache.json"
HOLDINGS_CACHE_DAYS = 1
ETF_HOLDINGS_CACHE = {}
ETF_HOLDING_NAMES = {}
ETF_HOLDINGS_META = {}
FINANCIAL_CACHE = {}
PERSISTENT_COMPANY_CACHE = {}
BULK_API_BATCH_COUNT = 0
BULK_API_COMPANY_COUNT = 0
BULK_API_AVAILABLE = None
DEEP_ANALYSIS_CORP_CODES = set()
KST = ZoneInfo("Asia/Seoul")
CUR_YEAR = datetime.now(KST).year
FS_DIV_ATTEMPTS = ["CFS", "OFS"]

def select_fundamental_candidates(discovery):
    """1차 발굴 결과 중 매수후보와 점수 60점 이상 관심종목만 심층 재무분석 대상으로 선택."""
    selected = []
    for item in (discovery or {}).get("all_results", []):
        decision = str(item.get("decision") or "")
        score = amount(item.get("adjusted_score"))
        if decision == "매수후보" or (decision == "관심종목" and score is not None and score >= 60):
            selected.append(item)
    return selected


def load_universe():
    universe, seen = [], set()

    def add_items(items, source):
        added = 0
        for item in items if isinstance(items, list) else []:
            ticker = str(item.get("ticker") or "").strip()
            if not ticker or ticker in seen:
                continue
            universe.append((ticker, item.get("name") or ticker))
            seen.add(ticker)
            added += 1
        print(f"[정보] {source}: {added}개 추가")
        return added

    for path, key in [("data/etf_top30.json", "top30"), ("data/holdings.json", None)]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            add_items(data.get(key, []) if key else data, path)
        except FileNotFoundError:
            continue
        except Exception as exc:
            print(f"[경고] {path} 로드 실패: {exc}")

    try:
        with open("data/etf_discovery.json", "r", encoding="utf-8") as f:
            discovery = json.load(f)
        candidates = select_fundamental_candidates(discovery)
        add_items(candidates, "1차 발굴 매수후보/관심종목")
    except FileNotFoundError:
        print("[정보] 1차 ETF 발굴 결과가 없어 후보 심층분석은 건너뜁니다.")
    except Exception as exc:
        print(f"[경고] data/etf_discovery.json 로드 실패: {exc}")

    print(f"[정보] DART/SEC 심층분석 ETF {len(universe)}개")
    return universe

def load_corp_map():
    with open("data/dart_corp_map.json", "r", encoding="utf-8") as f:
        return json.load(f).get("mapping", {})

def find_holdings_date(ticker):
    """모든 브랜드에 동일하게 KRX PDF를 우선 적용한다. 운용사별 상품 ID는 사용하지 않는다."""
    return fetch_krx_etf_holdings(ticker, lookback_days=10)


def load_etf_holdings_cache():
    global ETF_HOLDINGS_CACHE, ETF_HOLDING_NAMES, ETF_HOLDINGS_META
    try:
        with open(HOLDINGS_CACHE_PATH, "r", encoding="utf-8") as f:
            ETF_HOLDINGS_CACHE = json.load(f).get("holdings", {})
        ETF_HOLDING_NAMES = {
            str(ticker): {str(k): str(v) for k, v in (entry.get("names") or {}).items()}
            for ticker, entry in ETF_HOLDINGS_CACHE.items()
        }
        ETF_HOLDINGS_META = {
            str(ticker): {
                "source": entry.get("source"), "source_type": entry.get("source_type"),
                "composition_type": entry.get("composition_type"),
                "data_definition": entry.get("data_definition"),
                "weight_source": entry.get("weight_source"),
                "weight_sum": entry.get("weight_sum", sum(float(x[1]) for x in entry.get("items", []))),
                "weight_coverage_pct": entry.get("weight_coverage_pct", min(100, sum(float(x[1]) for x in entry.get("items", [])) * 100)),
                "as_of": entry.get("as_of"), "full_list": entry.get("full_list"),
                "row_count": entry.get("row_count", len(entry.get("items", []))),
            }
            for ticker, entry in ETF_HOLDINGS_CACHE.items()
        }
    except FileNotFoundError:
        ETF_HOLDINGS_CACHE, ETF_HOLDING_NAMES, ETF_HOLDINGS_META = {}, {}, {}
    except Exception as exc:
        print(f"[경고] ETF 구성종목 캐시 로드 실패: {exc}")
        ETF_HOLDINGS_CACHE, ETF_HOLDING_NAMES, ETF_HOLDINGS_META = {}, {}, {}


def save_etf_holdings_cache():
    os.makedirs("data", exist_ok=True)
    temp = HOLDINGS_CACHE_PATH + ".tmp"
    payload = {"updated_at": datetime.now(timezone.utc).isoformat(), "holdings": ETF_HOLDINGS_CACHE}
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(sanitize_json_value(payload), f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    os.replace(temp, HOLDINGS_CACHE_PATH)

def get_top_holdings(ticker, allow_fetch=True):
    ticker = str(ticker)
    cached = ETF_HOLDINGS_CACHE.get(ticker)
    # KRX PDF is a CU subscription/redemption basket, not verified actual fund holdings.
    # Never use it as the constituent portfolio for company-fundamental weighting.
    if cached and str(cached.get("composition_type") or "").upper() == "CU_BASKET":
        ETF_HOLDINGS_META[ticker] = {
            "source": cached.get("source", "KRX PDF"),
            "source_type": cached.get("source_type", "KRX_PDF"),
            "composition_type": "CU_BASKET",
            "as_of": cached.get("as_of"),
            "full_list": cached.get("full_list"),
            "row_count": cached.get("row_count"),
            "weight_coverage_pct": cached.get("weight_coverage_pct", 0),
            "analysis_eligible": False,
            "exclusion_reason": "KRX CU 바스켓은 실제 펀드 보유내역이 아니므로 기업 펀더멘털 가중분석에 사용하지 않음",
            "issuer_supplement_required": True,
        }
        return []
    age = cache_age_days(cached) if cached else None
    if cached and age is not None and age < HOLDINGS_CACHE_DAYS:
        ETF_HOLDING_NAMES[ticker] = {
            str(k): str(v) for k, v in (cached.get("names") or {}).items()
        }
        ETF_HOLDINGS_META[ticker] = {
            "source": cached.get("source") or "기존 캐시(원천 미기록)",
            "source_type": cached.get("source_type"),
            "composition_type": cached.get("composition_type"),
            "data_definition": cached.get("data_definition"),
            "weight_source": cached.get("weight_source"),
            "weight_sum": cached.get("weight_sum", sum(float(x[1]) for x in cached.get("items", []))),
            "weight_coverage_pct": cached.get("weight_coverage_pct", min(100, sum(float(x[1]) for x in cached.get("items", [])) * 100)),
            "unweighted_items": cached.get("unweighted_items", []),
            "as_of": cached.get("as_of"),
            "full_list": cached.get("full_list"),
            "row_count": cached.get("row_count", len(cached.get("items", []))),
        }
        return [(str(code), float(weight)) for code, weight in cached.get("items", [])]
    if not allow_fetch:
        ETF_HOLDINGS_META[ticker] = {"source": "캐시 미확보 — 우선순위 수집 대기", "as_of": None}
        return []
    frame = find_holdings_date(ticker)
    if frame is None or frame.empty:
        ETF_HOLDINGS_META[ticker] = {"source": "조회 실패", "as_of": None}
        return []
    frame = frame.copy()
    composition_type = str(frame.attrs.get("composition_type") or "CU_BASKET").upper()
    if composition_type not in ("FUND_HOLDINGS", "ACTUAL_FUND_HOLDINGS", "OFFICIAL_FUND_HOLDINGS", "ISSUER_HOLDINGS"):
        ETF_HOLDINGS_META[ticker] = {
            "source": frame.attrs.get("source", "KRX PDF"),
            "source_type": frame.attrs.get("source_type", "KRX_PDF"),
            "composition_type": composition_type,
            "as_of": frame.attrs.get("as_of"),
            "full_list": frame.attrs.get("full_list"),
            "row_count": frame.attrs.get("row_count", len(frame)),
            "weight_coverage_pct": frame.attrs.get("weight_coverage_pct", 0),
            "analysis_eligible": False,
            "exclusion_reason": "실제 펀드 보유내역으로 확인되지 않은 구성자료",
            "issuer_supplement_required": True,
        }
        return []
    if "정규화비중" in frame.columns:
        frame["weight"] = frame["정규화비중"].map(amount)
        weight_source = frame.attrs.get("weight_source", "COMPST_RTO")
    else:
        frame["금액"] = frame["금액"].map(amount)
        total = sum(x for x in frame["금액"].tolist() if x is not None and x > 0)
        if total <= 0:
            ETF_HOLDINGS_META[ticker] = {"source": "가중치 미제공", "as_of": frame.attrs.get("as_of")}
            return []
        frame["weight"] = frame["금액"].map(lambda x: x / total if x is not None and x > 0 else None)
        weight_source = "VALU_AMT"
    frame = frame[frame["weight"].map(lambda x: x is not None and x > 0)].copy()
    total_weight = sum(float(x) for x in frame["weight"].tolist())
    if total_weight <= 0:
        ETF_HOLDINGS_META[ticker] = {"source": "가중치 미제공", "as_of": frame.attrs.get("as_of")}
        return []
    name_col = next((c for c in frame.columns if "종목명" in str(c).replace(" ", "") or str(c).lower() == "name"), None)
    names = {}
    if name_col is not None:
        names = {
            str(code): str(row[name_col]).strip()
            for code, row in frame.iterrows()
            if str(row[name_col]).strip() and str(row[name_col]).lower() != "nan"
        }
    # 상위 N개로 자르지 않는다. 전체 포트폴리오의 원래 편입비중과 원천/기준일을 함께 보존한다.
    frame = frame.sort_values("weight", ascending=False)
    items = [(str(code), round(float(row["weight"]), 8)) for code, row in frame.iterrows()]
    meta = {
        "source": frame.attrs.get("source", "KRX PDF"),
        "source_type": frame.attrs.get("source_type", "KRX_PDF"),
        "composition_type": frame.attrs.get("composition_type", "CU_BASKET"),
        "data_definition": frame.attrs.get("data_definition", "KRX 납부자산구성내역(PDF); CU 기준 바스켓"),
        "weight_source": weight_source,
        "weight_sum": frame.attrs.get("weight_sum", round(total_weight, 6)),
        "weight_coverage_pct": frame.attrs.get("weight_coverage_pct", min(100, round(total_weight * 100, 2))),
        "unweighted_items": [],
        "as_of": frame.attrs.get("as_of"),
        "full_list": bool(frame.attrs.get("full_list", True)),
        "row_count": int(frame.attrs.get("row_count", len(frame))),
        "analysis_eligible": True,
        "issuer_supplement_required": False,
    }
    ETF_HOLDING_NAMES[ticker] = names
    ETF_HOLDINGS_META[ticker] = meta
    ETF_HOLDINGS_CACHE[ticker] = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "items": items, "names": names, **meta,
    }
    save_etf_holdings_cache()
    return items

def amount(value):
    try:
        if value is None or str(value).strip() in ("", "-"):
            return None
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None

def report_title_matches(report_name, code):
    title = str(report_name or "")
    keyword = {"11014": "분기보고서", "11012": "반기보고서",
               "11013": "분기보고서", "11011": "사업보고서"}.get(code, "")
    if keyword not in title:
        return False
    # DART 보고서명에는 회계기간 말 월이 포함된다. 3Q와 1Q를 혼동하지 않는다.
    if code == "11014" and not (".09" in title or "09)" in title or "3분기" in title):
        return False
    if code == "11013" and not (".03" in title or "03)" in title or "1분기" in title):
        return False
    if code == "11012" and not (".06" in title or "06)" in title or "반기" in title):
        return False
    return True

def discover_latest_filing(corp_code, corp_name):
    """기업별 정기공시 목록을 한 번 조회해 최신 회계기간과 접수일을 찾는다."""
    today = datetime.now(KST).strftime("%Y%m%d")
    params = {
        "crtfc_key": DART_API_KEY, "corp_code": corp_code,
        "bgn_de": f"{max(2015, CUR_YEAR - 3)}0101", "end_de": today,
        "page_no": "1", "page_count": "100", "sort": "date", "sort_mth": "desc",
    }
    try:
        response = requests.get(DISCLOSURE_URL, params=params, timeout=REQUEST_TIMEOUT_SEC)
        payload = response.json()
        if payload.get("status") != "000":
            print(f"[DART 공시목록] {corp_name}: {payload.get('status')} {payload.get('message', '')}")
            return None
        month_map = {3: ("11013", "1분기 누적"), 6: ("11012", "반기 누적"),
                     9: ("11014", "3분기 누적"), 12: ("11011", "연간")}
        candidates = []
        for item in payload.get("list", []):
            title = str(item.get("report_nm") or "")
            match = re.search(r"\((20\d{2})\.(\d{2})\)", title)
            if not match:
                continue
            year, month = int(match.group(1)), int(match.group(2))
            if month not in month_map:
                continue
            code, period = month_map[month]
            if report_title_matches(title, code):
                candidates.append((year, month, str(item.get("rcept_dt") or ""), code, period, item.get("rcept_dt")))
        if not candidates:
            return None
        latest = max(candidates, key=lambda x: (x[0], x[1], x[2]))
        return {"year": latest[0], "report_code": latest[3],
                "period_label": latest[4], "filing_date": latest[5]}
    except Exception as exc:
        print(f"[경고] 최신 정기공시 목록 조회 실패 {corp_code}: {exc}")
        return None


def get_statement(corp_code, corp_name, year, report_code):
    """선택된 최신 보고서만 조회한다. 연결재무제표 우선, 없을 때 별도재무제표."""
    for fs_div in FS_DIV_ATTEMPTS:
        try:
            params = {"crtfc_key": DART_API_KEY, "corp_code": corp_code,
                      "bsns_year": str(year), "reprt_code": report_code, "fs_div": fs_div}
            response = requests.get(FINANCIAL_URL, params=params, timeout=REQUEST_TIMEOUT_SEC)
            payload = response.json()
            if payload.get("status") == "000" and payload.get("list"):
                return payload.get("list", []), fs_div
            print(f"[DART 재무제표] {corp_name} {year}/{report_code}/{fs_div}: "
                  f"{payload.get('status')} {payload.get('message', '')}")
        except Exception as exc:
            print(f"[경고] 재무제표 조회 실패 {corp_name} {year}/{report_code}/{fs_div}: {exc}")
    return None, None


def load_company_cache():
    global PERSISTENT_COMPANY_CACHE
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            payload = json.load(f)
        PERSISTENT_COMPANY_CACHE = payload.get("companies", {}) if payload.get("schema_version") == CACHE_SCHEMA_VERSION else {}
    except FileNotFoundError:
        PERSISTENT_COMPANY_CACHE = {}
    except Exception as exc:
        print(f"[경고] 재무 캐시 로드 실패: {exc}")
        PERSISTENT_COMPANY_CACHE = {}
    print(f"[캐시] 기존 기업 재무평가 {len(PERSISTENT_COMPANY_CACHE)}개 로드")


def save_company_cache():
    os.makedirs("data", exist_ok=True)
    temp = CACHE_PATH + ".tmp"
    payload = {"schema_version": CACHE_SCHEMA_VERSION,
               "updated_at": datetime.now(timezone.utc).isoformat(),
               "companies": PERSISTENT_COMPANY_CACHE}
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(sanitize_json_value(payload), f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    os.replace(temp, CACHE_PATH)


def cache_age_days(record):
    try:
        cached = datetime.fromisoformat(record.get("checked_at", "").replace("Z", "+00:00"))
        if cached.tzinfo is None:
            cached = cached.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - cached).days
    except Exception:
        return None

def normalize_account_label(value):
    return "".join(str(value or "").split()).replace("(손실)", "").replace("(이익)", "")

def find_account(rows, names, report_code="11011", balance=False):
    """
    계정명 부분일치로 다른 계정을 잘못 고르는 일을 막는다.
    손익/현금흐름표는 분기·반기·3분기 보고서의 누적 금액을 사용하고,
    재무상태표는 기말 잔액(thstrm_amount/frmtrm_amount)을 사용한다.
    """
    aliases = {normalize_account_label(x) for x in names}
    candidates = []
    for row in rows:
        label = normalize_account_label(row.get("account_nm"))
        if label not in aliases:
            continue
        if balance or report_code == "11011":
            current = amount(row.get("thstrm_amount"))
            previous = amount(row.get("frmtrm_amount"))
        else:
            # DART 분기보고서의 *_add_amount는 해당 회계연도 누적 금액.
            current = amount(row.get("thstrm_add_amount"))
            previous = amount(row.get("frmtrm_add_amount"))
            # 1분기 응답은 누적=분기이므로 일반 금액 필드만 제공되는 경우 허용.
            if current is None and report_code == "11013":
                current = amount(row.get("thstrm_amount"))
            if previous is None and report_code == "11013":
                previous = amount(row.get("frmtrm_amount"))
        if current is None:
            continue
        account_id = str(row.get("account_id") or "")
        # 명시적인 표준 IFRS 계정과 빈 account_detail을 우선한다.
        id_priority = 0 if account_id.startswith("ifrs-full_") else 1
        detail_priority = 0 if not str(row.get("account_detail") or "").strip() else 1
        candidates.append(((id_priority, detail_priority, int(row.get("ord") or 9999)), row, current, previous))
    if not candidates:
        return None, None, None
    candidates.sort(key=lambda item: item[0])
    _, row, current, previous = candidates[0]
    return row, current, previous

def growth_pct(current, previous):
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous) * 100

def scale_growth(value):
    if value is None:
        return None
    return round((max(-30.0, min(50.0, value)) + 30.0) / 80.0 * 100)

def scale_margin(value):
    if value is None:
        return None
    return round(max(0.0, min(30.0, value)) / 30.0 * 100)

def score_company(rows, corp_code, year, report_code, period_label, fs_div, filing_date):
    revenue = find_account(rows, ["매출액", "영업수익", "수익(매출액)", "매출"], report_code)
    operating = find_account(rows, ["영업이익", "영업이익(손실)"], report_code)
    net_income = find_account(rows, ["당기순이익", "당기순이익(손실)", "분기순이익"], report_code)
    cashflow = find_account(rows, ["영업활동현금흐름", "영업활동으로인한현금흐름", "영업활동으로부터의현금흐름", "영업활동으로 인한 현금흐름"], report_code)
    assets = find_account(rows, ["자산총계"], report_code, balance=True)
    liabilities = find_account(rows, ["부채총계"], report_code, balance=True)
    equity = find_account(rows, ["자본총계"], report_code, balance=True)
    current_assets = find_account(rows, ["유동자산"], report_code, balance=True)
    current_liabilities = find_account(rows, ["유동부채"], report_code, balance=True)

    rev_growth = growth_pct(revenue[1], revenue[2]) if revenue[0] else None
    op_growth = growth_pct(operating[1], operating[2]) if operating[0] else None
    net_growth = growth_pct(net_income[1], net_income[2]) if net_income[0] else None
    cfo_growth = growth_pct(cashflow[1], cashflow[2]) if cashflow[0] else None

    op_margin = (operating[1] / revenue[1] * 100
                 if operating[0] and revenue[0] and revenue[1] else None)
    net_margin = (net_income[1] / revenue[1] * 100
                  if net_income[0] and revenue[0] and revenue[1] else None)
    debt_ratio = (liabilities[1] / equity[1] * 100
                  if liabilities[0] and equity[0] and equity[1] else None)
    current_ratio = (current_assets[1] / current_liabilities[1] * 100
                     if current_assets[0] and current_liabilities[0] and current_liabilities[1] else None)
    cfo_to_ni = (cashflow[1] / net_income[1]
                 if cashflow[0] and net_income[0] and net_income[1] else None)

    # 비정상 비율은 점수에 반영하지 않는다. 원자료 값은 보존하고 검증 상태만 낮춘다.
    invalid_metrics = []
    if op_margin is not None and not -100 <= op_margin <= 200:
        invalid_metrics.append("operating_margin_out_of_range")
        op_margin = None
    if net_margin is not None and not -100 <= net_margin <= 200:
        invalid_metrics.append("net_margin_out_of_range")
        net_margin = None
    if debt_ratio is not None and not 0 <= debt_ratio <= 5000:
        invalid_metrics.append("debt_ratio_out_of_range")
        debt_ratio = None
    if current_ratio is not None and not 0 <= current_ratio <= 5000:
        invalid_metrics.append("current_ratio_out_of_range")
        current_ratio = None
    if cfo_to_ni is not None and not -10 <= cfo_to_ni <= 10:
        # CFO/NI는 이익이 매우 작거나 음수일 때 급등할 수 있어 단독으로 점수 전체를 무효화하지 않는다.
        invalid_metrics.append("cashflow_to_net_income_out_of_range")
        cfo_to_ni = None

    dimensions = {}
    growth_scores = [scale_growth(rev_growth), scale_growth(op_growth)]
    growth_scores = [x for x in growth_scores if x is not None]
    if growth_scores:
        dimensions["growth"] = round(sum(growth_scores) / len(growth_scores))

    profitability = [scale_margin(op_margin), scale_margin(net_margin)]
    profitability = [x for x in profitability if x is not None]
    if profitability:
        dimensions["profitability"] = round(sum(profitability) / len(profitability))

    quality_parts = [scale_growth(net_growth), scale_growth(cfo_growth)]
    if cfo_to_ni is not None:
        quality_parts.append(round(max(0, min(1.5, cfo_to_ni)) / 1.5 * 100))
    quality_parts = [x for x in quality_parts if x is not None]
    if quality_parts:
        dimensions["earnings_quality"] = round(sum(quality_parts) / len(quality_parts))

    stability_parts = []
    if debt_ratio is not None:
        stability_parts.append(round(max(0, min(250, 250 - debt_ratio)) / 250 * 100))
    if current_ratio is not None:
        stability_parts.append(round(max(0, min(200, current_ratio)) / 200 * 100))
    if stability_parts:
        dimensions["stability"] = round(sum(stability_parts) / len(stability_parts))

    # 4개 분기 연속성은 분기별 이력 확보 전까지 점수화하지 않는다.
    dimension_weights = {"growth": 0.30, "profitability": 0.25,
                         "earnings_quality": 0.25, "stability": 0.20}
    usable = {k: v for k, v in dimensions.items() if v is not None}
    total_weight = sum(dimension_weights[k] for k in usable)
    # 재무제표의 핵심 손익 계정이 확인되지 않거나 비율 검증 오류가 있으면 점수 보류.
    core_accounts_valid = bool(revenue[0] and operating[0] and revenue[1] > 0)
    financial_score = (round(sum(usable[k] * dimension_weights[k] for k in usable) / total_weight)
                       if core_accounts_valid and not invalid_metrics and len(usable) >= 2 and total_weight else None)

    age_days = None
    if filing_date:
        try:
            age_days = (datetime.now(timezone.utc).date() -
                        datetime.strptime(filing_date, "%Y%m%d").date()).days
        except ValueError:
            pass
    fresh = age_days is not None and 0 <= age_days <= 180
    metrics = {
        "revenue_growth_pct": round(rev_growth, 2) if rev_growth is not None else None,
        "operating_profit_growth_pct": round(op_growth, 2) if op_growth is not None else None,
        "net_income_growth_pct": round(net_growth, 2) if net_growth is not None else None,
        "operating_cashflow_growth_pct": round(cfo_growth, 2) if cfo_growth is not None else None,
        "operating_margin_pct": round(op_margin, 2) if op_margin is not None else None,
        "net_margin_pct": round(net_margin, 2) if net_margin is not None else None,
        "debt_ratio_pct": round(debt_ratio, 2) if debt_ratio is not None else None,
        "current_ratio_pct": round(current_ratio, 2) if current_ratio is not None else None,
        "operating_cashflow_to_net_income": round(cfo_to_ni, 3) if cfo_to_ni is not None else None,
    }
    return {
        "corp_code": corp_code, "financial_quality_score": financial_score,
        "smart_score": financial_score, "financial_dimensions": dimensions,
        "persistence_score": None, "persistence_status": "분기 이력 누적 중",
        "metrics": metrics, "source_period": f"{year} {period_label}",
        "source_report_code": report_code, "fs_div": fs_div,
        "filing_date": filing_date, "data_age_days": age_days,
        "freshness_status": "신선" if fresh else ("공시일 확인 필요" if age_days is None else "오래된 자료"),
        "fresh_for_scoring": fresh,
        "data_quality_status": "검증 필요" if invalid_metrics or not core_accounts_valid else "검증 통과",
        "data_quality_flags": invalid_metrics + ([] if core_accounts_valid else ["core_income_statement_missing"]),
        "value_basis": "연간" if report_code == "11011" else ("1분기 누적" if report_code == "11013" else "당기 누적"),
    }

def preload_bulk_company_quality(holdings_by_etf, corp_map):
    """최대 100개 국내기업을 묶어 주요계정을 조회하고 기업 캐시를 선충전한다."""
    global BULK_API_BATCH_COUNT, BULK_API_COMPANY_COUNT, BULK_API_AVAILABLE
    stock_to_corp, corp_info = {}, {}
    for stock_code, info in (corp_map or {}).items():
        corp_code = str((info or {}).get("corp_code") or "").strip()
        if corp_code:
            normalized_stock = str(stock_code).strip().zfill(6)
            stock_to_corp[normalized_stock] = corp_code
            corp_info[corp_code] = (normalized_stock, (info or {}).get("corp_name") or normalized_stock)
    required = set()
    for holdings in holdings_by_etf.values():
        for stock_code, _weight in holdings:
            corp_code = stock_to_corp.get(str(stock_code).strip().zfill(6))
            if corp_code:
                required.add(corp_code)
    pending_all = []
    for corp_code in sorted(required):
        cached = PERSISTENT_COMPANY_CACHE.get(corp_code)
        age = cache_age_days(cached) if cached else None
        if not cached or age is None or age >= CACHE_RECHECK_DAYS:
            pending_all.append(corp_code)
        else:
            FINANCIAL_CACHE[corp_code] = cached.get("result")
    if not pending_all:
        print(f"[DART 벌크] 신규/갱신 대상 없음, 캐시 {len(required)}개 재사용")
        return
    periods = [
        (CUR_YEAR, "11014", "3분기 누적"),
        (CUR_YEAR, "11012", "반기 누적"),
        (CUR_YEAR, "11013", "1분기 누적"),
        (CUR_YEAR - 1, "11011", "연간"),
    ]
    for offset in range(0, len(pending_all), 100):
        batch = pending_all[offset:offset + 100]
        remaining = set(batch)
        for year, report_code, period_label in periods:
            if not remaining:
                break
            params = {"crtfc_key": DART_API_KEY, "corp_code": ",".join(sorted(remaining)),
                      "bsns_year": str(year), "reprt_code": report_code}
            try:
                response = requests.get(MULTI_FINANCIAL_URL, params=params, timeout=REQUEST_TIMEOUT_SEC)
                payload = response.json()
                BULK_API_BATCH_COUNT += 1
                if payload.get("status") != "000":
                    print(f"[DART 벌크] {year}/{report_code} 조회 불가: {payload.get('status')} {payload.get('message', '')}")
                    if payload.get("status") == "013":
                        BULK_API_AVAILABLE = True
                        continue
                    BULK_API_AVAILABLE = False
                    break
                BULK_API_AVAILABLE = True
                grouped = {};
                for row in payload.get("list", []):
                    stock_code = str(row.get("stock_code") or "").strip().zfill(6)
                    corp_code = stock_to_corp.get(stock_code)
                    if corp_code in remaining:
                        fs_div = str(row.get("fs_div") or "OFS")
                        grouped.setdefault((corp_code, fs_div), []).append(row)
                for corp_code in list(remaining):
                    stock_code, corp_name = corp_info[corp_code]
                    rows = grouped.get((corp_code, "CFS")) or grouped.get((corp_code, "OFS"))
                    if not rows:
                        continue
                    fs_div = "CFS" if grouped.get((corp_code, "CFS")) else "OFS"
                    receipt = str(rows[0].get("rcept_no") or "")
                    filing_date = receipt[:8] if len(receipt) >= 8 and receipt[:8].isdigit() else None
                    previous = PERSISTENT_COMPANY_CACHE.get(corp_code, {}).get("result")
                    if (previous and previous.get("source_depth") != "주요계정(BS/IS)"
                            and previous.get("source_period") == f"{year} {period_label}"
                            and previous.get("filing_date") == filing_date):
                        result = previous
                    else:
                        result = score_company(rows, corp_code, year, report_code, period_label, fs_div, filing_date)
                        result["source"] = "OpenDART 다중회사 주요계정"
                        result["source_depth"] = "주요계정(BS/IS)"
                        result["data_quality_flags"] = list(result.get("data_quality_flags", [])) + ["cashflow_not_available_in_multi_company_api"]
                    PERSISTENT_COMPANY_CACHE[corp_code] = {
                        "checked_at": datetime.now(timezone.utc).isoformat(), "result": result}
                    FINANCIAL_CACHE[corp_code] = result
                    remaining.remove(corp_code)
                    BULK_API_COMPANY_COUNT += 1
                save_company_cache()
            except Exception as exc:
                print(f"[경고] DART 다중회사 조회 실패 {year}/{report_code}: {exc}")
                break
        print(f"[DART 벌크] {len(batch) - len(remaining)}/{len(batch)}개 기업 주요계정 확보")
    # 벌크 API 미제공 기업은 전수 단일조회로 되돌리지 않는다.
    # 보유/1차 후보 ETF 편입기업만 아래 심층 단계에서 전체재무제표로 보강한다.
    unresolved = len(set(pending_all) - set(FINANCIAL_CACHE))
    if unresolved:
        print(f"[DART 벌크] 주요계정 미확보 {unresolved}개 기업: 전수 개별조회 대신 심층 대상만 단일조회")
    save_company_cache()


def get_cached_sec_company_quality(ticker):
    key = "SEC:" + str(ticker).strip().upper()
    cached = PERSISTENT_COMPANY_CACHE.get(key)
    age = cache_age_days(cached) if cached else None
    if cached and age is not None and age < CACHE_RECHECK_DAYS:
        return cached.get("result")
    result = get_sec_company_quality(ticker)
    if result:
        PERSISTENT_COMPANY_CACHE[key] = {
            "checked_at": datetime.now(timezone.utc).isoformat(), "result": result}
        save_company_cache()
    return result


def get_company_quality(corp_code, corp_name, force_full=False):
    corp_code = str(corp_code)
    cached = PERSISTENT_COMPANY_CACHE.get(corp_code)
    cached_result = cached.get("result") if cached else None
    cached_depth = (cached_result or {}).get("source_depth", "")
    age = cache_age_days(cached) if cached else None
    if corp_code in FINANCIAL_CACHE and (not force_full or cached_depth == "전체 재무제표(BS/IS/CF)"):
        return FINANCIAL_CACHE[corp_code]
    if cached and age is not None and age < CACHE_RECHECK_DAYS:
        if not force_full or cached_depth == "전체 재무제표(BS/IS/CF)":
            FINANCIAL_CACHE[corp_code] = cached_result
            return cached_result

    latest = None
    if force_full and cached_result and cached_depth == "주요계정(BS/IS)":
        try:
            period_parts = str(cached_result.get("source_period") or "").split(" ", 1)
            latest = {
                "year": int(period_parts[0]),
                "report_code": cached_result.get("source_report_code"),
                "period_label": period_parts[1],
                "filing_date": cached_result.get("filing_date"),
            }
        except (ValueError, IndexError, TypeError):
            latest = None
    if latest is None:
        latest = discover_latest_filing(corp_code, corp_name)
    if latest is None:
        return cached_result if force_full else None

    if (cached_result
            and cached_depth == "전체 재무제표(BS/IS/CF)"
            and str(cached_result.get("source_period", "")) == f"{latest['year']} {latest['period_label']}"
            and str(cached_result.get("source_report_code", "")) == latest["report_code"]
            and str(cached_result.get("filing_date") or "") == str(latest.get("filing_date") or "")):
        cached["checked_at"] = datetime.now(timezone.utc).isoformat()
        FINANCIAL_CACHE[corp_code] = cached_result
        save_company_cache()
        return cached_result

    rows, fs_div = get_statement(corp_code, corp_name, latest["year"], latest["report_code"])
    time.sleep(REQUEST_DELAY_SEC)
    if not rows:
        return cached_result if force_full else None

    result = score_company(rows, corp_code, latest["year"], latest["report_code"],
                           latest["period_label"], fs_div, latest["filing_date"])
    result["source"] = "OpenDART 단일회사 전체 재무제표"
    result["source_depth"] = "전체 재무제표(BS/IS/CF)"
    PERSISTENT_COMPANY_CACHE[corp_code] = {
        "checked_at": datetime.now(timezone.utc).isoformat(), "result": result}
    FINANCIAL_CACHE[corp_code] = result
    save_company_cache()
    return result


def load_deep_analysis_tickers():
    """보유 ETF와 1차 발굴 매수후보/고득점 관심종목을 심층분석 대상으로 선택한다."""
    selected = set()
    try:
        with open("data/holdings.json", "r", encoding="utf-8") as f:
            holdings = json.load(f)
        for item in holdings if isinstance(holdings, list) else []:
            ticker = str(item.get("ticker") or "").strip()
            if ticker:
                selected.add(ticker)
    except Exception as exc:
        print(f"[경고] 심층분석 보유 ETF 목록 확인 실패: {exc}")
    try:
        with open("data/etf_discovery.json", "r", encoding="utf-8") as f:
            discovery = json.load(f)
        selected.update(str(item.get("ticker") or "").strip()
                        for item in select_fundamental_candidates(discovery)
                        if item.get("ticker"))
    except Exception as exc:
        print(f"[정보] 심층분석 후보 ETF 목록 확인 불가: {exc}")
    return selected


def preload_deep_company_quality(holdings_by_etf, corp_map):
    """보유 ETF와 1차 발굴 후보 ETF의 국내 편입기업은 전체 재무제표로 심층 보강한다."""
    global DEEP_ANALYSIS_CORP_CODES
    deep_tickers = load_deep_analysis_tickers()
    deep_codes = set()
    corp_by_code = {str(v.get("corp_code")): v for v in corp_map.values() if v.get("corp_code")}
    for ticker in deep_tickers:
        for stock_code, _weight in holdings_by_etf.get(ticker, []):
            info = corp_map.get(str(stock_code).strip().zfill(6))
            if info and info.get("corp_code"):
                deep_codes.add(str(info["corp_code"]))
    DEEP_ANALYSIS_CORP_CODES = deep_codes
    print(f"[DART 심층] 보유/1차 후보 ETF {len(deep_tickers)}개, 국내기업 {len(deep_codes)}개")
    for corp_code in sorted(deep_codes):
        info = corp_by_code.get(corp_code)
        if info:
            get_company_quality(corp_code, info.get("corp_name") or corp_code, force_full=True)


def main():
    if not DART_API_KEY:
        raise RuntimeError("DART_API_KEY 환경변수가 설정되지 않았습니다.")
    load_company_cache()
    load_etf_holdings_cache()
    universe = load_universe()
    corp_map = load_corp_map()
    results = []
    holdings_by_ticker = {}
    for ticker, _name in universe:
        try:
            holdings_by_ticker[ticker] = get_top_holdings(ticker, allow_fetch=False)
        except Exception as exc:
            print(f"[경고] {ticker} 구성종목 조회 실패: {exc}")
            holdings_by_ticker[ticker] = []
    preload_bulk_company_quality(holdings_by_ticker, corp_map)
    preload_deep_company_quality(holdings_by_ticker, corp_map)
    for ticker, name in universe:
        holdings = holdings_by_ticker.get(ticker, [])
        try:
            if not holdings:
                results.append({"ticker": ticker, "name": name, "smart_score": None,
                    "financial_quality_score": None, "coverage_pct": 0,
                    "freshness_coverage_pct": 0, "scored_holdings_count": 0,
                    "holdings_count": 0, "dart_applicable": None,
                    "dart_applicable_weight_pct": None, "holdings": [],
                    "holdings_source": ETF_HOLDINGS_META.get(ticker, {}).get("source", "조회 실패"),
                    "holdings_as_of": ETF_HOLDINGS_META.get(ticker, {}).get("as_of"),
                    "holdings_composition_type": ETF_HOLDINGS_META.get(ticker, {}).get("composition_type"),
                    "holdings_full_list": ETF_HOLDINGS_META.get(ticker, {}).get("full_list") is True,
                    "holdings_weight_source": ETF_HOLDINGS_META.get(ticker, {}).get("weight_source"),
                    "holdings_weight_sum": ETF_HOLDINGS_META.get(ticker, {}).get("weight_sum"),
                    "holdings_weight_coverage_pct": ETF_HOLDINGS_META.get(ticker, {}).get("weight_coverage_pct"),
                    "holdings_unweighted_items": ETF_HOLDINGS_META.get(ticker, {}).get("unweighted_items", []),
                    "holdings_unweighted_count": len(ETF_HOLDINGS_META.get(ticker, {}).get("unweighted_items", [])),
                    "holdings_definition": ETF_HOLDINGS_META.get(ticker, {}).get("data_definition"),
                    "status": "구성종목은 확인되나 비중 미제공: DART 점수 미반영" if ETF_HOLDINGS_META.get(ticker, {}).get("unweighted_items") else "구성종목 데이터 미확보: DART 점수 미반영"})
                continue
            # 국내 종목은 DART, 미국 상장 종목은 SEC 공시로 연결한다.
            eligible = [(code, weight, corp_map.get(code)) for code, weight in holdings
                        if corp_map.get(code) or str(code).strip().isalpha()
                        or (str(code).strip().upper().startswith("US") and len(str(code).strip()) == 12)]
            total_weight = sum(weight for _, weight, _ in eligible)
            all_top_weight = sum(weight for _, weight in holdings)
            applicable_pct = round(min(1.0, total_weight) * 100, 1) if all_top_weight else 0
            weight_coverage_pct = ETF_HOLDINGS_META.get(ticker, {}).get("weight_coverage_pct", min(100, all_top_weight * 100))
            if not eligible:
                results.append({"ticker": ticker, "name": name, "smart_score": None,
                    "financial_quality_score": None, "coverage_pct": 0,
                    "freshness_coverage_pct": 0, "scored_holdings_count": 0,
                    "holdings_count": len(holdings), "dart_applicable": False,
                    "dart_applicable_weight_pct": 0, "holdings": [],
                    "status": "상장종목 식별 실패: 공식 티커 매핑 필요"})
                continue

            scored = []
            for code, weight, info in eligible:
                if info:
                    corp_code = str(info["corp_code"])
                    quality = FINANCIAL_CACHE.get(corp_code)
                    if quality is None and corp_code in DEEP_ANALYSIS_CORP_CODES:
                        quality = get_company_quality(corp_code, info["corp_name"], force_full=True)
                    company_name, source_market = info["corp_name"], "KR"
                else:
                    quality = get_cached_sec_company_quality(code)
                    company_name, source_market = ETF_HOLDING_NAMES.get(ticker, {}).get(str(code), code), "US/SEC"
                if quality and quality["financial_quality_score"] is not None:
                    scored.append({"stock_code": code, "corp_name": company_name,
                                   "source_market": source_market, "weight": weight, **quality})
            scored_weight = sum(x["weight"] for x in scored)
            fresh_weight = sum(x["weight"] for x in scored if x.get("fresh_for_scoring"))
            coverage = round(scored_weight / total_weight * 100, 1) if total_weight else 0
            freshness_coverage = round(fresh_weight / total_weight * 100, 1) if total_weight else 0
            weighted_score = (round(sum(x["financial_quality_score"] * x["weight"] for x in scored) /
                                    scored_weight, 1) if scored_weight else None)
            usable = (weighted_score is not None and coverage >= 60 and freshness_coverage >= 60
                      and len([x for x in scored if x.get("fresh_for_scoring")]) >= 2
                      and applicable_pct >= 30 and weight_coverage_pct >= 90)
            results.append({
                "ticker": ticker, "name": name,
                "smart_score": weighted_score if usable else None,
                "financial_quality_score": weighted_score,
                "coverage_pct": coverage, "freshness_coverage_pct": freshness_coverage,
                "scored_holdings_count": len(scored), "fresh_scored_holdings_count":
                    len([x for x in scored if x.get("fresh_for_scoring")]),
                "holdings_count": len(holdings), "dart_applicable": applicable_pct >= 30,
                "holdings_source": ETF_HOLDINGS_META.get(ticker, {}).get("source"),
                "holdings_as_of": ETF_HOLDINGS_META.get(ticker, {}).get("as_of"),
                "holdings_composition_type": ETF_HOLDINGS_META.get(ticker, {}).get("composition_type"),
                    "holdings_full_list": ETF_HOLDINGS_META.get(ticker, {}).get("full_list") is True,
                "holdings_weight_source": ETF_HOLDINGS_META.get(ticker, {}).get("weight_source"),
                "holdings_weight_sum": ETF_HOLDINGS_META.get(ticker, {}).get("weight_sum"),
                "holdings_weight_coverage_pct": ETF_HOLDINGS_META.get(ticker, {}).get("weight_coverage_pct"),
                "holdings_unweighted_items": ETF_HOLDINGS_META.get(ticker, {}).get("unweighted_items", []),
                "holdings_unweighted_count": len(ETF_HOLDINGS_META.get(ticker, {}).get("unweighted_items", [])),
                "holdings_definition": ETF_HOLDINGS_META.get(ticker, {}).get("data_definition"),
                "dart_applicable_weight_pct": applicable_pct,
                "report_periods": sorted({x["source_period"] for x in scored}),
                "oldest_filing_date": min((x["filing_date"] for x in scored if x.get("filing_date")), default=None),
                "status": "정상" if usable else "자료 신뢰도/커버리지 부족",
                "holdings": scored,
            })
            print(f"[DART] {name}({ticker}) 재무품질={weighted_score}, 커버리지={coverage}%, "
                  f"신선도커버리지={freshness_coverage}%")
        except Exception as exc:
            print(f"[경고] {name}({ticker}) 처리 실패: {exc}")
            results.append({"ticker": ticker, "name": name, "smart_score": None,
                "financial_quality_score": None, "coverage_pct": 0,
                "freshness_coverage_pct": 0, "scored_holdings_count": 0,
                "holdings_count": len(holdings) if "holdings" in locals() else 0,
                "dart_applicable": None, "dart_applicable_weight_pct": None,
                "holdings": [], "status": f"수집 오류: {type(exc).__name__}"})

    now_iso = datetime.now(timezone.utc).isoformat()
    output = {"timestamp": now_iso, "fetched_at": now_iso,
              "engine_version": "3.0", "scoring_model": "financial_quality_v3_all_holdings_multi_market",
              "analysis_scope": "보유 ETF + 거래대금 상위 30개 + 1차 발굴 매수후보/고득점 관심종목",
              "candidate_rule": "매수후보 전체 및 adjusted_score 60점 이상 관심종목",
              "collection_method": "100개사 단위 DART 주요계정 벌크수집 + 보유/1차 후보 ETF 편입기업 전체재무제표 심층수집 + 영구 캐시",
              "analysis_depth_rules": "전체 ETF 편입기업은 주요계정, 보유 ETF 및 1차 발굴 매수후보/고득점 관심 ETF의 편입기업은 전체 재무제표(BS/IS/CF) 심층분석",
              "company_cache_count": len(PERSISTENT_COMPANY_CACHE),
              "dart_bulk_api_batches": BULK_API_BATCH_COUNT,
              "dart_bulk_companies": BULK_API_COMPANY_COUNT,
              "dart_bulk_api_available": BULK_API_AVAILABLE,
              "freshness_rule_days": 180, "scored_count": len(results), "results": results}
    os.makedirs("data", exist_ok=True)
    atomic_write_json("data/dart_smart_scores.json", output, indent=2)
    print(f"[완료] ETF {len(results)}개 DART 재무품질 평가 저장")

if __name__ == "__main__":
    main()
