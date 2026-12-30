"""KRX 다음 연도 휴장일 자동 갱신기.

- market_schedule.load_all_holidays()의 마지막 등록일이 45일 이내로 남으면
  공공데이터포털 특일정보 API(DATA_GO_KR_SERVICE_KEY)로 다음 연도 법정공휴일을 조회하고,
  KRX 고유 휴장일(근로자의 날 5/1, 연말 마지막 평일 휴장일)을 합쳐
  data/krx_holidays_extra.json에 저장한다.
- 외부 API 실패 시에도 파이프라인을 중단시키지 않고 종료 코드 0을 반환하며,
  기존 30일 전 휴장일 만료 경고가 안전망으로 작동한다.
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

import market_schedule as ms

EXTRA_HOLIDAYS_PATH = ms.EXTRA_HOLIDAYS_PATH
SYNC_MARGIN_DAYS = 45
SPECIAL_DAY_API_URL = (
    "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"
)


def krx_year_end_closing_day(year: int) -> date:
    """KRX 연말 휴장일: 12월 마지막 평일."""
    cur = date(year, 12, 31)
    while cur.weekday() >= 5:
        cur -= timedelta(days=1)
    return cur


def _parse_rest_de_items(payload):
    """공공데이터포털 특일정보 JSON 응답에서 공휴일 date 목록 추출."""
    dates = set()
    body = ((payload or {}).get("response") or {}).get("body") or {}
    items = body.get("items")
    if not items:
        return dates
    item_list = items.get("item") if isinstance(items, dict) else items
    if isinstance(item_list, dict):
        item_list = [item_list]
    if not isinstance(item_list, list):
        return dates
    for item in item_list:
        if not isinstance(item, dict):
            continue
        if str(item.get("isHoliday", "Y")).upper() != "Y":
            continue
        locdate = str(item.get("locdate") or "").strip()
        if len(locdate) == 8 and locdate.isdigit():
            try:
                d = datetime.strptime(locdate, "%Y%m%d").date()
                if d.weekday() < 5:
                    dates.add(d)
            except ValueError:
                continue
    return dates


def fetch_korean_public_holidays(year: int, service_key: str, timeout: int = 12):
    """지정 연도(1~12월) 한국 법정공휴일(평일) 조회."""
    if not service_key:
        raise RuntimeError("DATA_GO_KR_SERVICE_KEY 환경변수 없음")
    found = set()
    # 공공데이터포털 키는 이미 인코딩되었을 수도, 원문일 수도 있음
    encoded_key = (
        service_key
        if "%" in service_key
        else urllib.parse.quote(service_key, safe="")
    )
    for month in range(1, 13):
        url = (
            f"{SPECIAL_DAY_API_URL}?serviceKey={encoded_key}"
            f"&solYear={year}&solMonth={month:02d}&numOfRows=50&_type=json"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "dc-jarvis-holiday-sync/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        payload = json.loads(raw)
        header = ((payload or {}).get("response") or {}).get("header") or {}
        code = str(header.get("resultCode") or "00")
        if code not in ("00", "0", ""):
            raise RuntimeError(f"data.go.kr 특일 API 오류({code}): {header.get('resultMsg')}")
        found.update(_parse_rest_de_items(payload))
    return found


def build_krx_holidays_for_year(year: int, public_holidays):
    """법정공휴일 + KRX 고유 휴장일(근로자의 날·연말 휴장일) 병합."""
    result = {d for d in public_holidays if d.year == year and d.weekday() < 5}
    labor_day = date(year, 5, 1)
    if labor_day.weekday() < 5:
        result.add(labor_day)
    result.add(krx_year_end_closing_day(year))
    return sorted(result)


def sync_holidays(
    today=None,
    extra_path=EXTRA_HOLIDAYS_PATH,
    service_key=None,
    target_year=None,
    force=False,
    fetcher=None,
):
    now_kst = datetime.now(ms.KST)
    today_date = today or now_kst.date()
    existing_all = ms.load_all_holidays(extra_path)
    current_max = max(existing_all)

    if target_year is None:
        if not force and today_date < current_max - timedelta(days=SYNC_MARGIN_DAYS):
            return {
                "updated": False,
                "reason": "not_due",
                "holiday_list_until": current_max.isoformat(),
            }
        target_year = current_max.year + 1

    key = service_key if service_key is not None else os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    fetch_fn = fetcher or fetch_korean_public_holidays
    public_holidays = fetch_fn(target_year, key)
    if len(public_holidays) < 8:
        raise RuntimeError(
            f"{target_year}년 공휴일 조회 건수가 비정상적으로 적습니다 ({len(public_holidays)}건)"
        )

    year_holidays = build_krx_holidays_for_year(target_year, public_holidays)
    existing_extra = set()
    existing_years = set()
    if os.path.exists(extra_path):
        try:
            with open(extra_path, "r", encoding="utf-8") as f:
                old = json.load(f)
            for item in old.get("holidays", []):
                existing_extra.add(str(item)[:10])
            for y in old.get("synced_years", []):
                existing_years.add(int(y))
        except Exception:
            pass

    for d in year_holidays:
        existing_extra.add(d.isoformat())
    existing_years.add(int(target_year))

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source": "data.go.kr SpcdeInfoService/getRestDeInfo + KRX(근로자의날·연말휴장일)",
        "synced_years": sorted(existing_years),
        "holidays": sorted(existing_extra),
    }
    os.makedirs(os.path.dirname(extra_path) or ".", exist_ok=True)
    tmp = extra_path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, extra_path)

    new_max = max(ms.load_all_holidays(extra_path))
    return {
        "updated": True,
        "year": target_year,
        "added_count": len(year_holidays),
        "holiday_list_until": new_max.isoformat(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="KRX 휴장일 자동 갱신")
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        res = sync_holidays(target_year=args.year, force=args.force)
        print(f"[휴장일 자동갱신] {json.dumps(res, ensure_ascii=False)}")
    except Exception as exc:
        print(f"[휴장일 자동갱신 건너뜀] {type(exc).__name__}: {str(exc)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
