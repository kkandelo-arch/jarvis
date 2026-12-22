#!/usr/bin/env python3
"""W14-1b: ETF 과거 일별 전종목 자료를 연도별 파일로 모은다.

- 요청: krx_openapi.fetch_etf_daily_trade(기준일 1개). KRX Open API를 먼저 쓰고,
  실패하면 공공데이터포털로 바꾼다(F11·F15). 이 파일은 그 함수를 그대로 쓴다.
- 그날 응답을 거르지 않고 모두 저장한다. 그날 상장돼 있던 ETF가 전부 남는다.
- 평일만 요청한다. 0행인 날은 done에 0으로 남긴다(휴장일 등).
- 이미 받은 날은 다시 요청하지 않는다. 실패한 날은 failed에 남기고 다음 실행에서 다시 요청한다.
- 값은 바꾸지 않고 문자열로 저장한다. 출처: 한국거래소, 금융위원회(공공데이터포털).
"""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import time

SCHEMA_VERSION = 1
KST = dt.timezone(dt.timedelta(hours=9))
DATE_COL = "request_bas_dd"
DEFAULT_TAG = "etf-history-v1"
SOURCE = ("KRX Open API ETF 일별매매정보(etf_bydd_trd). KRX 실패 시 금융위원회 증권상품시세정보"
          "(공공데이터포털 getETFPriceInfo_V2)를 KRX 필드 이름으로 바꾼 값(krx_openapi.fetch_etf_daily_trade)")
ATTRIBUTION = "출처: 한국거래소(KRX Open API), 금융위원회(공공데이터포털). 원값을 바꾸지 않고 저장"
SCOPE = "기준일마다 응답된 ETF 전종목을 거르지 않고 저장(그날 상장돼 있던 종목 전부). 평일만 요청"


def parse_date(text):
    text = str(text or "").strip()
    if not re.fullmatch(r"\d{8}", text):
        raise ValueError(f"날짜는 YYYYMMDD 형식이어야 함: {text!r}")
    return dt.datetime.strptime(text, "%Y%m%d").date()


def default_end(now=None):
    now = now or dt.datetime.now(KST)
    return now.astimezone(KST).date() - dt.timedelta(days=1)


def weekdays(start, end):
    day = start
    while day <= end:
        if day.weekday() < 5:
            yield day
        day += dt.timedelta(days=1)


def data_path(directory, year):
    return os.path.join(directory, f"etf_daily_{year}.csv.gz")


def days_path(directory, year):
    return os.path.join(directory, f"etf_daily_{year}_days.json")


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float) and value != value:
        return ""
    return str(value)


def frame_rows(frame, date_text):
    """DataFrame → (열 목록, 행 목록). 인덱스(ticker 등)는 열로 꺼낸다."""
    if frame is None or len(frame) == 0:
        return [], []
    index = getattr(frame, "index", None)
    names = [n for n in (getattr(index, "names", None) or []) if n]
    if names or type(index).__name__ != "RangeIndex":
        frame = frame.reset_index()
    columns = [DATE_COL] + [str(c) for c in frame.columns if str(c) != DATE_COL]
    rows = []
    for record in frame.to_dict(orient="records"):
        row = {str(k): _cell(v) for k, v in record.items()}
        row[DATE_COL] = date_text
        rows.append(row)
    return columns, rows


def load_status(directory, year):
    done, failed = {}, {}
    path = days_path(directory, year)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            loaded = json.load(fh)
        done = {str(k): int(v) for k, v in (loaded.get("done") or {}).items()}
        failed = {str(k): str(v) for k, v in (loaded.get("failed") or {}).items()}
    return done, failed


def load_rows(directory, year):
    path = data_path(directory, year)
    if not os.path.exists(path):
        return [], []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def gzip_bytes(text):
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0) as gz:
        gz.write(text.encode("utf-8"))
    return buf.getvalue()


def write_year(directory, year, columns, rows, done, failed):
    os.makedirs(directory, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get(DATE_COL, ""), r.get("ticker", ""), r.get("index", "")))
    fields = columns or [DATE_COL]
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in fields})
    with open(data_path(directory, year), "wb") as fh:
        fh.write(gzip_bytes(text.getvalue()))
    with open(days_path(directory, year), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"schema_version": SCHEMA_VERSION, "year": year,
                   "done": dict(sorted(done.items())), "failed": dict(sorted(failed.items()))},
                  fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return rows


def collect(start, end, directory, fetch, pause=0.2, max_seconds=None,
            clock=time.monotonic, sleep=time.sleep, log=print, checkpoint_every=50):
    began = clock()
    summary = {"requested": 0, "new_rows": 0, "zero_new": 0, "failed_new": 0,
               "pending": [], "stopped_by_budget": False}
    for year in range(start.year, end.year + 1):
        first = max(start, dt.date(year, 1, 1))
        last = min(end, dt.date(year, 12, 31))
        done, failed = load_status(directory, year)
        todo = [d.strftime("%Y%m%d") for d in weekdays(first, last)]
        todo = [k for k in todo if k not in done]
        if not todo:
            log(f"[건너뜀] {year}: 요청할 날 0개(이미 받음)")
            continue
        columns, rows = load_rows(directory, year)
        present = {r.get(DATE_COL) for r in rows}
        since_save = 0
        touched = False
        for key in todo:
            if max_seconds is not None and clock() - began >= max_seconds:
                if not summary["stopped_by_budget"]:
                    log(f"[시간 예산] {key}부터 다음 실행에서 이어 받음")
                summary["stopped_by_budget"] = True
                summary["pending"].append(key)
                continue
            try:
                new_columns, new_rows = frame_rows(fetch(key), key)
            except Exception as exc:  # 날짜 하나 실패는 기록하고 다음 날로
                failed[key] = f"{type(exc).__name__}: {str(exc)[:200]}"
                summary["failed_new"] += 1
                log(f"[실패] {key} {failed[key]}")
            else:
                if key in present:
                    rows = [r for r in rows if r.get(DATE_COL) != key]
                for c in new_columns:
                    if c not in columns:
                        columns.append(c)
                rows.extend(new_rows)
                done[key] = len(new_rows)
                failed.pop(key, None)
                summary["new_rows"] += len(new_rows)
                if not new_rows:
                    summary["zero_new"] += 1
            touched = True
            summary["requested"] += 1
            since_save += 1
            if summary["requested"] % 20 == 0:
                log(f"[진행] {key} | 이번 요청 {summary['requested']}일 | 새 행 {summary['new_rows']} "
                    f"| 0행 {summary['zero_new']} | 실패 {summary['failed_new']}")
            if since_save >= checkpoint_every:
                rows = write_year(directory, year, columns, rows, done, failed)
                since_save = 0
            if pause:
                sleep(pause)
        if touched or done or failed:
            rows = write_year(directory, year, columns, rows, done, failed)
            zero = sum(1 for v in done.values() if v == 0)
            log(f"[연도] {year}: 받은 날 {len(done)} | 행 {len(rows)} | 0행 {zero} | 실패 {len(failed)}")
    return summary


