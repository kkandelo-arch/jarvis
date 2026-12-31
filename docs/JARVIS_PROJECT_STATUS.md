# Jarvis 통합 개발 현황·실패·API·다음 작업 기록

- 기준일: 2026-12-03 (KST)
- 저장소: `kkandelo-arch/jarvis`
- 작업 브랜치: `feat/stock-first-signal-prioritization`
- PR: #13 — Open / Draft / 미병합 / 미배포
- 문서 위계: 제품 목적·투자판단의 최상위 기준은 `JARVIS_CORE_PURPOSE.md`다. 이 문서는 개발 현황·실패·API·검증 증거를 기록하며, 제품 요구사항을 새로 정의하거나 최상위 목적을 대체하지 않는다. 단계 순서는 `JARVIS_DEVELOPMENT_ROADMAP.md`, 시점별 결정·실시 이력은 `JARVIS_DECISION_IMPLEMENTATION_LOG.md`에 둔다.
- 상태 표기 원칙: 코드 반영, 자동 테스트 통과, GitHub Actions 통과, 실서버 데이터 수집, 산출물 품질 검증은 서로 다른 완료 조건이다. 앞 단계 성공을 뒤 단계 성공으로 확대 해석하지 않는다.

## 1. 고정된 제품 목적과 범위

Jarvis는 퇴직연금 DC제도에서 투자 대상으로 삼는 국내 상장 ETF를 대상으로 ETF 자체와 관련 근거 데이터를 분석해 **위기와 기회를 포착**하고, ETF별 매수·매도·비중 확대·비중 축소·유지 판단과 근거를 지원하는 시스템이다. 자동 주문·자동 매매는 하지 않는다. 제품 목적과 판단 원칙은 `JARVIS_CORE_PURPOSE.md`를 우선 적용한다.

- 최종 분석 단위는 개별 ETF다. 구성종목 기업의 실적·공시는 ETF 판단을 보조하는 근거이며 개별 주식 추천 앱으로 바꾸지 않는다.
- 유니버스는 KRX 현행 ETF 모집단을 기준으로 일반 1배 ETF를 포함하고 레버리지·인버스·선물형·리츠 ETF를 제외한다. 합성형이라는 이유만으로 제외하지 않는다.
- 2026-12-02 기준 KRX 현행목록 1,194개, 분석대상 1,045개, 제외 149개(레버리지 62, 인버스 40, 선물형 33, 리츠 14), 확인 필요 0개로 기록되어 있다.
- 증권사별 목록으로 한정하지 않는다. Mirae Asset 선호는 유니버스 제한 조건이 아니다. KB증권 계좌를 전제로 하지 않는다.
- DC 위험자산 70% 한도 계산, 증권사별 사전심의/정책심의, 법령 전수심사 및 법률적 적격성 승인 절차는 개발 범위에서 제외한다. ETF 사전분류는 레버리지·인버스·선물형·리츠 제외를 적용하는 단순 분석 유니버스 유형 필터다.
- 개인계좌 연동, 잔고 서버동기화, 일일 거래원장, 자동매매는 범위 밖이다. 보유현황 화면에는 보유 등록·추가매수·부분매도·전량매도 및 수량/평균매입가/매입금액/현재가/수익률/손익을 지원한다.
- UI는 5탭이며 순서는 보유현황 → 판단 → 발굴 → 감시 → 데이터다.

## 2. 전체 개발 단계와 현재 판정

