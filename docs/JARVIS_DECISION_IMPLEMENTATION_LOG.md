# Jarvis 결정·실시 이력

이 문서는 Jarvis 개발 과정에서 확정한 사용자 요구·기술 결정과 실제 코드/문서 변경, 검증 결과, 미완료 사항을 시간순으로 기록한다. 구현하지 않은 작업은 실시 완료로 표시하지 않는다.

## 2026-12-02 — KRX ETF 전체 기본정보 자동 수집

### 결정 사항

- **D-20261202-01 | 자동 수집 우선:** KRX 원천 자료를 사용자가 내려받아 업로드하는 절차를 Jarvis의 정상 운영 방식으로 요구하지 않는다. Jarvis의 일일 데이터 파이프라인이 공식 원천을 직접 조회·저장·검증한다.
- **D-20261202-02 | 모집단과 일별 시세 분리:** 기존 `data/etf_master_list.json`의 1,191개는 KRX ETF 일별매매정보 응답 행 수다. 이를 전체 상장 ETF 기본정보 모집단으로 간주하지 않는다. 기존 일별 시세 파일은 시세 수집용으로 유지하고, 전체 기본정보를 별도 마스터로 관리한다.
- **D-20261202-03 | 기본정보 원천:** KRX Data Marketplace의 ETF 전종목 기본정보 BLD `dbms/MDC/STAT/standard/MDCSTAT04601`을 현행 ETF 기본정보 조회 경로로 사용한다. 결과는 DC 적격 ETF 수와 구분한다.
- **D-20261202-04 | 실패 안전성:** 자동 수집 실패 시 마지막 정상 마스터를 덮어쓰지 않는다. 전체 기본정보 조회 실패가 기존 ETF 일별 시세 수집을 막지 않도록 한다. 수집 성공 여부·수집일·종목 수를 상태로 표시한다.
- **D-20261202-05 | 상장폐지 이력 분리:** 현행 ETF 기본정보 응답만으로 과거 상장폐지 종목·상장폐지일이 확인됐다고 간주하지 않는다. 별도 KRX 원천을 확인·자동화하기 전까지 해당 이력과 전체 유니버스는 미확정으로 둔다.
- **D-20261202-06 | 검증 원칙:** 코드 구현, 자동 테스트 통과, KRX 실서버 응답 성공, 전체 모집단 대조, DC 법적 적격성 분류를 각각 별도 단계로 관리한다. 앞 단계의 완료를 뒤 단계의 완료로 확대 해석하지 않는다.

### 실시 사항

- `build_krx_etf_listing_master.py` 추가: KRX ETF 전종목 기본정보 BLD 호출, 필드 정규화, 중복 단축코드 제거, 빈 응답/필수 필드 누락 거부, 임시 파일 작성 후 원자적 교체.
- 수집 결과 파일 경로를 `data/krx_etf_listing_master.json`으로 분리하고 원천·BLD·기준 범위·종목 수·상장폐지 이력 미포함 메타데이터 기록.
- `daily_data_pipeline.py`에 일일 자동 수집 연결. 수집 실패는 경고/미수집 상태로 기록하고 기존 파일을 보존하며, 핵심 ETF 일별 시세 수집은 계속하도록 처리.
- `docs/index.html` 데이터 화면에 전체 기본정보 자동 수집 상태·종목 수·수집일 표시.
- `tests/test_krx_etf_listing_master.py`, `tests/test_daily_pipeline_krx_listing.py` 추가. 파싱, 빈 응답, 스키마 누락, 중복, 메타데이터 범위, 파이프라인 소스 상태 테스트 포함.
- `.github/workflows/data_pipeline_tests.yml`에 새 테스트와 컴파일 대상 추가.
- `.github/workflows/ui-validation.yml`에 자동 수집 상태 UI 회귀검사 추가.
- `docs/DC_ETF_UNIVERSE_METHOD.md`, `data/dc_etf_universe.json`, `docs/JARVIS_DEVELOPMENT_ROADMAP.md`, PR #13 설명에 자동 수집 방식과 미검증 경계 기록.
- KRX 공개 화면 조회의 세션 선행 요구 가능성을 반영해 collector에서 공식 ETF 화면 GET으로 세션을 연 뒤 BLD POST를 호출하도록 수정. HTTP 400 `LOGOUT` 응답은 명시적 수집 실패로 처리한다.

