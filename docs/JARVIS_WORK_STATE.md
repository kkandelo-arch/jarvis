# 자비스 작업 기록 (작업 전 필수 확인)

기록 버전: 1
마지막 갱신: 2026-12-15 (대화 123차)
코드 기준 커밋: 3ed0d52 (dc-jarvis-bot의 data 커밋은 제외)

## 0. 이 파일을 쓰는 규칙
- 사람·AI 모두 작업을 시작하기 전에 이 파일 전체를 읽는다.
- 모든 진단·수정 스크립트는 0단계에서 `기록 버전`을 읽고, 스크립트가 기대하는 버전과 다르면 중단한다.
- 새 대화를 시작하면 이 파일 내용을 먼저 붙여 넣는다.
- 상태가 바뀌는 작업을 마치면 이 파일을 고치고 `기록 버전`을 1 올린다. 바뀐 내용은 9장에 남긴다.
- 확정 사항(F)과 다른 판단을 하려면 새 근거를 제시하고, 이 파일을 먼저 고친다.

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

## 3. 공공데이터 API 메모 (활용가이드 확인)
- ETF 시세: https://apis.data.go.kr/1160100/GetSecuritiesProductInfoService_V2/getETFPriceInfo_V2
- 주식 시세: https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2
- 상장종목: https://apis.data.go.kr/1160100/GetKrxListedInfoService_V2/getItemInfo_V2
- 가이드 4.2의 예시 주소(/service/..., V2 아님)는 쓰지 않는다. 상세기능 명세의 V2 주소를 쓴다.
- ETF 필드 대응(KRX → 공공): BAS_DD→basDt, NAV→nav, INVSTASST_NETASST_TOTAMT→nPptTotAmt, IDX_IND_NM→bssIdxIdxNm. 이 밖에 srtnCd, isinCd, itmsNm, clpr, vs, fltRt, mkp, hipr, lopr, trqu, trPrc, mrktTotAmt, stLstgCnt, bssIdxClpr (증권상품 가이드 p.7~10)
- numOfRows 최대 10,000건, 초당 최대 30tps, resultType 기본값 xml(json 지정)
- beginBasDt는 "크거나 같은", endBasDt는 "작은" 데이터 → 끝 날짜는 포함되지 않는다
- 상장종목 srtnCd는 A000040 형식, 주식시세 srtnCd는 6자리 → 코드 정규화 필요. 상장종목은 우선주 정보 미제공
- 인증은 serviceKey. GitHub secret 이름은 DATA_GO_KR_SERVICE_KEY로 정함(등록 여부 미확인). 키는 채팅에 붙이지 않는다
- 오류: Unauthorized, Forbidden, API rate limit exceeded, API token quota exceeded. 일일 허용량은 마이페이지에서 확인

## 4. 코드·운영 사실 (확인된 것만, 추정은 표시)
- krx_etf_holdings.py
  - 36~50 _ensure_krx_login: 세션이 None이면 비로그인 안내 후 진행, 미인증·만료 세션이면 RuntimeError(44~47)
  - 105~107: session이 None이면 "KRX 인증 세션이 없습니다." → 비로그인 PDF 요청이 막힐 가능성(추정, 소속 함수 미확인)
  - 215: fetch_krx_etf_holdings에서 로그인 확인이 220줄 ISIN 조회보다 먼저
  - 240~245: pdf_api.fetch 예외를 "KRX PDF 조회 오류" 진단으로 기록
  - 345: source가 "KRX Data Marketplace PDF (authenticated)"로 고정
  - latest_etf_trading_dates: 로그인 확인 없음, fetch_etf_daily_trade 사용