| 순서 | 작업 단계 | 현재 판정 | 남은 완료 조건 |
|---:|---|---|---|
| 0 | 제품 목적·ETF 범위·제외조건 확정 | 완료 | 범위 변경은 사용자 지시 때만 |
| 1 | KRX 현행 ETF 모집단·기본정보 자동수집 및 코드 무결성 | 부분 완료 | 현행목록 1,194개 대조는 확인. 주기적 운영 갱신 지속성 확인 |
| 2 | KIND ETF 상품자료 연결 | 부분 완료 | 1,194/1,194 캐시 검증. 상품자료의 원문 최신성·상품별 갱신 검증은 별도 |
| 3 | DC ETF 분석 유니버스 분류 | 코드/스냅샷 검증 완료 | 일일 파이프라인에서 매번 최신 기준일 동기화 확인 |
| 4 | KRX 일별 가격·거래량·NAV/AUM 수집 | 실패/미완료 | `etf_bydd_trd` timeout 해소, 최신 원본·이력·커버리지 검증 |
| 5 | 시장 이력 380일 백필·전종목 커버리지 | 미검증 | 최신 manifest 및 실제 row/date coverage 확인 |
| 6 | ETF별 발굴·위기/기회 판단 산출 | 미완료 | 1,045개 실제 입력, 산출 개수·근거·기준일 검증 |
| 7 | 데이터 신선도 엔진·상태표시 | 부분 완료 | helper 테스트 성공. 후속 system_health/UI 통합 테스트 미확인, ETF 상세 UI 미완료 |
| 8 | ETF 자체 투자자별 수급 원본 확보 | 미완료/권한 미확인 | 공식 API·상품 승인/이용조건, KODEX 200 원본 검증 |
| 9 | ETF 설정·환매 추정 및 NAV/AUM 신호 | 부분 구현 | 실제 최신 원본 기반 산출 검증. 투자자 순매매와 명확히 분리 |
| 10 | 구성종목 PDF·기업실적·DART 공시 연결 | 기반 일부 완료 | ETF별 최신 PDF·구성종목 매칭, ETF 판단 근거 반영 검증 |
| 11 | 판단엔진·판정근거·UI 통합 | 부분 구현 | 최신 데이터로 1,045개 ETF 판단, 직관적 라벨과 근거 검증 |
| 12 | holdings 화면·상호작용·저장 안정성 | 코드 일부 구현/CI 통과 이력 | 실제 앱 흐름과 최신 PR 통합 UI 재검증 |
| 13 | 운영 스케줄·데이터 건강검사·실서버 안정화 | 미완료 | 연속 운영 성공, 실패 경고, 오래된 데이터 판단 차단 검증 |
| 14 | 최종 통합 검증 및 배포 | 미완료 | 사용자 승인 전 병합·배포 금지 |

## 3. 현재 데이터 스냅샷과 신선도 문제

확인된 2026-12-03 감사 결과:
- `data/krx_etf_listing_master.json`: 기준일 2026-12-02, 1,194개.
- `data/dc_etf_universe.json`: 기준일 2026-12-02, 1,194개 분류, 분석대상 1,045개, 제외 149개.
- `data/etf_master_list.json`: 기준일 2026-12-01로 확인된 이전 감사 스냅샷. 최신 run에서 수집기 실패 시 기존 파일 보존.
- `data/etf_market_history_manifest.json`: 이전 감사 당시 기준일 2026-11-30, 1,191개. 현재 최신 커버리지 재검증 필요.
- `data/daily_data_pipeline.json`: pipeline_version 1.7, timestamp 2026-12-02T23:53:52Z, status failed. 마스터·KIND·분류는 완료, KRX 일별매매자료 갱신 단계에서 실패.
- `data/etf_discovery.json`: 이전 감사 당시 scanned_count=0, universe_count=0, top5=[]인 차단 결과. 최신 1,045개 판단 산출이 완료됐다고 볼 수 없다.
- `data/system_health.json`: 이전 감사 당시 2026-12-01 데이터. 새 신선도 필드가 실서버 JSON에 실제 기록됐는지는 아직 확인하지 못했다.

데이터 신선도는 원천 기준시각(source_as_of)과 실제 수집시각(fetched_at)을 분리한다. 파일 저장시각(updated_at)이나 임의 timestamp를 수집시각으로 오인하지 않는다. 기준시각이 없거나 수집시각이 확인되지 않으면 정상 최신 데이터로 취급하지 않는다.

## 4. 실패·오류·수정 이력 요약

### KRX ETF 일별매매 API timeout
- API: `etf_bydd_trd`, endpoint `https://data-dbg.krx.co.kr/svc/apis/etp/etf_bydd_trd`.
- run `46996260698` attempt 2: 최근 7개 거래일 후보 요청이 30초 read timeout. KRX 마스터 1,194, KIND 1,194/1,194, 분석대상 1,045 분류는 성공했으나 시세/NAV/판단 갱신 실패.
- `build_etf_master_list.py`에 Session 재사용, connect/read timeout 10/45초, 연속 2회 timeout circuit breaker, 실패 시 기존 파일 보존, 성공 시 atomic replace를 반영.
- `tests/test_build_etf_master_list.py` 2개 테스트 추가. run `46998204000`에서 신규 테스트 2/2 및 데이터 파이프라인 회귀 테스트 성공.
- 실서버 run `46998063876`: 2026-12-02와 12-01 요청이 각각 45초 read timeout. 회로차단은 정상 작동했지만 데이터 갱신 실패.
- 전체 파이프라인 run `46998635443` / job `143884829153`: 최종 failure. 마스터/KIND/분류 단계 성공, 가격/NAV/판단 갱신 실패.
- 조치: 무목적 반복 재실행 중단. KRX 운영상태·개인 서비스 승인·요청 예시 확인 및 허용된 대체 데이터 경로 검토. 확인 전 타 공급자 데이터로 임의 대체 금지.