### 검증 및 현재 상태

- BLD `MDCSTAT04601` 및 응답 필드(ISU_CD, ISU_SRT_CD, ISU_NM, LIST_DD 등)는 공개된 KRX 화면 호출 구현 사례와 대조했다.
- 세션 부트스트랩 후에도 KRX가 `HTTP 400 LOGOUT`을 반환할 수 있다는 공개 사례가 확인됐다. 따라서 단순 POST 또는 코드상 요청 구성만으로 실수집 가능성을 확정하지 않는다.
- 단위 테스트는 mock 응답 기반이며 실제 KRX 서버 접근성·운영 응답을 증명하지 않는다.
- 최신 변경 커밋의 GitHub Actions 실행/상태는 아직 확인되지 않았다. CI 통과로 보고하지 않는다.
- 현재 KRX 전체 기본정보 실제 응답·전체 종목 수 대조·상장폐지 이력 자동 수집·종목별 DC 적격성 검증은 미완료다. `data/dc_etf_universe.json`의 `status`는 `unconfirmed`로 유지한다.
- PR #13은 Draft, 미병합 상태를 유지한다.

### 다음 실행 순서

1. GitHub Actions의 일일 파이프라인 실행 로그에서 KRX 세션 GET 및 BLD POST 결과를 확인한다. 필요하면 workflow_dispatch로 별도 실행한다.
2. `HTTP 400 LOGOUT`이면 무한 재시도하지 않고 KRX의 공식 인증/접근 허용 절차 및 세션·요청 파라미터를 추가 조사한다. 인증 우회나 비공식 데이터 대체를 하지 않는다.
3. 성공 응답의 실제 필드·종목 수·단축코드/표준코드 중복·기존 1,191개 일별 목록과의 차이를 검증한다.
4. 상장폐지 이력에 사용할 KRX ETF 전용 공식 조회 원천과 파라미터를 검증하고 자동 수집을 별도 구현한다.
5. 공식 전체 모집단과 상장폐지 상태가 검증된 뒤 상품별 공식 문서로 DC 적격성을 분류한다.

### 근거 자료

- KRX Data Marketplace ETF 전종목 기본정보: https://data.krx.co.kr/?scrnId=02080511
- KRX BLD 호출 및 ETF 필드 예시: https://github.com/finterstellar/finterstellar/blob/main/krx.py
- KRX 웹 BLD·세션·CSV/JSON 호출 사례 및 LOGOUT 이슈 참고: https://github.com/jsu0107-sudo/ETF-Finder
- KRX Open API 공식 서비스 목록(ETF 일별매매정보 제공 범위): https://openapi.krx.co.kr/contents/OPP/INFO/service/OPPINFO004.cmd

---

## 이후 기록 형식

각 후속 작업은 다음 항목으로 추가한다.

- 날짜 및 결정/실시 ID
- 사용자 확정 요구 또는 기술 결정
- 변경 파일과 구체적인 변경 내용
- 테스트 종류 및 실행 결과
- 실제 원천/기기/운영 환경 검증 여부
- 남은 작업·차단 사유·다음 순서


## 2026-12-02 — ETF Finder 독립 현행목록 교차수집

### 결정 사항

- **D-20261202-07 | 독립 원천 대조:** `MDCSTAT04601` 단일 응답만으로 모집단의 완전성을 단정하지 않는다. KRX ETF 전용 Finder의 현행목록을 별도로 수집해 단축코드 집합을 대조한다.
- **D-20261202-08 | 상장폐지 조회 분리:** Finder 화면에 '상장폐지종목포함' 체크박스가 있어도, 체크 상태의 실제 요청 파라미터와 응답을 확인하기 전에는 상장폐지 이력 수집을 완료로 간주하지 않는다. 현재 수집기는 기본 요청(`delListIn=''`)의 현행목록만 저장한다.

### 실시 사항