def _sha256(path):
    with open(path, "rb") as fh:
        payload = fh.read()
    return hashlib.sha256(payload).hexdigest(), len(payload)


def build_manifest(directory, start, end, summary=None, tag=DEFAULT_TAG, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    files = []
    names = sorted(os.listdir(directory)) if os.path.isdir(directory) else []
    for name in names:
        match = re.fullmatch(r"etf_daily_(\d{4})\.csv\.gz", name)
        if not match:
            continue
        year = int(match.group(1))
        done, failed = load_status(directory, year)
        sha, size = _sha256(os.path.join(directory, name))
        days_sha = None
        if os.path.exists(days_path(directory, year)):
            days_sha = _sha256(days_path(directory, year))[0]
        with_rows = sorted(k for k, v in done.items() if v > 0)
        files.append({
            "year": year, "file": name, "sha256": sha, "bytes": size,
            "days_file": os.path.basename(days_path(directory, year)), "days_sha256": days_sha,
            "rows": sum(done.values()), "days_done": len(done), "days_with_rows": len(with_rows),
            "zero_dates": sorted(k for k, v in done.items() if v == 0),
            "failed_dates": dict(sorted(failed.items())),
            "first_date": with_rows[0] if with_rows else None,
            "last_date": with_rows[-1] if with_rows else None,
        })
    summary = summary or {}
    pending = list(summary.get("pending") or [])
    return {
        "schema_version": SCHEMA_VERSION, "task": "W14-1b", "collected_at": now.isoformat(),
        "release_tag": tag, "requested_range": {"start": start.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d")},
        "source": SOURCE, "attribution": ATTRIBUTION, "scope": SCOPE, "date_column": DATE_COL,
        "files": files,
        "totals": {
            "rows": sum(f["rows"] for f in files), "bytes": sum(f["bytes"] for f in files),
            "days_done": sum(f["days_done"] for f in files),
            "zero_dates": sum(len(f["zero_dates"]) for f in files),
            "failed_dates": sum(len(f["failed_dates"]) for f in files),
        },
        "this_run": {
            "requested": summary.get("requested", 0), "new_rows": summary.get("new_rows", 0),
            "zero_new": summary.get("zero_new", 0), "failed_new": summary.get("failed_new", 0),
            "pending_count": len(pending), "pending_first": pending[0] if pending else None,
            "stopped_by_budget": bool(summary.get("stopped_by_budget")),
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="W14-1b ETF 과거 일별 전종목 자료 수집")
    parser.add_argument("--start", default="20200102")
    parser.add_argument("--end", default="")
    parser.add_argument("--dir", default="build/etf_history")
    parser.add_argument("--manifest", default="data/etf_history_archive_manifest.json")
    parser.add_argument("--tag", default=DEFAULT_TAG)
    parser.add_argument("--pause", type=float, default=0.2)
    parser.add_argument("--max-minutes", type=float, default=300)
    args = parser.parse_args(argv)
    start = parse_date(args.start)
    end = parse_date(args.end) if str(args.end or "").strip() else default_end()
    if end < start:
        raise SystemExit(f"종료일 {end}이 시작일 {start}보다 앞섬")
    print(f"[범위] {start} ~ {end} | 저장 {args.dir} | 시간 예산 {args.max_minutes}분")

    import krx_openapi

    def fetch(key):
        try:
            return krx_openapi.fetch_etf_daily_trade(key)
        finally:
            cache = getattr(krx_openapi, "_PORTAL_CACHE", None)
            if isinstance(cache, dict):
                cache.clear()  # 여러 해를 도는 동안 포털 응답이 메모리에 쌓이지 않게

    summary = collect(start, end, args.dir, fetch, pause=args.pause, max_seconds=args.max_minutes * 60)
    manifest = build_manifest(args.dir, start, end, summary, args.tag)
    os.makedirs(os.path.dirname(args.manifest) or ".", exist_ok=True)
    with open(args.manifest, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    run, tot = manifest["this_run"], manifest["totals"]
    print(f"[요약] 이번 요청 {run['requested']}일 | 새 행 {run['new_rows']} | 0행 {run['zero_new']} "
          f"| 실패 {run['failed_new']} | 남은 날 {run['pending_count']}")
    print(f"[전체] 파일 {len(manifest['files'])}개 | 행 {tot['rows']} | {tot['bytes']} bytes "
          f"| 0행 날짜 {tot['zero_dates']} | 실패 날짜 {tot['failed_dates']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