### CI/UI 오류
- UI run `46998063715`: workflow가 `공식 DC 공통 유니버스` 문자열을 기대했지만 실제 UI는 `시장 공통 DC 적격 유니버스`. 법적 보증으로 오인될 문구를 UI에 추가하지 않고 CI grep 기준을 실제 문구에 맞춤.
- UI run `46998576838` / job `143884618794`: JavaScript syntax 및 UI 필수 컨트롤/상세 핸들러 검증 성공.
- 데이터 파이프라인 회귀 run `46998204000`: fixture에 `audit.krx_master_as_of`가 없어 발생한 기존 테스트 실패를 fixture에 실제 기준일을 추가해 해결. validator를 약화하지 않음.
- 과거 run `46998063813`, `46998126639`는 위 fixture 누락으로 실패한 이력이 있으며 성공으로 소급 처리하지 않음.
- 최신 freshness UI 통합 수정 후 별도 Actions 검증은 아직 확인되지 않음.

### ETF 투자자 수급 조사/검증 오류
- KRX 공식 ETF 메뉴에 투자자별 거래실적 및 개별종목 화면이 존재하고 화면 ID `MDCSTAT023`이 노출된다. 그러나 실제 ETF 메뉴에서 KODEX 200을 선택한 요청 payload/원문 응답을 확보하지 못했다.
- 실서버 probe run `46984236387` / job `143833440535`: KRX 로그인은 성공했으나 일별추이 응답 행이 비어 실패. ETF 메뉴 경로·종목선택이 입증되지 않아 ETF 수급 검증 성공으로 간주하지 않는다.
- 임시 일반 화면 probe 및 workflow는 ETF 전용 원천으로 입증되지 않아 제거했다. 커밋 이력은 결정 로그에 보존.
- 비공개 BLD 직접호출·화면 스크래핑·대량 자동화는 공식 허용범위 확인 전 금지. 유료 구매는 사용자 승인 전 금지.

### DART
- 초기 DART 실서버 응답은 XML `status=800`(서비스 점검)으로 ZIP 수집 실패. run `46921312089` 재실행 최신 job `143828292724`는 성공.
- DART 원본 ZIP 3,641,627 bytes, `CORPCODE.xml`, 120,134개 기업 레코드, 상장 종목코드 매핑 4,023건 확인. 자동 커밋 후 main 파일 timestamp `2026-12-02T22:17:28Z`, total_count=4023 확인.
- 이는 구성기업 공시 연결용 종목코드→DART corp_code 매핑이다. ETF 자체 수급 데이터가 아니다.
- ETF 상품별 공시 원문 매칭 및 ETF 판단 연결은 미완료. 별도 실서버 원문 확인에서 DART 서비스 점검/응답 문제는 성공 데이터와 분리한다.

### 신선도 메타데이터 구현 주의 및 수정
- `data_freshness.py` 및 테스트 5개 추가. run `46999893090` / job `143889291736`에서 helper compile 및 5/5 테스트, 회귀 테스트 성공.
- 후속으로 `system_health.py`와 `docs/index.html` 데이터 상태 UI에 신선도 필드를 연결하고 UI workflow 검증을 추가했다. 이 후속 통합 이후의 CI 실행은 아직 확인되지 않음.
- 코드 재검토에서 일반 `timestamp` 및 `updated_at`는 파일 생성/저장시각일 수 있으므로 실제 fetch time으로 간주하면 안 된다는 문제를 발견했다. `data_freshness.py`의 수집시각 인식 필드를 `fetched_at`, `collected_at`, `source_checked_at`로 제한하고, 테스트에서도 timestamp/updated_at만 있는 경우 확인불가로 유지하도록 보강했다.
- CI push path filter에서 새 helper/test 경로가 누락된 것을 발견해 `data_freshness.py`, `tests/test_data_freshness.py`를 push 필터에 추가했다. 이 수정 이후 CI 실행은 미확인.
- 현재 helper의 5개 기본 테스트는 이전 버전에서 통과했으며, 위 안전성 보강 이후 5개 테스트의 최신 코드 실행은 다시 확인해야 한다.

## 5. 현재 사용·검토 중인 API 및 데이터 원천