- test_etf_holdings.py: try 없음. frame이 비었을 때만 조회실패. 워크플로는 if-no-files-found: error
- refresh_priority_etf_holdings.py: 169 fetch 호출, 172 except Exception → 종목별 실패로 기록
- daily_data_pipeline.py: 96 is_analysis_universe_ready, 278 verified_daily_target_date, 366 preflight(enabled/anonymous_attempt), 371~377 PDF 실패해도 다음 단계 진행
- 시세 이력 캐시: key etf-market-history-v2-Linux-<run_id>. 최신 main 캐시는 48213162416(12-09 11:28 KST). 그 뒤 성공한 Daily가 저장하지 않음(원인 미확인, W7)
- 기준일: 12-14 23:37 KST Daily의 target_market_date = 2026-12-11
- schedule 지연: Daily가 23:37에 실행, system_health 11:00 cron이 다음 날 02:03에 실행, 장중 리스크 모니터 0회(12-14·12-15)
- KRX_ID/PW 사용 워크플로: 10개(121차 기록, 목록은 DJ 4번에서 확정)
- 0102X0 진단: etf_isin KR70102X0002, isin_source listing_master (PR #24 반영 확인)

## 5. 작업 목록
| ID | 작업 | 기한 | 상태 |
|---|---|---|---|
| W1 | KRX 비로그인 PDF 조회(107줄 수정). test-holdings는 실패를 경고로 기록하고 결과 파일을 항상 생성(가안) | 12-24 | DJ 후 PR |
| W2 | KRX_ID/PW 사용 워크플로를 로그인 정보 없이도 동작하게 수정 | 12-24 | DJ 4번 |
| W3 | 공공데이터 어댑터 3개(ETF·주식·상장종목). 기존 KRX 함수와 같은 형태로 반환하고 기존 코드 옆에 추가 | 12-31 | DJ 1·2번 후 PR |
| W4 | 같은 basDt로 KRX와 공공데이터를 함께 받아 값 비교 | 2027-01-15 | W3 다음 |
| W5 | 공공데이터를 기본 소스로 전환하고 KRX Open API 호출 제거 | 2027-01-29 | W4 다음 |
| W6 | Daily를 14:00 KST 전후로 옮기고 정시 실행 보장 | W5 전 | D1 필요 |
| W7 | 시세 이력 캐시 미저장 원인 확인 | W3 전 | 대기 |
| W8 | 지수시세·금융투자협회통계 활용 검토 | 이전 완료 후 | 후보 |
| W9 | 0183J0·0218J0 짧은 이력 표시 | - | 요청 시 |
| W10 | docs 3곳의 manifest 설명 수정 | - | 낮음 |

## 6. 결정 대기 (여기에만 적고, 상태가 바뀔 때만 언급한다)
- D1 스케줄러: A(외부 스케줄러가 workflow_dispatch 호출) 또는 B(내 PC 작업 스케줄러). G1 기준으로 A 권장.

## 7. 다음 작업
- DJ(읽기 전용): Open API 호출 위치, 사용 필드, secret 이름, KRX_ID 워크플로 목록, cron, 기준일 함수
- KRX·공공데이터 실제 요청 없음

## 8. 반복한 오류와 금지 규칙
| ID | 차수 | 오류 |
|---|---|---|
| E1 | 119 | 로그인이 없으면 PDF 조회가 바로 멈춘다고 단정함(세션 None이면 비로그인 경로로 감) |
| E2 | 120 | 사용자가 말한 KRX API 중단을 승인 화면 만료일로 반박하고 공지 날짜를 다시 물음 |
| E3 | 121 | 이미 승인된 공공데이터 활용신청을 다시 요청함 |
| E4 | 121 | NAV 제공 여부를 웹 검색으로 판단함(가이드에 있음) |
| E5 | 121 | KRX 계정이 12-25에 파기된다고 단정함(공지상 Open API 회원은 Open API 종료 후 파기) |
| E6 | 매 차수 | 같은 결정 질문(스케줄러 등)을 반복함 |
| E7 | 118 | 결과 status 개수를 21개로 잘못 셈(실제 20개) |

- R1 사용자 진술·공지 > 첨부 문서 > 저장소 코드·출력 > 웹 검색 > 추정 순으로 근거를 쓴다.
- R2 2장의 F 항목은 다시 묻지 않는다. 바꿔야 하면 근거와 함께 이 파일을 먼저 고친다.
- R3 승인 화면이나 표시값으로 사용자 진술을 반박하지 않는다.
- R4 추정은 (추정)으로 표시하고, 확인되면 2장이나 4장으로 옮긴다.
- R5 결정 질문은 6장에만 두고, 상태가 바뀔 때만 언급한다.
- R6 KRX·공공데이터 실제 요청은 사용자 동의 후에만 보낸다.
- R7 인증키·비밀번호는 채팅에 붙이지 않는다. gh secret set으로 등록한다.
- R8 스크립트 0단계에서 기록 버전, 바뀐 파일 0개, main 최신화를 확인한다.
- R9 개수·줄 번호는 출력에서 직접 세고, 출력에 없으면 "미확인"으로 적는다.

## 9. 변경 이력
- v1 2026-12-15: 대화 119~123차까지의 내용으로 생성