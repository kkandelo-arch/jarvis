# 자비스 작업 기록 (작업 전 필수 확인)

기록 버전: 4
마지막 갱신: 2026-12-15 (대화 126차)
코드 기준 커밋: f0db9f7 + 126차 PR(.gitignore) (dc-jarvis-bot의 data 커밋은 제외)

## 0. 이 파일을 쓰는 규칙
- 사람·AI 모두 작업을 시작하기 전에 이 파일 전체를 읽는다.
- 모든 진단·수정 스크립트는 0단계에서 `기록 버전`을 읽고, 스크립트가 기대하는 버전과 다르면 중단한다.
- 새 대화를 시작하면 이 파일 내용을 먼저 붙여 넣는다.
- 상태가 바뀌는 작업을 마치면 이 파일을 고치고 `기록 버전`을 1 올린다. 바뀐 내용은 9장에 남긴다.
- 확정 사항(F)과 다른 판단을 하려면 새 근거를 제시하고, 이 파일을 먼저 고친다.
- 사용자에게 무언가를 요청하기 전에 이 파일, 저장소, secret 목록, 출력으로 이미 끝난 일인지 먼저 확인한다.
- 새 코드·새 작업을 계획하기 전에 같은 기능이 저장소에 이미 있는지 git grep으로 먼저 확인한다.
- 코드 동작에 대한 판단은 상수·함수 본문을 출력으로 확인한 뒤에만 적는다. 확인 전이면 (추정)으로 적는다.

## 1. 목표
- G1: 지속적이고 안정적인 자동수집과 데이터 신선도. 모든 판단의 기준이다. (사용자 지시, 12-15)