| 원천/API | 용도 | 현재 상태/주의 |
|---|---|---|
| KRX Open API `etf_bydd_trd` | ETF 일별매매·가격 관련 원천 | 코드/Secret 연결, 실서버 45초 timeout 반복. 최신 데이터 수집 실패 |
| KRX ETF Finder `finder_dataetfisu` / listing `MDCSTAT04601` | 현행 ETF 전종목 기본정보·단축코드·ISIN | 1,194개 목록 검증 성공 기록 |
| KRX ETF product details | KIND 공식 상품자료 연결 | 1,194/1,194 캐시 검증 성공. 개별 원문 최신성 별도 검증 |
| KRX ETF 투자자별 거래실적(개별종목) | ETF 자체 개인·외국인·기관 수급 | 공식 메뉴·데이터 상품 존재 확인. 공개 Open API 서비스 목록에서 ETF 투자자 수급 API 미확인. 승인/가격/자동수집 권한/실데이터 미확인 |
| KRX Data Marketplace | 1분·10분·일별 ETF/ETN/ELW 투자자 거래실적 상품 | 상품 카탈로그 존재. 화면 자동수집 권한으로 간주 금지. 이용약관상 무단 자동수집 제한 확인 |
| DART OpenDART corpCode | 구성기업 공시 종목코드 매핑 | 실서버 수집 성공, 4,023 상장 종목 매핑. ETF별 공시 원문 연결 미완료 |
| DART 공시 API | 구성기업 실적/공시 원문 | 서비스 상태 800 실패 이력, 후속 corpCode 수집 성공과 구분. ETF별 원문 매칭 검증 필요 |
| 운용사 ETF 구성종목 PDF | ETF 구성종목/비중 근거 | 수집 모듈 존재. ETF별 최신 PDF·파싱·기준일 검증 필요 |
| FRED | 거시 보조지표 | 설정 활성화 상태 기록. 실제 최근 수집/분석 연결 검증 필요 |
| pykrx | KRX 거래일 달력·보조 조회 | system_health의 거래일 조회에 사용. KRX 공식 Open API 대체 데이터로 간주하지 않음 |
| GitHub Actions / GitHub REST API | CI, 스케줄, workflow dispatch, 로그·artifact·commit | 실제 검증 및 자동화에 사용 |
| KB Securities IVU10430 | 과거 개별주식용 수급 경로 | KB 계정 전제·개별주식용이므로 Jarvis ETF 수급에 사용하지 않음 |

인증키 값은 기록·출력하지 않는다. 사용자가 KRX API key를 GitHub Secrets에 등록했다고 확인했으므로 재설정 요청하지 않는다. 키 등록은 각 서비스의 실제 승인 및 endpoint 정상 응답과 별개다.

## 6. 데이터 신선도 목표(개발 목표, 공급자 SLA 아님)

- ETF 가격·거래량: 장중 1~10분 목표(실제 원천 제공 주기·권한에 맞춰 조정).
- iNAV·괴리율: 장중 1~10분 목표(제공 원천 확인 필요).
- 투자자별 수급: KRX 공식 발표 후 30분 이내 내부 반영 목표. 실제 발표 시각·잠정/확정 구분을 원본에서 확인.
- 순자산·발행좌수·설정환매: 공식 최신 발표 기준 당일 또는 익일 오전.
- 구성종목 PDF: 운용사 최신 공개자료 기준.
- 기업 실적·공시: 공시 발생 후 가능한 한 신속하게 수집.
- 모든 항목에 원천 기준일, 실제 수집시각, 데이터 연령, 상태, 출처를 기록한다.
- 오래된/미확인 데이터는 화면에서 숨기지 않고 경고한다. 해당 근거가 필요한 매수·매도 판단은 제한하거나 보류한다.

## 7. 다음 작업 순서 — 재정렬된 실행 기준

