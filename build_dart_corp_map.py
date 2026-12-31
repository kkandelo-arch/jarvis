"""
DC 자비스 - DART 기업고유번호 매핑 수집
DART Open API의 corpCode.xml(전체 상장사 고유번호 목록, zip 압축)을 받아서
종목코드 -> DART고유번호 매핑을 data/dart_corp_map.json 에 저장
"""
import io
import json
import os
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone

import requests
from json_io import atomic_write_json

DART_API_KEY = os.environ.get("DART_API_KEY", "").strip()
CORP_CODE_URL = "https://opendart.fss.or.kr/api/corpCode.xml"


def extract_corp_xml(response_bytes):
    """DART 오류 XML을 ZIP으로 오인하지 않고 명확한 API 오류로 보고한다."""
    try:
        with zipfile.ZipFile(io.BytesIO(response_bytes)) as archive:
            names = archive.namelist()
            if not names:
                raise RuntimeError("DART corpCode ZIP 파일에 XML 항목이 없습니다.")
            xml_names = [name for name in names if name.lower().endswith(".xml")]
            if not xml_names:
                raise RuntimeError("DART corpCode ZIP 파일에 XML 파일이 없습니다.")
            return archive.read(xml_names[0])
    except zipfile.BadZipFile as exc:
        try:
            root = ET.fromstring(response_bytes)
        except ET.ParseError:
            preview = response_bytes[:160].decode("utf-8", errors="replace")
            raise RuntimeError(
                f"DART 응답이 ZIP이 아니며 오류 XML도 아닙니다. 응답 앞부분: {preview!r}"
            ) from exc

        status = (root.findtext("status") or "").strip()
        message = (root.findtext("message") or "").strip()
        if status:
            raise RuntimeError(
                f"DART API 오류 {status}: {message or '상세 메시지 없음'}"
            ) from exc
        raise RuntimeError("DART 응답 XML에 API 상태코드가 없습니다.") from exc


def main():
    print("[디버그] DART 기업고유번호 목록 다운로드 시도...")
    api_key = DART_API_KEY or os.environ.get("DART_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("DART_API_KEY 환경변수가 설정되지 않았습니다.")
    resp = requests.get(CORP_CODE_URL, params={"crtfc_key": api_key}, timeout=30)
    resp.raise_for_status()

    print(f"[디버그] 응답 크기: {len(resp.content)} bytes, content-type: {resp.headers.get('content-type')}")
    xml_bytes = extract_corp_xml(resp.content)
    root = ET.fromstring(xml_bytes)

    mapping = {}
    total = 0
    for corp in root.findall("list"):
        total += 1
        corp_code = corp.findtext("corp_code")
        corp_name = corp.findtext("corp_name")
        stock_code = corp.findtext("stock_code")
        if stock_code and stock_code.strip():
            mapping[stock_code.strip()] = {
                "corp_code": corp_code,
                "corp_name": corp_name,
            }

    if not mapping:
        raise RuntimeError("DART corpCode 응답에서 상장 종목코드 매핑이 0건입니다. 기존 파일을 보존합니다.")

    print(f"[디버그] 전체 {total}건 중 상장(종목코드 보유) {len(mapping)}건 매핑")

    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_count": len(mapping),
        "mapping": mapping,
    }

    os.makedirs("data", exist_ok=True)
    output_path = "data/dart_corp_map.json"
    temp_path = output_path + ".tmp"
    atomic_write_json(temp_path, result)
    os.replace(temp_path, output_path)

    print("[디버그] 저장 완료")


if __name__ == "__main__":
    main()