- `build_krx_etf_finder.py` 추가: BLD `dbms/comm/finder/finder_dataetfisu`를 호출하고 `block1`의 `short_code`, `full_code`, `codeName`, `dellistDd`를 정규화한다. 알파벳이 포함된 6자리 ETF 코드도 보존한다.
- `data/krx_etf_finder_current.json`에 현행 ETF Finder 결과를 별도 저장한다. 상장폐지일이 있는 행은 현행 목록에서 제외하며, 상장폐지 이력은 포함하지 않는다고 명시한다.
- `daily_data_pipeline.py`에서 기본정보와 Finder 현행목록을 각각 수집하고 코드 집합을 비교한다. 불일치 수와 샘플을 상태 파일에 기록하고 경고를 남긴다. 한 원천이 실패하면 대조 보류로 남긴다.
- 데이터 화면에 Finder 수집상태·종목 수·두 원천의 코드 대조 결과 표시.
- `tests/test_krx_etf_finder.py` 추가: 현행 목록 파싱, 알파벳 코드, 상장폐지 행 제외, 빈 응답, 중복코드 ISIN 충돌, 세션 부트스트랩, 적격성 수와의 구분 테스트.
- `tests/test_daily_pipeline_krx_listing.py`에 두 원천의 일치·불일치·빈 데이터 대조 테스트 추가.
- 데이터 파이프라인 CI와 일일 수집 workflow의 변경 경로, UI 회귀검사에 새 수집기·테스트를 연결했다.

### 검증 및 현재 상태

- KRX 공식 Finder 페이지에서 ETF 전용 Finder, '상장폐지종목포함' 옵션, 종목코드·종목명·상장폐지일 컬럼을 확인했다.
- BLD와 응답 필드 구조는 공개된 별도 구현 사례에서 확인했다. 이는 호출 구현 참고자료이며 KRX 공식 API 계약이나 운영 접근 보장은 아니다.
- **현행 Finder 목록 수집 및 두 원천 대조의 실제 KRX 실행 결과는 아직 없다.** 새 Finder 수집기 단위 테스트도 최신 workflow 실행 완료 전이므로 통과로 표시하지 않는다.
- 상장폐지 포함 옵션의 실제 파라미터 값은 미확인이다. 추정값을 넣어 운영 데이터를 저장하지 않는다.
- DC 유니버스는 계속 `unconfirmed`다.

### 다음 작업

1. 새 테스트가 포함된 GitHub Actions 결과를 확인한다.
2. 일일 파이프라인 실행 시 두 KRX 원천의 실제 응답·종목 수·차집합을 확인한다.
3. Finder의 상장폐지 포함 체크 요청값을 정확히 확인한 뒤, 상장폐지 이력 전용 자동 수집과 검증을 추가한다.


## 2026-12-02 — KRX 기준정보 수집의 API 키 의존성 제거

### 결정 사항

- **D-20261202-09 | 원천별 독립성:** KRX 웹 데이터마켓의 ETF 기본정보·ETF Finder 조회는 KRX Open API의 `KRX_OPEN_API_KEY`와 별개 원천이다. 따라서 Open API 인증키가 없거나 일별매매정보 호출이 실패해도 두 공개 기준정보 수집은 먼저 실행되어야 한다.
- **D-20261202-10 | 부분 성공 데이터 보존:** 전체 파이프라인이 일별 시세 단계에서 실패하더라도 이미 정상 수집한 KRX 기준정보 스냅샷은 저장·보존한다.

### 실시 사항

- `daily_data_pipeline.py`에서 KRX Open API 키 확인을 기준정보 수집 앞단에서 제거하고, 두 기준정보 collector 실행 뒤 ETF 일별매매정보 단계 직전에 이동했다. 파이프라인 버전을 `1.4`로 갱신했다.
- `.github/workflows/daily_data_pipeline.yml`의 파이프라인 실패 저장 목록에 `data/krx_etf_listing_master.json`, `data/krx_etf_finder_current.json`을 추가했다.
- `tests/test_daily_data_pipeline.py`에 기준정보 collector가 API 키 검사보다 먼저 실행되는지, 일별 파이프라인 실패 시에도 기준정보 파일을 저장하는지 확인하는 회귀검사를 추가했다.

### 검증