1. **기록/CI 안정화:** 현재 freshness helper·system_health·UI 변경의 최신 CI를 실행하고 실패 수정. 테스트 파일·모듈의 push/PR path filter 누락 여부 전수 확인.
2. **신선도 모델 보완:** 데이터 원천별 timestamp 의미를 명시. `timestamp`/파일 저장시각을 fetch time으로 추정하지 않음. 실제 수집기가 `fetched_at`와 `source_as_of`를 기록하도록 단계별 연결.
3. **system_health 실데이터 검증:** GitHub Actions에서 system_health 실행 후 생성 JSON을 확인. 각 파일의 source date/fetch time/age/status가 맞는지 확인. 없는 값은 unknown.
4. **UI 신선도 완성:** 데이터 탭과 ETF 상세에 가격·NAV·수급·구성종목·공시 각각의 기준일/수집시각/상태 표시. 현재 데이터 탭 통합 후속 검증 및 ETF 상세 연결은 미완료.
5. **KRX 가격/NAV API 장애 해소:** `etf_bydd_trd` 요청 형식·서비스 승인·endpoint 상태를 KRX에 확인. 같은 요청을 무한 재시도하지 않는다. 허용된 공식 대체 경로만 검토하고, 원본·날짜·행 수·ETF 커버리지 검증.
6. **시장 이력 및 전종목 coverage:** 목표 380일 이력의 실제 시작/종료일·행 수·누락 ETF·중복·NAV/가격 결측을 보고. 1,045개 ETF 전부의 수집/분석 가능 상태를 확인.
7. **ETF 발굴·판단 실행:** 1,045개 실제 최신 데이터 입력으로 발굴 및 판단을 실행하고, ETF별 가격/거래량/NAV/AUM/괴리율/설정환매/공시 근거와 신호 설명을 표본·전수 검증.
8. **ETF 수급 공식 접근 확정:** KRX ETF 개별종목 메뉴 및 데이터 상품에 대한 서면 권한·API ID·전달 방식·가격·이용범위 확인. 문의 초안은 `KRX_DATA_ACCESS_INQUIRY.md`에 있으나 아직 발송하지 않음. 유료 상품은 별도 사용자 승인 전 신청/구매 금지.
9. **KODEX 200 표본 수급 검증:** 공식 승인 경로로 069500 / ISIN KR7069500007 원본 확보. 투자자 유형, 매도/매수/순매수 거래량·거래대금, 단위, 기준일·기준시각, 잠정/확정 검증 후 전 ETF 확대.
10. **DART·구성종목 연결:** DART corpCode 4,023 매핑을 ETF 구성종목에 연결하고 상품별 원문 공시/실적 수집·오류 처리·판단 근거 검증.
11. **운영 안정화 및 통합:** 실패·지연·결측을 숨기지 않는 system_health, 재시도 제한, 알림, 주기 실행 및 데이터 품질 대시보드 검증.
12. **최종 검증:** CI 전체 통과, 실서버 데이터 최신성·coverage·판단 산출 검증, UI 모바일 확인. 이후에도 PR #13은 사용자 승인 전 병합·배포하지 않는다.

## 8. 현재 기준의 명시적 미완료·오류 목록

- KRX ETF 일별매매 API `etf_bydd_trd` 45초 read timeout: 해결되지 않음.
- 가격/NAV 최근 거래일 갱신: 실패.
- 시장 이력 380일·1,191/1,194/1,045 coverage의 최신 실데이터 검증: 미완료.
- 최신 1,045개 ETF 발굴·판단 산출: 확인되지 않음.
- ETF 투자자 수급 공식 API/승인/원문: 미확인·미확보.
- KRX 문의 초안: 미발송.
- 신선도 helper 안전성 보강 이후 테스트 재실행: 미확인.
- system_health/UI 후속 통합 변경 이후 CI/UI 검증: 미확인.
- 실제 system_health JSON의 새 신선도 필드 확인: 미완료.
- ETF 상세 화면별 신선도: 미완료.
- DART ETF별 원문 공시 매칭: 미완료.
- 운영 자동수집의 연속 성공 및 알림/실패 복구: 미완료.

## 9. 작업 원칙 및 기록 규율

- 모든 변경은 feature branch에서 진행하고 PR #13 Draft 유지.
- CI 성공, API 응답 성공, 데이터 파일 생성, 실제 데이터 coverage, ETF 판단 생성은 별도 증거로 기록.
- 실패한 run은 실패로 보존하며 성공으로 소급 변경하지 않는다.
- 재시도는 원인 수정 후 제한적으로 수행한다. timeout에 무한 재시도하지 않는다.
- KRX 화면 로그인 성공을 ETF 수급 원본 확보로 표현하지 않는다.
- AUM 기반 설정·환매 추정치를 투자자 유형별 실제 순매매로 표현하지 않는다.
- API key/secret 값은 로그·문서에 절대 기록하지 않는다.
- 모바일 기기만 사용한다는 제약을 존중하며 사용자에게 로컬 개발환경 설치를 요구하지 않는다.
- 모든 다음 작업은 순서대로 수행하고 단계별로 코드, 테스트, Actions, 실데이터 검증, 문서 갱신 결과를 남긴다.


## 10. 통합 기록 갱신 시 추가 발견사항 (2026-12-03)