## 2. 확정 사항 (다시 묻지 않는다)
| ID | 내용 | 근거 |
|---|---|---|
| F1 | KRX 데이터 상품 구매 이력 없음 | 사용자 확인 12-15 |
| F2 | KRX Data Marketplace 공지(2026-12-25 시행): 통계 화면은 회원가입·로그인 없이 이용. 회원 대상은 데이터 상품 구매 고객. 구매 이력 없는 회원 정보는 12-25 일괄 파기. Open API 이용 회원 정보는 Open API 서비스 종료 후 일괄 파기 | 사용자가 붙여 준 공지 |
| F3 | KRX Open API는 2027-01-29까지 이용 가능. 12-25부터 인증키 신규 발급·기간 연장 중단. 승인 화면의 사용기간(2027/12/08 등)은 판단 근거로 쓰지 않는다 | 공지, image.png |
| F4 | 대체 소스는 공공데이터포털. 활용 승인 5종 완료: 금융위원회_증권상품시세정보, 주식시세정보, KRX상장종목정보, 지수시세정보, 금융투자협회종합통계정보 | 사용자 확인, 활용가이드 5종 |
| F5 | 공공데이터 갱신: 일 1회, 연계받은 영업일 하루 뒤 오후 1시 이후 업데이트. 금요일 데이터는 차주 월요일(월요일 공휴일이면 다음 영업일) | 각 가이드 0.2 (예: KRX상장종목 p.3) |
| F6 | 공공데이터 5종에는 ETF 구성종목(PDF) API가 없다. 증권상품시세는 ETF·ETN·ELW 시세뿐 | 증권상품 가이드 p.5 |
| F7 | PR #21~#25 완료. 시스템 자가검증 사본 삭제(PR #25)까지 반영 | DF 출력 |
| F8 | data/etf_market_history_manifest.json이 11-30에 멈춘 것은 문제가 아니다(사전수집 전용, 대시보드 미사용). docs 3곳 설명만 W10에서 고친다 | DG 4번 |
| F9 | GitHub secret 등록됨: DATA_GO_KR_SERVICE_KEY(2026-12-14 12:02 KST), KRX_OPEN_API_KEY(11-30), KRX_ID·KRX_PW(08-03), DART_API_KEY, FRED_API_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT. 공공데이터 키 등록을 다시 요청하지 않는다 | DJ 3번 gh secret list |
| F10 | 작업 기록 장치: PR #26(v1, main 87de70c), PR #27(v2, main 1128468), PR #28(v3, main f0db9f7), v4는 W7 수정과 같은 PR(126차) | DK·DL·DM 출력 |
| F11 | krx_openapi.py에 공공데이터포털 대체 경로가 이미 있다(becc2d7, PR #20, 12-14). KRX가 실패하면(또는 MARKET_DATA_SOURCE=portal) data.go.kr 응답을 KRX 필드 이름으로 바꿔 같은 형태로 반환. 함수: _market_data_source(241), _portal_key(246), _require_date(250), _use_krx_first(257), _can_fall_back(264), _warn_fallback(268), _portal_get(272), _fetch_portal_items(286), fetch_etf_daily_trade(320), _fetch_krx_records(341). 대응표 221~237. 포털 주소 상수는 ETF(215)·주식시세(216) 두 개뿐이고 상장종목(getItemInfo_V2) 상수는 없다. 페이지: 10,000건 × 최대 5페이지, resultCode 검사, 빈 응답은 캐시하지 않고 빈 목록 반환. MARKET_DATA_SOURCE를 지정한 워크플로는 없다 → 모두 auto(KRX 키가 있으면 KRX 먼저). DATA_GO_KR_SERVICE_KEY 전달 워크플로 7개: build_etf_master_list, build_stock_master_list, daily_data_pipeline, etf_discovery, krx_etf_single_date_diagnostic, refresh_priority_etf_holdings, test_etf_holdings | DL 4번, DM 4번 |
| F12 | krx_etf_holdings.py 107줄은 _install_pdf_response_diagnostics(95) 안의 read_with_diagnostics(97)에 있다. get_session()(pykrx.website.comm.webio)이 None이면 PDF POST 전에 RuntimeError. 비로그인 세션 함수는 이미 있다: krx_web_session.create_krx_session_or_anonymous(88~111) — 로그인을 한 번 시도하고 실패하면 쿠키를 지운 익명 세션 반환, jarvis_krx_mode=authenticated|anonymous, LOGOUT 응답은 호출부에서 실패로 처리. build_krx_etf_listing_master.py 87줄이 이미 사용 중. PDF 응답 처리(113~134)는 이용제한·401/403·비JSON·스키마 오류를 처리 | DL 3번, DM 3번 |
| F13 | 시세 이력 캐시 미저장 원인: daily_data_pipeline.yml 95줄 `git stash push --include-untracked`가 .gitignore에 없는 .cache/etf_market_history를 치워, 작업 끝 actions/cache 저장 단계에서 경로가 없다(Path Validation Error, run 49311194591). .cache 추적 파일 0개·미적용 확인 후 .gitignore에 .cache/ 추가(126차 PR) | DL 6번, DM 6번, DN 1번 |
| F14 | 포털 대응이 없는 KRX 기본정보 열(증권구분·주식종류·상장일·소속부·액면가·영문종목명·상장주식수)을 쓰는 곳은 build_stock_master_list.py뿐(각 1곳). collect_krx_etf_product_details.py의 상장일은 별도 KRX 웹 자료. 기초지수대비·기초지수등락률은 어디서도 쓰지 않는다 | DM 4번 |

## 3. 공공데이터 API 메모 (활용가이드 확인)
- ETF 시세: https://apis.data.go.kr/1160100/GetSecuritiesProductInfoService_V2/getETFPriceInfo_V2
- 주식 시세: https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2
- 상장종목: https://apis.data.go.kr/1160100/GetKrxListedInfoService_V2/getItemInfo_V2 (지금 코드에는 이 주소 상수가 없다)
- 가이드 4.2의 예시 주소(/service/..., V2 아님)는 쓰지 않는다. 상세기능 명세의 V2 주소를 쓴다.
- ETF 응답: basDt, srtnCd, isinCd, itmsNm, clpr, vs, fltRt, nav, mkp, hipr, lopr, trqu, trPrc, mrktTotAmt, nPptTotAmt, stLstgCnt, bssIdxIdxNm, bssIdxClpr (증권상품 가이드 p.8~9)
- 주식 응답: basDt, srtnCd, isinCd, itmsNm, mrktCtg, clpr, vs, fltRt, mkp, hipr, lopr, trqu, trPrc, lstgStCnt, mrktTotAmt (주식시세 가이드 p.9)
- 상장종목 응답: basDt, srtnCd, isinCd, mrktCtg, itmsNm, crno, corpNm 7개뿐 (KRX상장종목 가이드 p.7)
- 정정(v3 → v4): v3의 "포털로 넘어가면 상장주식수가 빈 값이 될 수 있다"는 확인 없이 쓴 판단이다(E10). 기본정보 대응표(234~236)의 isinCd·srtnCd·itmsNm·mrktCtg·lstgStCnt는 모두 주식시세 응답에 있고, 상장종목 주소 상수가 없으므로 기본정보 대체도 주식시세 주소를 쓰는 것으로 보인다(추정, DN 4번 확인)
- 기본정보 대체에서 채워지지 않는 열: LIST_DD, SECUGRP_NM, SECT_TP_NM, KIND_STKCERT_TP_NM, PARVAL, ISU_ENG_NM → 영향 범위는 build_stock_master_list.py 출력(F14). 그 출력을 읽는 곳은 DN 4번
- ISU_CD 대응 확인 필요: ETF는 srtnCd→ISU_CD, 주식 일별은 isinCd→ISU_CD. KRX 명세에서 일별매매 ISU_CD는 "종목코드"(Spec (1)(2)(6)(7)), 종목기본정보 ISU_CD는 "표준코드"(Spec, (3)(4)(5)). 주식 일별 대체 시 KRX와 다른 코드가 들어갈 수 있다(추정, DN 4번)
- numOfRows 최대 10,000건, 초당 최대 30tps, resultType 기본값 xml(json 지정)
- beginBasDt는 "크거나 같은", endBasDt는 "작은" 데이터 → 끝 날짜는 포함되지 않는다
- 상장종목 srtnCd는 A000040 형식, 주식·ETF 시세 srtnCd는 6자리 → 코드 정규화 필요. 상장종목은 우선주 정보 미제공
- 인증은 serviceKey(secret DATA_GO_KR_SERVICE_KEY, F9). 키는 채팅에 붙이지 않는다
- 오류: Unauthorized, Forbidden, API rate limit exceeded, API token quota exceeded. 일일 허용량은 마이페이지에서 확인

## 4. 코드·운영 사실 (확인된 것만, 추정은 표시)
- krx_etf_holdings.py
  - 12: from pykrx.website.comm.webio import get_session. 16: from krx_openapi import fetch_etf_daily_trade
  - 36~50 _ensure_krx_login: 세션이 None이면 비로그인 안내 후 진행, 미인증·만료 세션이면 RuntimeError(44~47)
  - 95~134: PDF 요청 함수 read_with_diagnostics. 105~107에서 세션이 None이면 RuntimeError(F12)
  - 215: fetch_krx_etf_holdings에서 로그인 확인이 220줄 ISIN 조회보다 먼저
  - 240~245: pdf_api.fetch 예외를 "KRX PDF 조회 오류" 진단으로 기록
  - 345: source가 "KRX Data Marketplace PDF (authenticated)"로 고정
- krx_web_session.py: create_krx_authenticated_session(30, KRX_ID·KRX_PW 없으면 RuntimeError), create_krx_session_or_anonymous(88~111, F12)
- build_krx_etf_listing_master.py: data.krx.co.kr MDCSTAT04601(통계 화면), 87줄 create_krx_session_or_anonymous 사용, 104줄 LOGOUT 응답 오류
- test_etf_holdings.py: try 없음. frame이 비었을 때만 조회실패. 워크플로는 if-no-files-found: error
- refresh_priority_etf_holdings.py: 169 fetch 호출, 172 except Exception → 종목별 실패로 기록
- daily_data_pipeline.py: 96 is_analysis_universe_ready, 116~128 verified_daily_target_date(수집기의 date_used=response_source_date·verified일 때만 수용), 273 KRX 키나 포털 키 중 하나 필요, 278 호출, 366 preflight, 371~377 PDF 실패해도 다음 단계 진행
- 기준일(date_used)을 고르는 함수
  - build_etf_master_list.py 55~ find_recent_trading_date: datetime.now()부터 하루씩 거슬러 LOOKBACK_CALENDAR_DAYS일, 연속 timeout 2회면 중단(휴장으로 보지 않음). 빈 응답 처리(85~)는 DN 5번
  - build_stock_master_list.py 12~35 find_recent_stock_master: 오늘부터 7일 거슬러, 필수 시장이 비거나 실패하면 다음 날짜, 오류에 "KRX_OPEN_API_KEY"가 있으면 즉시 중단
  - collect_etf_market_history.py:20, collect_etfro_holdings.py:167, constituent_market_monitor.py:300, daily_data_pipeline.py:120이 date_used를 쓴다
- 관찰: 12-14(월) 23:37 KST Daily의 target_market_date = 2026-12-11 → 그 시각에 12-14 자료를 받지 못했다(원인 미확인)
- KRX Open API 호출은 krx_openapi.py에 모여 있다: 13 BASE_ROOT(data-dbg.krx.co.kr/svc/apis), 14 etf_bydd_trd, 16~18 stk/ksq/knx_bydd_trd, 21~23 stk/ksq/knx_isu_base_info, 74·150 AUTH_KEY 헤더. 포털 대체 경로는 F11
- 그 밖의 Open API 흔적: krx_etf_single_date_diagnostic.yml:421 직접 호출. source 문자열 build_etf_master_list.py:115, build_stock_master_list.py:78, collect_etf_market_history.py:38, etf_discovery.py:967. 테스트 tests/test_krx_openapi.py, tests/test_etf_master_snapshot_scope.py:18
- KRX_ID/PW 사용 워크플로 10개: backtest, build_etf_ranking, daily_data_pipeline, dart_smart_score, krx_etf_reference_live_check, portfolio_analysis, refresh_priority_etf_holdings, risk_monitor, system_health, test_etf_holdings
- cron(KST): Daily 평일 09:30, system_health 평일 11:00, risk_monitor 평일 09:00~15:45 15분 간격, build_etf_ranking 평일 15:40, build_stock_master_list 평일 15:50, etfro_holdings 평일 17:00, backtest 월 05:00, build_dart_corp_map 매월 2일 05:00
- Daily 저장 단계(daily_data_pipeline.yml 69~116): 성공이면 data 전체, 실패면 지정 파일만 add → commit → stash -u(95) → fetch·merge -X ours·push 3회 재시도
- 시세 이력 캐시: key etf-market-history-v2-Linux-<run_id>, path .cache/etf_market_history(yml 47, etf_discovery.py 199), 보존 400일(200), 정리 _prune_market_history_cache(409). 미저장 원인은 F13
- schedule 지연: Daily가 23:37에 실행, system_health 11:00 cron이 다음 날 02:03에 실행, 장중 리스크 모니터 0회. 12-15 10:00 KST 기준 schedule 실행은 system_health 02:03 1건, Daily 미실행
- 0102X0 진단: etf_isin KR70102X0002, isin_source listing_master (PR #24 반영 확인)

## 5. 작업 목록
| ID | 작업 | 기한 | 상태 |
|---|---|---|---|
| W1 | KRX 비로그인 PDF 조회. 설계: read_with_diagnostics에서 get_session()이 None이면 create_krx_session_or_anonymous로 세션 확보, LOGOUT 응답은 실패로 기록, 345줄 source를 jarvis_krx_mode로 기록. test-holdings는 실패를 경고로 기록하고 결과 파일을 항상 생성(가안) | 12-24 | 함수 확인(F12). DN 3번(pykrx 세션 연결부) 확인 후 PR |
| W2 | 재정의: 로그인 정보 제거가 아니라, 모든 KRX 웹 요청 경로가 "로그인 실패 시 익명으로 계속"하게 한다. 대상은 DN 3번 사용처와 4장 워크플로 10개 | 12-24 | W1과 함께 |
| W3 | 기존 포털 대체 경로(F11) 검증·보완. 남은 확인: 기본정보 대체 주소(추정), 주식 일별 ISU_CD 대응, 주식 마스터 출력 소비처, KRX 키만 있고 포털 키가 없는 워크플로. 페이지 처리·키 전달 7개는 확인 완료 | 12-31 | DN 4번 |
| W4 | 같은 basDt로 KRX와 포털(MARKET_DATA_SOURCE=portal)을 함께 받아 값 비교 | 2027-01-15 | W3 다음 |
| W5 | 포털을 기본 소스로 전환, KRX Open API 호출·source 문자열·진단 워크플로·테스트 정리 | 2027-01-29 | W4 다음 |
| W6 | Daily를 14:00 KST 전후로 옮기고 정시 실행 보장. 포털 미갱신 시 기준일이 조용히 이틀 전으로 내려가지 않게 "기대 거래일과 다르면 경고" 추가. build_etf_ranking·build_stock_master_list 시각도 함께 검토 | W5 전 | D1 필요, DN 5번 |
| W7 | 시세 이력 캐시 미저장 | W3 전 | 원인 확정(F13), 126차 PR로 수정. 다음 Daily 로그에서 캐시 저장 확인되면 닫음 |
| W8 | 지수시세·금융투자협회통계 활용 검토 | 이전 완료 후 | 후보 |
| W9 | 0183J0·0218J0 짧은 이력 표시 | - | 요청 시 |
| W10 | docs 3곳의 manifest 설명 수정 | - | 낮음 |

## 6. 결정 대기 (여기에만 적고, 상태가 바뀔 때만 언급한다)
- D1 스케줄러: A(외부 스케줄러가 workflow_dispatch 호출) 또는 B(내 PC 작업 스케줄러). G1 기준으로 A 권장.

## 7. 다음 작업
- DN 3~6번 결과(읽기 전용)로 W1 PR 작성, W3 확인 항목 정리, W6 설계
- 다음 Daily 실행 로그에서 캐시 저장 확인(W7)
- KRX·공공데이터 실제 요청 없음

## 8. 반복한 오류와 금지 규칙
| ID | 차수 | 오류 |
|---|---|---|
| E1 | 119~120 | 로그인 확인 단계(36~50)와 실제 PDF 요청 단계(105~107)를 구분하지 않고 판단함. 확인 결과 105~107에서 막힌다(F12) |
| E2 | 120 | 사용자가 말한 KRX API 중단을 승인 화면 만료일로 반박하고 공지 날짜를 다시 물음 |
| E3 | 121 | 이미 승인된 공공데이터 활용신청을 다시 요청함 |
| E4 | 121 | NAV 제공 여부를 웹 검색으로 판단함(가이드에 있음) |
| E5 | 121 | KRX 계정이 12-25에 파기된다고 단정함(공지상 Open API 회원은 Open API 종료 후 파기) |
| E6 | 매 차수 | 같은 결정 질문(스케줄러 등)을 반복함 |
| E7 | 118 | 결과 status 개수를 21개로 잘못 셈(실제 20개) |
| E8 | 121·123 | 12-14에 이미 등록된 DATA_GO_KR_SERVICE_KEY 등록을 요청하고, 기록 v1에 "등록 여부 미확인"으로 적음 |
| E9 | 121~124 | krx_openapi.py에 포털 대체 경로가 이미 있는데 확인하지 않고 W3를 "어댑터 새로 작성"으로 계획함 |
| E10 | 125 | v3에 "포털로 넘어가면 상장주식수가 빈 값"이라 적음. 포털 기본정보 대체가 어느 주소를 부르는지 확인하지 않고 getItemInfo_V2로 가정함(R11·R12 위반 유형) |

- R1 사용자 진술·공지 > 첨부 문서 > 저장소 코드·출력 > 웹 검색 > 추정 순으로 근거를 쓴다.
- R2 2장의 F 항목은 다시 묻지 않는다. 바꿔야 하면 근거와 함께 이 파일을 먼저 고친다.
- R3 승인 화면이나 표시값으로 사용자 진술을 반박하지 않는다.
- R4 추정은 (추정)으로 표시하고, 확인되면 2장이나 4장으로 옮긴다.
- R5 결정 질문은 6장에만 두고, 상태가 바뀔 때만 언급한다.
- R6 KRX·공공데이터 실제 요청은 사용자 동의 후에만 보낸다.
- R7 인증키·비밀번호는 채팅에 붙이지 않는다. gh secret set으로 등록한다.
- R8 스크립트 0단계에서 기록 버전, 바뀐 파일 0개, main 최신화를 확인한다.
- R9 개수·줄 번호는 출력에서 직접 세고, 출력에 없으면 "미확인"으로 적는다.
- R10 사용자에게 작업(등록·신청·실행)을 요청하기 전에 secret 목록·저장소·이전 출력으로 이미 끝났는지 확인한다.
- R11 새 코드·새 작업을 계획하기 전에 같은 기능이 저장소에 있는지 git grep으로 먼저 확인한다. "미확인"으로 적힌 항목에 기대는 계획은 세우지 않는다.
- R12 코드가 어떻게 동작하는지(어느 주소·필드를 쓰는지)는 상수·함수 본문을 출력으로 본 뒤에만 사실로 적는다.

## 9. 변경 이력
- v1 2026-12-15: 대화 119~123차까지의 내용으로 생성
- v2 2026-12-15 (124차): DK·DJ 결과 반영. F9, F10, 응답 항목·필드 대응, Open API 위치·워크플로 10개·cron·기준일 함수, E8, R10
- v3 2026-12-15 (125차): DL 결과 반영. F11(포털 대체 경로), F12(107줄 원인), F13(캐시 미저장 직접 원인), W3 재정의, E9, R11
- v4 2026-12-15 (126차): DM·DN 1번 결과 반영. F11 보강(주소 상수 2개·auto 모드·키 전달 7개), F12 보강(익명 세션 함수 존재), F13 원인 확정과 .gitignore 수정, F14, 3장 상장주식수 판단 정정·ISU_CD 확인 항목, 4장 기준일 함수·Daily 저장 단계, W1·W2·W3·W7 갱신, E10, R12