- 커밋 `6f45c5f959e80fa26fcdb2ac57f77211754be064`의 GitHub Actions 데이터 파이프라인 회귀검사 실행 `46779870098` 성공.
- 로그에서 새 Finder 테스트 5개, 기본정보 수집 테스트 6개, 파이프라인 교차검증 테스트 5개, 파이프라인 테스트 7개가 각각 `OK`로 끝난 것을 확인했다. Python 모듈 컴파일 단계도 성공했다.
- 커밋 `27d58d83ca441b1148d205619eab908ac688dff3`의 UI 검증 실행 `46779935569` 성공.
- 위 테스트는 mock 기반 자동검사다. 실제 KRX 웹 응답 및 일일 운영 수집 성공을 의미하지 않는다.

- 앱 버전 `2026-12-02-19`과 파이프라인 버전 `1.4`를 반영했다. 파이프라인 버전 변경 이후 최신 workflow 재실행은 확인 대기다.


## 2026-12-02 — ETF 상장폐지 이력 원천 구분

### 결정 사항

- **D-20261202-11 | ETF 전용 원천 사용:** 일반 종목용 KRX 상장폐지 현황 BLD `MDCSTAT23801`을 ETF 상장폐지 이력의 대체 원천으로 간주하지 않는다. 공개 참고자료에서 해당 일반 종목 상장폐지 목록은 ETF/ETN을 포함하지 않는다고 보고하고 있다. ETF Finder의 전용 '상장폐지종목포함' 옵션을 기준으로 실제 요청·응답을 검증한다.

### 조사 결과

- KRX ETF Finder 공식 화면에서 ETF 시장구분, '상장폐지종목포함' 선택란, 종목코드·종목명·상장폐지일 열을 확인했다.
- 현재 자동 수집기는 Finder 기본 요청(`delListIn=''`)의 현행목록만 사용한다. 상장폐지 포함 체크의 실제 요청값을 확인하기 전까지 과거 이력을 수집했다고 표시하지 않는다.
- 일반 상장폐지 BLD를 무리하게 ETF 데이터에 적용하지 않기로 했다. 이 결정은 ETF 누락·오분류를 방지하기 위한 보수적 처리다.

### 다음 작업

1. ETF Finder 체크박스의 실제 form value와 요청 payload를 확인한다.
2. 해당 값으로 조회했을 때 응답에 `dellistDd`가 채워진 과거 ETF가 포함되는지 실서버에서 확인한다.
3. 종목코드·ISIN·상장일·상장폐지일을 보존하고, 현재 상장목록과 별도 history 파일로 저장한다.
4. 실제 행 수·기간 커버리지·중복/코드 재사용을 검증한 뒤에만 이력을 완전한 것으로 표시한다.

근거:
- KRX ETF Finder: https://data.krx.co.kr/comm/finder/finder_dataetfisu.jsp
- ETF/ETN 상장폐지 데이터 범위 관련 참고: https://wikidocs.net/231139


### CI 정정 이력 — 2026-12-02

- 데이터 화면에서 교차대조 상세를 표시하도록 보완하는 과정에서 `masterCrosscheck` 상수 중복 선언이 발생했고, UI workflow run `46780306717`이 JavaScript 구문검사에서 실패했다.
- 중복 선언을 `masterCrosscheck` 데이터 객체와 `masterCrosscheckStatus` 상태값으로 분리해 수정했다.
- 수정 커밋 `d0fee08c6626950dfc41a1655a5b0010de8d6151`에서 다음 5개 workflow가 모두 성공했다.
  - UI validation: `46780336564`
  - Data pipeline regression: `46780336461`
  - Investment decision regression: `46780336432`
  - Risk score regression: `46780336498`
  - Company signal regression: `46780336487`
- 따라서 이전 실패는 수정 완료다. 다만 이 결과는 코드·mock 회귀검사이며 KRX 실서버 응답을 확인한 결과가 아니다.

- UI validation 회귀검사에 Finder 마지막 수집일 표시, 두 원천 차이 상세표시, 앱 버전 `2026-12-02-19` 확인을 추가했다. 커밋 `0ff8dca`의 UI workflow 재실행은 대기 중이다.