- helper 안전성 수정 커밋 `18c58ba`: 수집시각 필드에서 일반 `timestamp` 및 `updated_at` 제거. 명시적 `fetched_at`, `collected_at`, `source_checked_at`만 인정.
- 회귀테스트 커밋 `160d273`: `timestamp`와 `updated_at`만 존재하면 수집시각을 확인불가로 판정하는 테스트 입력으로 보강.
- CI push path filter 누락 수정 커밋 `11cbdd8`: `data_freshness.py`, `tests/test_data_freshness.py` 추가.
- 이 수정으로 실행된 run `47005629623` / job `143909883496`는 실패. py_compile 및 앞선 여러 회귀 테스트는 통과했으나 `test_health_freshness_metadata_exposes_fetch_age`에서 AssertionError(None != 1.0) 발생. 테스트가 명시적 `fetched_at` 대신 `timestamp`를 사용한 것이 원인이다.
- 테스트 수정 커밋 `bade992`: 해당 테스트를 `fetched_at` 사용으로 수정. 후속 workflow 파일 변경 커밋 `1e9f4e5`까지 반영했으나, 해당 최신 커밋에 대한 새 Actions run은 조회되지 않았다. 따라서 최신 통합 CI는 미확인/미통과 상태로 둔다.
- 이 과정에서 발견된 잠재적 의미 오류도 기록한다. `system_health.py`는 `build_freshness_metadata`를 결과 JSON에 추가하지만, 일부 기존 데이터 파일에는 명시적 fetch time 필드가 없을 수 있다. 이 경우 화면은 확인불가를 표시해야 하며, 실제 수집기가 명시적 필드를 기록하기 전에는 최신 수집 완료로 표시하지 않는다.


## 11. 최신 재검증 실행 상태 (2026-12-03)

- 테스트 입력의 `timestamp` → `fetched_at` 수정 및 테스트 파일 변경 후 push CI가 생성됐다: run `47006098863`, job `143911521188`, workflow `Jarvis data pipeline regression tests`.
- 마지막 조회 시 job은 `in_progress`. checkout/setup-python은 완료, dependency 설치가 진행 중이며 compile/test 단계는 대기 중이다. 최종 결과를 아직 확인하지 못했으므로 통과로 처리하지 않는다.
- 현재 PR #13 head: `4437eab51adae90a758af18235efae75a2113ef1`, Draft/open/unmerged.


## 12. 후속 CI 재실패 및 최신 재실행 (2026-12-03)

- run `47006098863` / job `143911521188` 최종 `completed/failure`. 통합 system_health 테스트 8/8 통과, 기본 신선도 테스트 5개 중 2개 실패.
- 실패 테스트: `test_future_fetch_timestamp_is_unknown`, `test_separates_source_date_from_fetch_time`. 두 테스트가 기존 일반 `timestamp` 입력을 실제 수집시각으로 기대했으나, helper는 명시적 `fetched_at`만 인정하도록 강화된 상태였다. 구현 계약에 맞게 두 테스트의 입력을 `fetched_at`으로 수정했다(커밋 `e8d4f01`). 일반 timestamp를 무시하는 테스트는 계속 유지한다.
- 수정 후 최신 run `47006309378` / job `143912260073` 생성. 마지막 확인 시 dependency 설치 중이며 compile/test 단계 대기. 최종 상태는 미확인.


## 13. 최신 CI 검증 결과 확정 (2026-12-03)

- 데이터 파이프라인 회귀 run `47006309378` / job `143912260073`: `completed/success`. py_compile 성공, system_health freshness 8개 통과, data_freshness 5개 통과, 전체 수집·ETF 판단 회귀 테스트 단계 성공.
- UI validation run `47000097262`는 앱 버전 문자열 기대값이 이전 버전 `2026-12-02-25`로 남아 실패했다. JavaScript syntax 단계는 통과했고 필수 UI 문자열 검증에서 실패했다.
- workflow 기대 버전을 실제 앱 버전 `2026-12-03-01`로 정정한 후 UI validation run `47000108023` / job `143890... `(run-level success)로 `completed/success` 확인. 따라서 데이터 신선도 화면 필드 및 UI 정적 검증은 통과.
- UI 정적 검증은 브라우저에서 실제 화면 동작, 실제 system_health JSON 값, ETF 상세 화면 신선도 표시를 증명하지 않는다. 이들은 여전히 별도 미완료다.
- PR #13은 Draft/open/unmerged 상태를 유지한다. 상세 head SHA는 GitHub PR에서 재확인한다.

---

## 14. 2026-12-29 ~ 2026-12-31 누적 개발·검증 현황 (기준: `JARVIS_WORK_STATE.md` v70)

> 참고: 2026-12-03 이후 장기 작업·결정·PR 이력은 `docs/JARVIS_WORK_STATE.md`(현재 v69)와 `docs/JARVIS_DECISION_IMPLEMENTATION_LOG.md`에서 통합 관리된다.

### 14.1 2026-12-29 v65 후속 반영 (PR #98~#100)
- `a8dcce6c` (PR #98): S6-3 실제 JSON 키 교정·보유 한정 급락 경고·모바일 테스트 한도 정비.
- `dac46037` (PR #99): `system_health` 동기화 순서 교정 및 백테스트 이력 깊이 확장.
- `54aae6a6` (PR #100): 깨진 대시보드 버튼 복구 및 모바일 UX 개편.

### 14.2 2026-12-30 완료 커밋 8건 (`b3749810` ~ `342cefc3`)
- `b3749810` (13:13): 수급 신선도 개선, Top5 투자 가능성 보강, ETF CHECK형 랭킹·테마·비교 UI 구축.
- `69ec9f24` (13:59): 5탭 재구성, 홈 허브 인터랙티브 버튼 및 발굴/감시 역할 정리.
- `1e20f1cc` (15:12): `krx_investor_flow.py` 신설 및 `data/krx_investor_flow.json` 파이프라인 연결, KST 타임스탬프 통일, 구성종목 시세·공시 복구 보강.
- `0a40706e` (16:50): 판단 라벨 UI 1차 통일, 상세 화면 수급 연결, 모바일 가독성 개선.
- `1df8f5bc` (16:58): `krx_investor_flow.json`을 종목 상세 모달·보유 카드에 직접 연동.
- `7fc65256` (17:29): 하단 내비게이션 5탭 → 3탭(홈 / 발굴 / 내 자산) 통합 및 `APP_VERSION` 상향.
- `03774fbb` (18:19): 내 자산 탭 재정리, 푸시 알림 연결 검증·자동저장(`cloudflare/subscribe_route_snippet.js`, `send_push.py`, `ops_alerts.py`), KRX 휴장일 자동 동기화(`sync_krx_holidays.py`) 및 운영 자동화 보강.
- `342cefc3` (18:44): 모바일 터치 타깃 보정, 고아 알림 캡션 수정, `data/push_status.json` 404 해소, Playwright UI 검증 워크플로(`.github/workflows/ui-validation.yml`) 고도화.

### 14.3 2026-12-30 최종 수정(로컬 워킹트리) 및 검증 결과
- **수정 범위**: 판단 용어 단일화 및 NAV 프리미엄 +2.0% 진입 보류 방어 강화(`investment_decisions.py`, `holding_alerts.py`, `krx_investor_flow.py`, `refresh_priority_etf_holdings.py`), 대시보드(`docs/index.html`) 판단 보드 `매수 검토` 20건 노출 교정·홈/보드/발굴 3곳 동기화·발굴 필터 `document` 위임 보정·구 용어/배지 제거, 단위테스트 6종 동기화.
- **단위테스트**: `512 / 512` 전체 통과.
- **실제 Chrome 구동 검증**: 모바일(390×844) · 데스크톱(1280×900) 전 항목 PASS (JS 예외·콘솔 error 0건, 3탭·상세 모달 가로 넘침 0px, 매수 검토 3곳 20건·배지 일치, 진입 보류 랭킹 121개·전체목록 131건, 빠른검색 `반도체` 15건, 상세·챗봇 모달 정상, 구 용어·구 배지 0건).
- **배포 전 잔여 확인**: 로컬 `data/investment_actions.json` 타임스탬프가 `data/daily_data_pipeline.json` `completed_at`보다 이후이므로, 커밋 전 `data/investment_actions.json` 원복(코드·기록만 배포) 또는 로컬 파이프라인 전체 재실행으로 정합성 확보 필요.

### 14.4 2026-12-30 배포·CI 확정 및 실운영 Cloudflare Worker 복구 (v67)
- **배포 및 CI 확정**: `2b5cf521`(S8 본 작업), `68d6ec1a`(UI 검증 문구 정합), `e50bd28d`(localhost UI 검증 격리) 푸시 완료. GitHub Actions `Investment decision regression tests`(run `52740537094`), `Jarvis production UI validation`(run `52740537088`), `pages build and deployment`(run `52740536168`) 모두 `completed/success`.
- **실운영 Cloudflare Worker (`dc-jarvis-chat.kkandelo.workers.dev`) 3건 복구·검증**:
  - `GET /holdings`: `HTTP 200` 최신 보유종목(`0183J0`, `0218J0`) 반환 및 CORS `GET` 허용.
  - `POST /quote`: 네이버 실시간 시세 2중 폴백(`SERVICE_ITEM` + `m.stock.naver.com/basic`) 및 등락 부호(`rf`) 보정으로 `069500`, `0183J0`, `0218J0` 실시간 시세 정상 조회.
  - `POST /subscribe`: 웹 푸시 구독 자동 저장 라우트 활성화 및 검증 정상 동작 확인.
- **저장소 백업**: 운영 Worker 전체 코드를 `cloudflare/dc_jarvis_worker.js`로 저장소 관리 편입.
- **구 PR 일괄 정리 (v68)**: 오래된 OPEN PR 5건(`#1`, `#2`, `#3`, `#11`, `#12`)을 최신 `main(v67)` 대체 완료 사유로 종료하고, `#8`·`#13`은 기존 `MERGED` 상태임을 확인 → 현재 저장소 OPEN PR **0건**.

### 14.5 2026-12-31 발굴 탭 투자 판단 보드 보유·축소 정합성 수정 (v69)
- **커밋**: `c333ef60` (`docs/index.html` 단독 수정).
- **v70 (2026-12-31, `2299fc5e`)**: 모바일 화면에서 자비스 판정·알림 기준을 바로 확인할 수 있도록 상단 `?` 기준 모달(`#guideModalOverlay`)과 `내 자산` 탭 하단 접이식 기준 카드(`#jarvisGuideCard`) 추가, Chrome 모바일(390×844·375×667) 및 GitHub Actions UI Validation·Pages 배포 통과.
- **수정 내용**: 발굴 탭 `ETF 투자 판단` 보드에서 `holdingSource`의 보유종목(`holding_action`/`holding_reason`)을 최상단에 직접 연결해 신규 기준 `후보 제외`인 보유종목(`0183J0`, 보유 기준 `비중 축소`)이 누락되던 문제를 해소하고, 보유종목의 `보유 유지`·`추가 매수`를 전용 버킷(`held_keep`)으로 분리해 비보유 `보류·관찰` 칩 중복 노출을 제거.
- **검증 및 배포**: 단위테스트 `512/512 PASS`, GitHub Actions `Jarvis production UI validation`(`52869259128`) · `Investment decision regression tests`(`52869259096`) · `pages build and deployment`(`52869256947`) 전 항목 통과 → 홈 KPI와 발굴 탭 칩 수치(`보유 2`, `축소·매도 1`, `매수 검토 20`, `판단 보류 0`) 완전 일치.

### 14.6 2026-12-31 파이프라인 전면 안정화 및 2차 정밀 점검 보완 (v71)
- **반영 커밋**: `9fcf8309` (1차 파이프라인 안정화, 30파일 +670/-154), `df2f2888` (2차 점검 잔여 보완, 5파일 +33/-6).
- **핵심 변경**:
  - **엄격·원자적 JSON I/O (`json_io.py`)**: `atomic_write_json`, `sanitize_json_value`를 신설하고 주요 산출물 저장부 및 캐시 저장 4곳(`backtest.py`, `dart_smart_score.py` 2곳, `etf_discovery.py`)에 비표준 `NaN`/`Infinity` 차단(`allow_nan=False`) 적용. `data/krx_stock_master.json`(2,884건)의 비표준 `NaN` 정제 완료.
  - **KRX 공식 휴장일·KST 기준일 정합 및 포트폴리오 보강**: `portfolio_analysis.py`, `backtest.py`, `build_etf_master_list.py`, `build_stock_master_list.py`, `collect_etf_history_archive.py`(`weekdays()` 공휴일 제외 포함), `risk_monitor.py`, `risk_score.py`, `system_health.py` 등 18개 `.py` 정비.
  - **GitHub Actions 워크플로우 8종 안정화**: `backtest.yml`, `build_etf_master_list.yml`, `dart_smart_score.yml`, `etf_discovery.yml`, `investment_decisions.yml`, `issuer_document_live_check.yml`, `portfolio_analysis.yml`, `refresh_priority_etf_holdings.yml`에 push 3회 재시도·동시성·타임아웃 정합(`portfolio_analysis.yml`의 공식 API 시크릿 4종 연결 정상 확인).
  - **회귀 테스트 신설**: `tests/test_audit_fixes.py` 추가(전체 `data/**/*.json` 엄격 JSON 검증 등).
- **검증 결과**:
  - 단위테스트 `532 / 532 PASS` (`FAILURES=0, ERRORS=0, SKIPPED=0`, 기존 512 → 532).
  - 2차 정밀 점검: `json_io` 참조 14곳 오류 0건, 환경변수 미설정 클린 import 18개·`SyntaxWarning` 0건, 수정 파일 내 naive `now()`/`today()` 0건, `data/**/*.json` 43개 전수 엄격 표준 JSON 오류 0건.
  - 원격 배포·실가동 확인: `origin/main` 반영 완료(`df2f2888`), `9fcf8309` 이후 `DC 자비스 DART 스마트발굴`(run `52913830604`) `completed/success` 및 Pages 배포 정상 동작.
