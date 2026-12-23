# 자비스 작업 기록 (작업 전 필수 확인)

기록 버전: 50
마지막 갱신: 2026-12-23 (대화 345차). v26은 274~277차, v27은 278차, v28은 279~281차, v29는 282~287차, v30은 288~293차, v31은 294~295차, v32는 296~301차, v33은 302~304차, v34는 305~306차, v35는 307~308차, v36은 309~310차, v37은 311~314차, v38은 315차, v39는 316~318차, v40은 319차, v41은 320차, v42는 321차, v43은 322차, v44는 323~326차, v45는 327차, v46은 328~329차, v47은 330차, v48은 331차, v49는 332~335차, v50은 337~345차에 갱신
코드 기준 커밋: c77ab3e (PR #57, W14a). dc-jarvis-bot의 data 커밋은 제외

## 0. 이 파일을 쓰는 규칙
- 사람·AI 모두 작업을 시작하기 전에 이 파일 전체를 읽는다.
- 모든 진단·수정 스크립트는 0단계에서 `기록 버전`을 읽고, 스크립트가 기대하는 버전과 다르면 중단한다.
- 새 대화를 시작하면 이 파일 내용을 먼저 붙여 넣는다.
- 상태가 바뀌는 작업을 마치면 이 파일을 고치고 `기록 버전`을 1 올린다. 바뀐 내용은 9장에 남긴다.
- 확정 사항(F)과 다른 판단을 하려면 새 근거를 제시하고, 이 파일을 먼저 고친다.
- 사용자에게 무언가를 요청하기 전에 이 파일, 저장소, secret 목록, 출력으로 이미 끝난 일인지 먼저 확인한다.
- 새 코드·새 작업을 계획하기 전에 같은 기능이 저장소에 이미 있는지 git grep으로 먼저 확인한다.
- 코드 동작에 대한 판단은 상수·함수 본문을 출력으로 확인한 뒤에만 적는다. 확인 전이면 (추정)으로 적는다.
- 다음 작업은 이 파일의 '이어서 할 작업' 장에서 시작한다. 작업을 마치면 그 장과 `기록 버전`을 함께 고친다.
- 질문에 답하기 전에 2장(F)에 이미 있는 내용인지 먼저 찾는다. 있으면 '이미 있다'를 먼저 말하고 남은 빈틈만 따로 적는다. (R13)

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
| F10 | 작업 기록 장치: PR #26(v1, main 87de70c), PR #27(v2, main 1128468), PR #28(v3, main f0db9f7), v4는 W7 수정과 같은 PR(126차), PR #29(v4, main 582f331), PR #30(v5, main 9a2aa7f), 130차 PR(v6, W1·W3, 브랜치 fix/w1-w3-fallback-v6, 번호는 v7에서 기입) / PR #65(feat/w11-kospi-rerun-v38 → 0b465b0): W11 B' 코드 + 기록 v38, PR #66(v39, main 0ae2d5f), PR #67(v40, main 03a838b), PR #68(v41, main 1a93c59), PR #69(v42, main 138cf12), PR #70(v43, main 0d9c004), PR #71(v44, main 4910cf4), PR #74(v47, main 9eaa1dc), 331차 PR(v48, W14-1b 수집 코드·워크플로·시험) | DK·DL·DM 출력 / PR #31(fix/w1-w3-fallback-v6 → 2219b4b, 검사 6개 통과): W1·W3(a)(b), CI 테스트 실행 4개 추가 / PR #32(docs/work-state-v7 → 0f12f7c): 기록 v7 / PR #33(docs/work-state-v8 → 8091010): 기록 v8 / PR #34(fix/w8-zero-rows-retry-v9 → 9ab0b67): W8 코드 + 기록 v9 / PR #35(docs/work-state-v10 → d820caa): 기록 v10 / PR #36(docs/work-state-v11 → af7c29c): 기록 v11 / PR #37(docs/work-state-v12 → 52250a3): 기록 v12 / PR #38(docs/work-state-v13 → 3df05e6): 기록 v13 / PR #39(docs/work-state-v14 → bec5ec5): 기록 v14 / PR #40(docs/work-state-v15 → de2ceb7): 기록 v15 / PR #41(docs/work-state-v16 → 23fc821): 기록 v16 / PR #42(docs/work-state-v17 → 78b6470): 기록 v17 / PR #43(docs/work-state-v18 → 7ce926b): 기록 v18 / PR #44(docs/work-state-v19 → 442a7aa): 기록 v19 / PR #45(docs/work-state-v20 → 801e06a): 기록 v20 / PR #46(→ 9e49fe1): D1-1 + 기록 v21 / PR #47(→ 2eb9b23): D1-1a + 기록 v22 / PR #48(→ b0e0ffd): D1-3 + 기록 v23 / PR #51(feat/w9-freshness-d5 → 0e18afe): W9·D4·D5 + 기록 v26 / PR #52(fix/w12-daily-main-only → 09587e1): W12 / PR #53(fix/w13-risk-score-closed-rows → e4001ba): W13 + 기록 v28 / PR #54(docs/work-state-v29 → a116ec9): 기록 v29 / PR #55(fix/w14-push-main-only → e257503): W14 / PR #56(docs/work-state-v30 → fbb1651): 기록 v30 / PR #57(fix/w14a-krx-reference-trigger → c77ab3e): W14a / PR #58(docs/work-state-v31 → a2fd13e): 기록 v31 / PR #59(docs/work-state-v32 → 4f70e21): 기록 v32, PR #60(v33·D1-3 tick 자체 반복, main bdb0dcc) / PR #61(→ fe63fe8): D1-2b 코드 + 기록 v34 / PR #62(feat/d1-2b-session-display → dbc6682): D1-2b 대시보드 표시 + 기록 v35 / PR #63(→ 409789f): W10-1 사전 등록 문서 + 기록 v36 / PR #64(docs/work-state-v37 → 7879d05): 기록 v37 / PR #72(feat/w12a-holding-alerts → 99bed1a), PR #73(v46, main 8176866): W12-a 보유 알림 코드 + 기록 v45 / PR #75(feat/w14-1b-history-archive → b6b2108): W14-1b ETF 과거 일별 자료 수집 코드·워크플로·시험 + 기록 v48 |
| F11 | krx_openapi.py에 공공데이터포털 대체 경로가 이미 있다(becc2d7, PR #20, 12-14). KRX가 실패하면(또는 MARKET_DATA_SOURCE=portal) data.go.kr 응답을 KRX 필드 이름으로 바꿔 같은 형태로 반환. 함수: _market_data_source(241), _portal_key(246), _require_date(250), _use_krx_first(257), _can_fall_back(264), _warn_fallback(268), _portal_get(272), _fetch_portal_items(286), fetch_etf_daily_trade(320), _fetch_krx_records(341). 대응표 221~237. 포털 주소 상수는 ETF(215)·주식시세(216) 두 개뿐이고 상장종목(getItemInfo_V2) 상수는 없다. 페이지: 10,000건 × 최대 5페이지, resultCode 검사, 빈 응답은 캐시하지 않고 빈 목록 반환. MARKET_DATA_SOURCE를 지정한 워크플로는 없다 → 모두 auto(KRX 키가 있으면 KRX 먼저). DATA_GO_KR_SERVICE_KEY 전달 워크플로 7개: build_etf_master_list, build_stock_master_list, daily_data_pipeline, etf_discovery, krx_etf_single_date_diagnostic, refresh_priority_etf_holdings, test_etf_holdings | DL 4번, DM 4번 |
| F12 | krx_etf_holdings.py 107줄은 _install_pdf_response_diagnostics(95) 안의 read_with_diagnostics(97)에 있다. get_session()(pykrx.website.comm.webio)이 None이면 PDF POST 전에 RuntimeError. 비로그인 세션 함수는 이미 있다: krx_web_session.create_krx_session_or_anonymous(88~111) — 로그인을 한 번 시도하고 실패하면 쿠키를 지운 익명 세션 반환, jarvis_krx_mode=authenticated|anonymous, LOGOUT 응답은 호출부에서 실패로 처리. build_krx_etf_listing_master.py 87줄이 이미 사용 중. PDF 응답 처리(113~134)는 이용제한·401/403·비JSON·스키마 오류를 처리 | DL 3번, DM 3번 |
| F13 | 시세 이력 캐시 미저장 원인: daily_data_pipeline.yml 95줄 `git stash push --include-untracked`가 .gitignore에 없는 .cache/etf_market_history를 치워, 작업 끝 actions/cache 저장 단계에서 경로가 없다(Path Validation Error, run 49311194591). .cache 추적 파일 0개·미적용 확인 후 .gitignore에 .cache/ 추가(126차 PR) | DL 6번, DM 6번, DN 1번 |
| F14 | 포털 대응이 없는 KRX 기본정보 열(증권구분·주식종류·상장일·소속부·액면가·영문종목명·상장주식수)을 쓰는 곳은 build_stock_master_list.py뿐(각 1곳). collect_krx_etf_product_details.py의 상장일은 별도 KRX 웹 자료. 기초지수대비·기초지수등락률은 어디서도 쓰지 않는다 | DM 4번 |
| F15 | 자동 전환 동작 확정(DO 3번, 네트워크 차단 시뮬레이션). KRX가 예외를 내면 ETF 일별·주식 일별·주식 기본정보 모두 포털로 전환(A·F·G). 포털 키만 있거나 MARKET_DATA_SOURCE=portal이면 KRX를 건너뜀(D·E). 포털 키가 없으면 전환하지 않고 예외(C). KRX가 예외 없이 빈 결과를 주면 전환하지 않고 0건(B·H). 전환 조건 _can_fall_back(264~265) = auto 모드 + 포털 키 있음. HTTP 오류는 raise_for_status(77·153)로 예외가 되어 전환됨. 빈 본문은 빈 목록(157~158), ETF 휴장일은 빈 DataFrame(56)을 돌려줘 전환되지 않음 | DO 1·3번 |
| F16 | daily_data_pipeline.py의 KRX 웹 로그인(50~52)은 49~61줄 try 안에 있다. 실패하면 KRX_ID·KRX_PW를 지우고 비로그인으로 계속한다 | DO 4번 |
| F17 | data/krx_stock_master.json을 읽는 곳은 constituent_market_monitor.py 한 곳이고 isin만 쓴다(105·231). 포털 전환 때 비는 6개 열(영문명·소속부·증권구분·주식종류·상장일·액면가)은 영향이 없다. 같은 파일은 주식 일별 시세를 ISIN 인덱스로 읽어서(123~129) 포털의 isinCd 대응과 맞는다 | DO 5번 |
| F18 | tests/test_krx_openapi.py의 테스트 5개는 KRX 경로만 다룬다. 포털 전환 테스트는 없다 | DO 2번 |
| F19 | v6(130차) W3(a): KRX가 예외 없이 0건을 주고 _can_fall_back()이 참이면 포털을 한 번 더 시도한다(fetch_etf_daily_trade, _fetch_krx_records). 휴장일에는 포털도 0건이라 결과는 같고 포털 호출만 1회 는다(335차 정정: KRX는 평일 휴장일에도 거래대금 0인 전종목 행을 주므로 이 경로는 휴장일에 타지 않음, F101). 포털 키가 없으면 KRX 0건을 그대로 돌려준다. F15의 B·H 빈틈 해소 | DQ, tests/test_krx_portal_fallback.py(11개) |
| F20 | v6(130차) W1: krx_etf_holdings.py read_with_diagnostics는 get_session()이 None이면 프로세스당 1개인 익명 requests.Session(_anonymous_pdf_session)으로 DEFAULT_HEADERS+pdf_api.headers, timeout 15초로 POST한다. 로그인 세션이 있으면 기존 방식. 실제 KRX 비로그인 응답은 아직 검증 안 됨(12-25 이후 첫 수집에서 확인) | DQ, tests/test_krx_pdf_anonymous.py(3개) |
| F21 | v6 이전에는 _ensure_krx_login(36~43)이 세션 없음 → '비로그인으로 PDF를 조회' 안내와 None 반환, read_with_diagnostics(105~107)는 같은 상황에서 RuntimeError였다. F20으로 맞췄다 | DP 4번 |
| F22 | W7 해결: 582f331 이후 첫 Daily(run 49448601185, 12-15 11:39 push, 2219b4b, success)에서 `Cache restored from key: etf-market-history-v2-Linux-48213162416` → `Cache saved with key: etf-market-history-v2-Linux-49448601185`. W7을 닫는다 |
| F23 | W3(a) 실제 동작(같은 run): `KRX returned no rows for 20261215` → 포털 시도 경고 4줄 → 기준일 20261214(월), ETF 1195개. 정상 동작이지만 0건도 `실패 → 공공데이터포털로 대체` 문구로 찍힌다(W6에서 정리) |
| F24 | 이미 있는 거래일·신선도 기능(위치만 확인, 본문은 132차 DS 3번): system_health.py KST(31), expected_trading_day_for(78, publish_hour=PUBLISH_HOUR_KST), get_latest_trading_day(93, pykrx get_previous_business_days), get_previous_trading_day(118), evaluate_market_freshness(179), evaluate_freshness(192), build_krx_market_checks(248). 점검 대상에 data/etf_master_list.json date_used(20, 208~209). daily_data_pipeline.py 317·408이 health_expected_trading_day를 status에 기록. 테스트 test_system_health_holidays.py·test_system_health_freshness.py |
| F25 | 기준일 함수 시간대·주말: find_recent_trading_date(build_etf_master_list.py:64)·find_recent_stock_master(build_stock_master_list.py:14)는 시간대 없는 datetime.now()이고 주말도 조회한다. latest_etf_trading_dates(krx_etf_holdings.py:68~72)는 Asia/Seoul이고 주말을 건너뛴다(기본 14일) |
| F26 | run 49448601185 로그 02:41:00Z에 Traceback 줄이 있다. job·단계는 모두 success. 내용은 132차 DS 2번 출력으로 확인해 v8에 적는다 |
| F27 | F26 해석(133차): run 49448601185의 Traceback은 '보유·매수검토 ETF 구성자료 갱신' 단계에서 났다. refresh_priority_etf_holdings.py:156 → latest_etf_trading_dates(krx_etf_holdings.py:74) → fetch_etf_daily_trade(20261215) → KRX 0건 → W3(a) 포털 시도 → _portal_get(krx_openapi.py:277) ConnectionError → RuntimeError가 호출 쪽으로 전파 → 스크립트 비정상 종료. Daily는 "KRX PDF refresh failed; Daily continues"로 계속되어 job은 success. W3(a) 전 Daily(run 49311194591)는 Traceback 0곳 → W3(a)가 만든 회귀이고 이 run의 PDF 구성자료 갱신은 실패했다. ConnectionError 원인은 미확인(같은 run의 앞선 포털 시도 3번은 예외 없음). 로그인은 성공해 W1 경로는 쓰이지 않았다. F23의 '정상 동작'은 ETF 기준일 단계에 한정된다 |
| F28 | W3(a) 주식 경로(run 49450418929, 12-15 11:52 schedule, success): sto/stk_isu_base_info KRX 0건(20261215) → 포털 시도 → "data.go.kr API error for GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2: None None" → 호출 쪽이 '조회 실패'로 처리하고 20261214로 진행, 주식 마스터 2879개 저장. 'None None' 원인은 미확인 |
| F29 | system_health 본문: PUBLISH_HOUR_KST=11(67). expected_trading_day_for(78~90)는 세션 D를 다음 세션 11시(KST)부터 공개로 본다. 거래일은 pykrx get_previous_business_days(30일), 실패 시 평일 달력(CALENDAR_FALLBACK). evaluate_market_freshness(179)는 시장 기준일 >= 기대 거래일이면 '정상'. evaluate_freshness(192~200)는 '정상(직전 거래일 기준, 오늘 장마감 전)'도 돌려준다. Daily는 이미 system_health.py를 CHECK_ONLY로 실행하고(313~323, 402~408) '정상'이 아닌 점검을 '최종 자가검증에서 최신성 미충족' 경고로 status에 넣는다 |
| F30 | 기준일 함수는 오늘 날짜부터 조회한다(F25). 포털은 영업일 다음 날 13시 이후 갱신(F5)이므로 오전 실행에서 오늘 날짜를 포털에 물으면 0건이다. W3(a)의 이 호출은 결과를 바꾸지 못하고 '실패' 경고와 오류 위험만 더한다(run 49448601185 경고 4줄) |
| F31 | DT 2번 krx_openapi.py 본문(240~368): 0건 경로는 포털 호출을 try 밖에서 해(340~341, 367) F27 회귀가 본문으로 확인됐다. _PORTAL_CACHE는 결과가 있을 때만 저장(315~316)해 0건 날짜를 호출마다 다시 묻는다(run 49448601185의 20261215 경고 4줄은 여러 호출 쪽이 같은 날짜를 물은 것으로 추정). 'None None'은 304줄 문구로, 포털 JSON에 response.header가 없을 때 나온다(활용자가이드의 게이트웨이 오류 목록 중 무엇인지는 미확인). _portal_get(277)은 요청 예외의 종류만 남겨 ConnectionError 원인은 알 수 없다 |
| F32 | 호출 쪽(git grep 12줄): fetch_etf_daily_trade는 krx_etf_holdings.py:74, etf_discovery.py:386, build_etf_master_list.py(fetcher). fetch_stock_daily_trade는 constituent_market_monitor.py:322, fetch_stock_basic_info는 build_stock_master_list.py:18·30. latest_etf_trading_dates는 refresh_priority_etf_holdings.py:156, krx_etf_holdings.py:251. W8은 krx_openapi.py 한 곳에서 이 호출 쪽 전부를 W3(a) 이전 동작으로 돌린다 |
| F33 | system_health main(313~404): 점검 status(361)는 판정 함수 반환값 그대로다. Daily 405줄은 '!= "정상"'이면 미충족으로 세고, system_health의 any_stale(364)은 '오래됨'·'파일없음'·'확인불가'로 시작할 때만 센다 → 기준이 다르다. 364는 '확인불가', 377은 '확인 불가'로 띄어쓰기가 다르다. run 49448601185의 미충족은 data/portfolio_snapshot.json 1건(원인 미확인) |
| F34 | 12-15 13:55 schedule 'ETFro full-universe holdings refresh'(run 49466809805, success)가 처음 보였다. main e89ffcb 'Refresh ETFro full-universe holdings'는 data/만 바꿨다. 12-15에도 Daily schedule 실행은 없다(D1) |
| F35 | W8 실제 확인(Daily): PR #34 merge(9ab0b67) 뒤 push Daily run 49485778911(12-15 16:11→16:13, success)에서 Traceback 0, 0건 문구·'returned no rows' 0, KRX 예외 전환 0, 'KRX PDF refresh failed' 0, 기준일 20261214(1195개), Cache saved. 수정 전 run 49448601185는 Traceback 1곳·0건 경고 4줄이었다. 오늘 날짜 포털 생략(W8 d)은 문구를 남기지 않아 로그로는 간접 확인이다. (a)(e)는 포털 실패 때만 나타나 테스트로만 확인했다(로컬 7파일 49개, PR 검사 5개 통과). ETFro run 49466809805(merge 전)는 Traceback 0 |
| F36 | F33 정정(E18): CHECKS 5개(system_health 19~25)는 모두 date_field 또는 max_age_hours가 있어 '정상(직전 거래일 기준, …)'(199) 경로는 지금 쓰이지 않는다(134차 판독 기준). '확인불가'(182·194)는 364가, '확인 불가'(245~297, KRX 점검)는 377이 비교해 표기는 각자 맞다. 364는 Daily 재실행 조건이고 RECOVERY_EXEMPT_FILES(28, portfolio_snapshot)를 뺀다. Daily 405는 제외 없이 '!= 정상'이면 경고한다 → 실제 차이는 제외 목록이다. system_health.json(12-15 02:41Z): portfolio_snapshot 오래됨(market_data_as_of 2026-12-09), any_stale False |
| F37 | system_health 64~66 주석: KRX Open API는 D일 자료를 다음 날 아침 공개(06:49 미공개, 10:18 공개 관찰)해 PUBLISH_HOUR_KST를 11로 두었고, 출처가 data.go.kr로 바뀌면 14로 올리라고 적혀 있다. W6 남은 범위는 출처 전환 때 이 값을 올리는 일이다 |
| F38 | W9 사실(DV): portfolio_snapshot을 쓰는 코드는 portfolio_analysis.py:125 하나다. portfolio_analysis.yml은 최근 run 4건이 모두 12-01 22:03 push failure이고 그 뒤 실행이 없다. 파일 커밋은 dc-jarvis-bot 'Daily latest-market data…' 6건(12-01~12-09)이고 마지막은 cb3a566(12-09 02:28Z)이다. 내용: timestamp 12-09T02:27Z, market_data_as_of 2026-12-09, market_data_source 'KRX ETF OHLCV via pykrx'. Daily 최근 6건(12-14 12:38~12-15 16:11 KST)이 모두 portfolio_snapshot 최신성 미충족이다 → 갱신이 실제로 멈췄고 Daily 405 경고는 맞다. Daily 안 호출 방식과 멈춘 원인은 미확인(DW) |
| F39 | F36 확인: system_health 364가 RECOVERY_EXEMPT_FILES를 빼고 any_stale을 정하고, 380~381은 any_stale일 때 RECOVERY_WORKFLOW를 트리거한다(CHECK_ONLY면 트리거하지 않음). any_stale이 곧 재실행 조건이므로 135차 표에서 '364는 any_stale 기준'을 틀린 것으로 적은 부분은 보완한다(정정 핵심은 제외 목록). 377(KRX 점검)에는 제외 목록이 없다. 383~385는 재실행 때 '정상'이 아닌 모든 항목(portfolio_snapshot 포함)에 retrigger 표시를 단다 |
| F40 | W9 사실(DW): 현재 코드에서 portfolio_analysis.py를 부르는 곳은 portfolio_analysis.yml:23뿐이고 이 워크플로는 workflow_dispatch만 있다(schedule 없음). daily_data_pipeline.py에는 'portfolio'가 0줄이다. Daily yml은 git add -A -- data로 data 전체를 커밋한다. cb3a566(Daily run 48213162416, 12-09 11:26 KST, headSha 166ab2f)이 snapshot·history를 함께 커밋한 마지막이고, snapshot timestamp(02:27Z)가 그 run 로그 시각과 맞는다(그때는 Daily 안에서 실행된 것으로 추정). 12-09 16:53~23:32 Daily 4건 failure, 12-10 23:40부터 success. 현재는 snapshot을 자동 갱신하는 경로가 없다. 시세 조회는 pykrx get_etf_ohlcv_by_date(KRX_ID/PW), 24줄 datetime.now()·142줄 이력 날짜는 실행 서버(UTC) 기준 |
| F41 | W10 관찰(DW 로그): 12-09~12-15 Daily 7건의 475350 줄과 최신 run 49485778911의 조정점수 표본 9줄이 모두 '백테스트 미검증'이다. 생성 코드·판정 기준·점수 영향은 미확인(DX 3번) |
| F42 | W9 사실(DX): 166ab2f(main 조상)의 daily_data_pipeline.py:116에 _run_step("보유 ETF 최신 평가", "portfolio_analysis.py", status)가 있었다. cb3a566 다음 Daily bot 커밋 e1b4972(12-09 08:39Z)·5a8f1a9·a141020은 portfolio 파일 0개다. 호출은 12-09 02:28Z~08:39Z 사이 main에 들어온 변경으로 빠졌다. 문서 밖 pickaxe에는 12-09 이후 삭제 커밋이 없다(병합 경유 추정). 후보 7772116(12-02, 'fix: decouple core ETF data pipeline from DART and account holdings'). run 48213162416: 보유종목 2개, 0183J0 -53.36%, 0218J0 -4.14% |
| F43 | W10 사실(DX): 표시 경로는 backtest.yml → backtest.py → data/backtest_result.json(10873바이트, 마지막 12-14 08:56Z) → etf_discovery.load_backtest_confidence(500) → 라벨 '표본부족'·'검증전'이면 '백테스트 미검증'(749~752). 로드 실패와 기본값은 '검증전'(505·860). build_reason은 문구를 앞 3개만 남긴다(757, 백테스트 문구는 마지막). run 49485778911 조정점수 1051줄 중 995줄(94.7%) 미검증, 그 밖 백테스트 언급 0. investment_actions.json 커밋 152건(11-30~12-15), 키 26개, backtest 키 없음, engine_version·decision_rule_version 있음 |
| F44 | W9 사실(DY): 7772116(12-02, 부모 cdad7db)은 166ab2f의 조상이 아니고 HEAD의 조상이다. main first-parent에서 daily_data_pipeline.py의 portfolio_analysis 호출이 처음 사라진 커밋은 a7faf11(12-09 16:53 KST, PR #15 merge/pr13-code-into-main, 부모 2e6a440·ce2534a)이다. 지워진 줄은 7772116과 같고, 그 자리에 '# 계좌 보유내역·잔고·평가금액은 자비스의 수집·판정 범위에서 제외합니다.'가 들어갔다. 보유 평가 제외는 의도한 분리이며 F38의 전제(Daily가 갱신해야 함)는 틀렸다. portfolio_analysis.yml 마지막 run 46652408950(12-01 failure)은 로그 1줄이라 원인을 확인할 수 없다. data/holdings.json은 git 추적, 마지막 커밋 11-30 |
| F45 | W10 사실(DY): backtest.py(168줄)는 etf_top30.json(현재 거래대금 상위)+custom_universe.json을 대상으로 pykrx 종가 730일을 쓴다. 점수=모멘텀×0.45+52주밴드×0.25+거시 50 고정×0.30, 60점 이상이 매수신호, 이후 20일 수익>0이 승리, STEP 5·FORWARD 20(표본 겹침). 결과 29종목, 매수신호 977건 승률 68.2%. etf_discovery는 종목별 매수신호 count<15 또는 승률 없음이면 '표본부족', 65 이상 '높음', 50 이상 '보통', 그 밖 '낮음'이고 other_group은 쓰지 않는다. adjusted_score=total×CONFIDENCE_MULTIPLIER[label](없으면 0.85), '낮음'은 판단 한 단계 하향. etf_discovery.json 라벨: 검증전 1019·높음 19·표본부족 6·보통 5·낮음 2(1051행, 미검증 97.5%). backtest.yml은 매주 월 05:00 KST, 최근 5건 success. decision_rule_version 변경 커밋은 cf63a61(12-10) 하나 |
| F46 | W9 사실(DZ): a7faf11 부모 2e6a440·ce2534a. 7772116은 두 번째 부모 쪽 조상(예), 첫 번째 부모 쪽 조상 아님 → PR #15(Merge stock-first code from PR #13, merge/pr13-code-into-main, 12-09 16:53 KST)로 들어왔다(F44 추정 해소). investment_actions.json(12-15 07:13Z): source_timestamps.portfolio null, portfolio items 0·valuation_complete False·'평가 자료 부족', holding=True 0 → 12-09 가격으로 보유 판단을 내지 않는다. portfolio_snapshot.json(holdings_count 2, market_data_as_of 2026-12-09)은 system_health.py:22 점검 대상이고 :28 RECOVERY_EXEMPT라 재수집은 하지 않지만 daily_data_pipeline.py 323·407줄 '최종 자가검증에서 최신성 미충족' 경고의 원천이다. holdings.json(list 2, git 추적)은 risk_monitor.py:96, dart_smart_score.py:66·699, constituent_disclosure_monitor.py:259가 읽고 dart_smart_score·etf_discovery·refresh_priority_etf_holdings 워크플로의 paths 트리거다 |
| F47 | W10 사실(DZ): CONFIDENCE_MULTIPLIER 높음 1.10·보통 1.00·낮음 0.70·표본부족 0.85·검증전 0.85. 판단 구간 75/60/45, '낮음'은 한 단계 하향. 실제 점수 base_metrics는 momentum 0.40·band_52w 0.20·etf_flow_estimate 0.40이고 DART는 점수 밖(846줄). 백테스트 점수(모멘텀 0.45·밴드 0.25·거시 50 고정 0.30)는 수급 40%를 다루지 않는다. backtest_result: 매수신호 977건 승률 68.2%·평균 20일 4.54%, 그 밖 1032건 55.1%·2.28%, 종목별 매수−그 밖 차 28개 중 양수 20·중앙 0.99%p, 종목별 매수신호 표본 최소 0·중앙 37·최대 52·15 미만 5개. etf_top30(12-15) 30개 중 결과와 겹침 24. 고유 1046종목 라벨: 검증전 1017·높음 19·표본부족 5·보통 3·낮음 2. 매수후보 9 중 검증전 6. 조정점수 상위 20 중 검증 라벨 3 |
| F48 | EA 사실(140차 출력): (W10) etf_discovery.py:659 수급은 'NAV 수익률을 제거한 AUM 변화'로 추정, supply_raw·supply_score는 flow_amount_map·flow_score_map(826~827), 가중치 0.40(850·986), 문구 기준 ±50억(731~735). 822줄 주석 '15% 추세 가중치'는 base band_52w 0.20과 다르다. krx_openapi.py FIELD_MAP에 LIST_SHRS(상장좌수)·INVSTASST_NETASST_TOTAMT(순자산총액), 포털 매핑 stLstgCnt→LIST_SHRS·nPptTotAmt→INVSTASST_NETASST_TOTAMT(224~225)가 있으나 LIST_SHRS 사용처는 build_krx_etf_listing_master.py:77뿐. 로그 대조상 순유입에 가점으로 보임(추정, EB 확인). (W9) system_health.py:22 CHECKS·:28 RECOVERY_EXEMPT·:339~340(holdings_count 0이면 정상). daily_data_pipeline.py 318~323('정상'·'유니버스 미확정' 제외)과 405~407('정상'만 제외)이 같은 경고를 다른 기준으로 낸다. risk_monitor.py:94~106은 holdings.json을 감시 목록 최우선 편입에 쓴다. (D1) cron 8줄(정각 cron: system_health 0 2·backtest 0 20·dart 0 20 1·etfro 0 8). Daily 최근 42건(12-01 22:06~12-15 16:11 KST): push 29·schedule 8·workflow_dispatch 5. schedule 생성 지연(계산): 12-02분 21h17m, 12-04 0h46m, 12-07 8h11m, 12-08 10h33m, 12-09 11h16m(failure), 12-10 14h10m, 12-11 14h59m, 12-14 14h07m, 12-03·12-15분 없음(12-15 18시 기준). 12-15 KST 생성 schedule 4건은 모두 12-14 예정분: system_health +15h03m, ETF 랭킹 +20h00m, 주식 마스터 +20h02m, ETFro +20h55m. risk_monitor schedule run은 같은 목록에 없다 |
| F49 | EB 사실(141차 출력): (W10) calculate_fund_flow(658~675)는 net_flow_t = AUM_t − AUM_(t−1)×NAV_t/NAV_(t−1)의 20일 합을 20일 평균 AUM으로 나눈다. AUM=상장좌수×NAV이면 (상장좌수_t − 상장좌수_(t−1))×NAV_t와 같은 식이고 분배락 NAV 하락도 비율에 반영된다(계산). rank_fund_flows(678~693)는 백분위 점수, 순유입 최소 51·순유출 최대 49. etf_discovery.json 1039쌍에서 순유입(억)과 supply_score Spearman +0.939로 순유입 가점 확정. (D1) 12-02 이후 schedule 생성 지연 중앙/최대(계산): Daily 14.1/21.3h(8/10), system_health 14.6/22.1h(8/10), ETF 랭킹 15.0/20.0h(8/10), 주식 마스터 15.0/20.0h(8/10, failure 5), ETFro 15.3/20.9h(8/10, 12-07분 cancelled), backtest 5.7·12.9h(2/2). 지연은 12-03분 1~2h에서 12-14분 약 20h로 커졌고 비정각 cron(30·40·50분)도 같다. risk_monitor 예정 280회 중 생성 10회(3.6%). 워크플로 34개 모두 active. Daily concurrency daily-investment-data·cancel-in-progress false, schedule 실행 취소 0(push/cancelled 5). system_health(26·150·156·381)의 Daily 복구 dispatch run은 system_health run과 같은 분에 생성(12-03 09:08, 12-09 23:32, 12-11 01:37, 12-12 02:53). 지연된 schedule과 복구 dispatch로 Daily가 하루 두 번 돈 날이 있다(12-10 23:40·12-11 01:37) |
| F50 | EC 사실(142차 출력): 저장소 PUBLIC. Actions secret 8개(DART_API_KEY, DATA_GO_KR_SERVICE_KEY, FRED_API_KEY, KRX_ID, KRX_OPEN_API_KEY, KRX_PW, VAPID_PRIVATE_KEY, VAPID_SUBJECT)로 외부 dispatch용 PAT 없음. system_health.trigger_workflow(146~164)는 GITHUB_TOKEN(yml permissions actions: write)으로 dispatches에 ref main을 POST하고 204만 성공으로 본다. cron 워크플로는 8개(142차 지연 표에서 build_dart_corp_map 누락, E25)이고 모두 workflow_dispatch 있음, repository_dispatch 없음. concurrency는 Daily(daily-investment-data)·ETFro(etfro-holdings-refresh)만, 둘 다 cancel false. timeout은 주식 마스터·build_dart_corp_map에 없음. 생성~갱신 시간 중앙/최대(대기 포함): Daily 1.7/2.1분, ETF 랭킹 14.2/21.4, 주식 마스터 0.7/4.1, ETFro 2.0/3.0, risk_monitor 1.6/18.4(timeout 10 초과는 대기 포함으로 판단), system_health 0.8/6.9, backtest 3.4/5.1, build_dart_corp_map 4.1/185629.3(이상값). risk_monitor.yml cron "0,15,30,45 0-6 * * 1-5"(KST 평일 09:00~15:45, 하루 28회), contents: write 커밋, KRX_ID·KRX_PW 사용. daily_data_pipeline.py에 같은 거래일 성공 시 건너뛰는 처리 없음(grep). 12-15 schedule run은 141차와 같은 4건, Daily·risk_monitor의 12-15분 미생성 |
| F51 | ED 사실(143차 출력): Daily yml 69~116 커밋 단계는 always, 성공 시 data 전체·실패 시 지정 파일만 add, stash 후 fetch·merge -X ours·push 3회 재시도. 나머지 7개(backtest, build_dart_corp_map, ETF 랭킹, 주식 마스터, ETFro, risk_monitor, system_health)는 commit 뒤 git push 1회(재시도 없음). cron 워크플로 중 push 트리거는 ETFro(paths 지정)와 Daily, inputs는 ETFro·system_health만. backtest cron 0 20 * * 0(KST 월 05:00), build_dart_corp_map 0 20 1 * *(KST 매월 2일 05:00). system_health 복구 dispatch는 381줄 한 곳(any_stale 또는 FORCE_ALL, CHECK_ONLY면 안 함), 대상은 RECOVERY_WORKFLOW 하나. risk_monitor.py에 장중·요일 확인 없음(grep 1줄 from pykrx import stock). risk_monitor 최근 100건(KST 10-15~12-14) schedule 75·workflow_dispatch 24·push 1, schedule은 하루 1~3건으로 평일 43일×28회 대비 약 6%(계산). build_dart_corp_map 지연 09-02 2h29m, 10-02 3h48m, 11-02 3h26m, 12-03 19h59m. 185629.3분은 08-07 run의 updatedAt이 12-14로 바뀐 값(소요 시간 아님, E25 해소). data/ 상태 파일 후보 holdings_refresh_state·notification_state·system_health, Daily 상태는 data/daily_data_pipeline.json(_save_status 원자적 쓰기). 12-15 schedule run 4건 그대로, 12-16 없음 |
| F52 | EE 사실(144차 출력): Daily push paths는 코드·yml만(data/ 없음), branches main·feat/**. system_health.yml은 cron 0 2 * * 1-5(정각), concurrency 없음, timeout 15, FORCE_ALL 입력, 커밋은 pull --no-rebase -X ours 뒤 push 1회. system_health.py에 PUBLISH_HOUR_KST 11, MARKET_CLOSE_HOUR_KST 16, KRX_HOLIDAYS(39), expected_trading_day_for(78), get_latest_trading_day(93), trigger_workflow(146). risk_monitor.py는 모듈 수준 TODAY=datetime.now()(22), 종목별 pykrx get_etf_ohlcv_by_date 일봉(161), 알림 쿨다운 notification_state. daily_data_pipeline.json 키 20개, target_market_date 2026-12-14, status success_with_warnings(warnings 1). 출력 날짜 키: 주식 마스터 date_used 20261214, ETFro universe_as_of 20261214, ETF 랭킹 data_as_of 2026-12-15(12-15 11:55 KST 생성, 의미 미확인), system_health expected_trading_day 2026-12-14, backtest·dart_corp_map·risk_alerts는 timestamp만, notification_state 날짜 키 없음. Daily 최근 6건 중 push 5건(12-14 12:38·14:04·15:22, 12-15 11:39·16:11), 코드 기준 이후 data/·기록 밖 변경 0개라 push 출처 미확인. system_health.json timestamp(07:13:26.7Z)와 Daily completed_at(07:13:26.8Z)이 거의 같음(두 워크플로가 같은 파일을 씀, 추정). 12-15 schedule 4건 그대로, 12-16 없음 |
| F53 | EF 사실(145차 출력): (1) Daily push run 6건(12-14 12:18·12:38·14:04·15:22, 12-15 11:39·16:11)은 모두 코드 변경(PR merge 5건, feat/portal-market-data-fallback push 1건)이고 마지막은 PR #34 merge(9ab0b67, 코드 기준 커밋 자체). F52의 출처 미확인은 해소. (2) 12-16 04:41 schedule run(0b951ee) 뒤에도 data_dates etf_master·etf_discovery 2026-12-14(같은 기준일 재처리, 추정). (3) Daily 경고는 '최종 자가검증에서 최신성 미충족: data/portfolio_snapshot.json'(복구 제외 파일이라 success_with_warnings 상시). (4) Daily가 CHECK_ONLY로 system_health.py를 두 번 실행(313·402)해 system_health.json을 두 워크플로가 씀(확인). system_health.py는 모듈 수준 pykrx import, 거래일 조회에 pykrx 사용. (5) KRX_HOLIDAYS = 2026-12-25, 2026-12-31, 2027-01-01, 2027-02-08, 2027-02-09. (6) ETF 랭킹 data_as_of는 종목별 마지막 행 날짜의 최솟값(56·112). 12-14 15:40 cron이 12-15 11:40 생성, data_as_of 2026-12-15 = 장중 부분 일봉(판단). (7) risk_alerts 최근 커밋 15개 중 장중 1건(12-07 15:01, 파일 날짜 당일), 14건은 장외(직전 거래일 종가). (8) Daily 외 7개는 pull --no-rebase -X ours 뒤 push 1회, 주식 마스터·dart_corp_map timeout 없음, ETFro는 origin HEAD:main push. (9) 12-16 schedule: 시스템 자가검증 06:24, Daily 04:41, risk_monitor 03:08. 주식 마스터·ETFro 12-16분 없음 |
| F54 | EG2~EG4 결과: PR #46 검사 3개 통과 후 squash merge 9e49fe1(12-16 10:06 KST), 새 파일 3개는 저장소에 LF(i/lf). merge 직후 Daily push run은 가드가 push라 실행 판단, refresh 성공, 데이터 커밋 7df079e(10:08 KST)로 target_market_date 12-14에서 12-15(11시 전에 12-15 자료가 이미 있었음), 경고는 portfolio_snapshot 최신성(F53과 같음). 데이터 커밋 뒤에는 Pages 배포만 실행(GITHUB_TOKEN push는 다른 워크플로를 실행하지 않음). 브랜치 push로 ETFro는 돌지 않았고 브랜치에 데이터 커밋도 붙지 않음. |
| F55 | EI·EJ·EJ-r·EK 결과(155~158차): D1-1a PR #47 squash merge 2eb9b23(12-16 11:11 KST), 시험 11개 통과, 가드 미리보기 12-17 09:30 daily 실행. GitHub schedule 지연·누락 확인: 최근 schedule run 생성 시각이 cron보다 Daily 약 8~21시간, ETF 랭킹·주식 마스터·ETFro·system_health 약 13~20시간 늦고(12월 초보다 늘어남) 하루 1개, risk_monitor는 하루 28개 예정 중 1~2개만 생성되어 12-16 장중 run 0개. 그 결과 Daily는 자료 공개 전(새벽)에 도착해 이틀 전 자료, ETF 랭킹은 다음 날 장중에 도착해 가드가 건너뜀(B21, 추정). 가드가 있는 8개 워크플로 모두 workflow_dispatch 있음, system_health.trigger_workflow는 GITHUB_TOKEN으로 dispatch, 저장소 PUBLIC, 기본 토큰 권한 write. 순서는 사용자 위임(기준: 안정적인 자동 작동)으로 A'(EH 관찰, W8, D1-3, W9, D1-2, W10), cron 분 변경 포함. concurrency는 대기 run 1개만 두어 새 run이 오면 기존 대기 run을 취소(cancel-in-progress false여도), queue: max(2026-05-07)와 investment-data-pipeline 공유 그룹은 D1-2에서 검토. |
| F56 | 로컬 시험용 공공데이터포털 키: %LOCALAPPDATA%\jarvis\data_go_kr.key에 DPAPI(현재 Windows 사용자만 복호화)로 암호화 저장(12-17 KS, 길이 64, 인코딩 안 된 키, 저장소 밖). 로컬 스크립트는 이 파일에서 키를 읽고 길이가 64일 때만 호출하며, 클립보드·Read-Host로 키를 받지 않는다. 키를 다시 붙여 달라고 요청하지 않는다(파일이 없거나 길이가 다를 때만 KS로 재저장). 삭제: Remove-Item "$env:LOCALAPPDATA\jarvis\data_go_kr.key". secret DATA_GO_KR_SERVICE_KEY(F9)와 같은 값인지는 미확인 | 192·193차 KS·FG-3c 출력 |
| F57 | 지수시세 API(GetMarketIndexInfoService_V2/getStockMarketIndex_V2, F4 승인분) 로컬 호출 resultCode 00(12-17 12:59·13:09, F56 키). 코스피 clpr 12-14 5131.24, 12-15 5010.04, 12-16 5039.69(Yahoo 종가와 같음). 12-16 행은 12-17 12:59에 이미 있었다(F5의 13시 기준과 비교, 실제 공개 시각은 미확인). 연중최고 yrWRcrdHgst 9114.55(yrWRcrdHgstDt 20260622). fltRt는 .59처럼 앞의 0이 빠진 문자열. 저장소(docs 제외)에서 이 API 이름을 쓰는 파일 0개(196차 git grep) | 190·193차 FG-3·FG-3c 출력, 지수시세 가이드 p.3·p.10 |
| F58 | risk_score.score_kospi_drawdown(85~110): Yahoo ^KS11 period=2mo 종가(86~87)의 마지막 20개(90)에서 중앙값 ±20% 밖 값을 뺀(91~92) 최댓값이 고점(high20, 95), 마지막 행 종가가 현재값(96), date는 마지막 행 날짜(109). 따라서 고점은 연중최고(9114.55, F57)가 아니라 최근 20거래일 고점이다(역산 약 5518). 20거래일 안에 20% 넘게 움직이면 고점이 이상치로 빠질 수 있다(판단). 공식 종가 대조(계산): cd32af8(12-16 12:48) change_pct −2.02는 12-14 종가 기준(12-15 기준이면 +0.35), 7c4950f(12-17 11:08) +2.53은 12-15 종가 기준(12-16 기준이면 +1.93). 낙폭 as_of는 c39bb3b(12-16 04:43) 12-14, fdc11fa(12-17 08:52) 12-15로 하루 늦다. 직전 거래일 행이 장 마감 다음 날 오전까지 빠진 것과 맞다 | WR0c 2번, F57, 184·186·190차 출력·계산 |
| F59 | "유니버스 미확정"은 system_health가 내는 상태가 아니다. evaluate_discovery_freshness(185~189)는 "분석 유니버스 확인 필요"를 낸다. daily_data_pipeline.py 320과 docs/index.html 640의 제외 목록은 실제로 맞는 상태가 없었고, ui-validation.yml 130 grep이 이 문자열을 검사한다 | 250차, 252차 C40 SH·GR |
| F60 | ci/run_guard.py는 system_health.py의 KRX_HOLIDAYS 대입문을 ast로 읽는다(대입 형식 유지 필요). tests/test_run_guard.py 11개와 test_tick 8개는 investment-decision-tests.yml의 discover(-s tests -p test_*.py)로 main push마다 실행·통과(run 49981050643 12-17 714e19d, 49712786431 12-16 b0e0ffd, 둘 다 354개 OK). 필수 검사 지정 여부는 미확인 | 251차 C38 |
| F61 | system_health.py 71 docstring: 평일은 KRX_HOLIDAYS에 없으면 거래일로 본다. 목록이 끝나면(2027-02-09) 목록 밖 평일 휴장일을 거래일로 판정해 최신 데이터도 "오래됨"이 되고 any_stale(364) → 복구 워크플로 실행(380~381)으로 이어질 수 있다(추정). run_guard도 같은 목록을 쓴다 | 249·253차 |
| F62 | 신선도 판정이 두 갈래다. system_health 재실행 조건(364)과 Daily 경고는 status만 본다. data_freshness.py는 수집시각을 fetched_at·collected_at·source_checked_at에서만 찾고(9) 없으면 "확인불가(수집시각 없음)"(49~50). docs/index.html 631은 date_field가 있는 점검을 marketChecks로 잡고, 640은 freshness_status "오래됨·확인불가(수집시각 없음)·확인불가(미래 수집시각)"도 stale로 봐서 747에 "원천 데이터 확인 필요"를 띄운다. 12-18 17:00 KST system_health: etf_master_list(date_field date_used, status 정상, date_used 20261217, 쓰기 시각은 timestamp 칸 2026-12-18T00:34:27Z)·risk_score·dart_smart_scores·portfolio_snapshot이 "확인불가(수집시각 없음)", etf_discovery만 정상(fetched_at). 따라서 데이터가 최신이어도 화면 상단은 늘 "확인 필요"(D4) | 256차 C48 IXF·HJ·FM·MK |
| F63 | 12-18 Daily: 완료 09:35:38 KST, success_with_warnings, 경고는 portfolio_snapshot 1개. etf_master_list date_used 20261217(verified, 1199행). 12-18 00:00 KST 이후 data/risk_score.json 커밋은 8e60c51(09:35, Daily) 1개 | 256차 C48 DJ·MK·RL |
| F64 | main e15d131..7f293b2(12-17 22:50~12-18 17:00) 커밋 9개는 모두 데이터 자동 갱신·merge이고 W9 대상 파일 변경은 없다. W9 패치 원문 문자열 12곳이 7f293b2와 일치(C46) | 255·256차 C44·C46 |
| F65 | D4 판단 근거(258차): ① date_field 점검 4개(etf_master_list·etf_discovery·portfolio_snapshot·risk_score, system_health.py 20~23)에는 max_age_hours가 없고, data_freshness.py 53~56은 max_age_hours가 있을 때만 "오래됨"이며 수집시각이 있으면 나머지는 "정상"이다. 따라서 이 점검들의 freshness_status는 경과 시간이 아니라 수집시각 칸 유무만 나타내고, 기준일 신선도는 status(기대 거래일 비교)가 맡는다(계산). ② 점검 파일 5개 모두 timestamp가 있고 fetched_at은 etf_discovery만 있다(12-18 09:34 KST 기준). ③ tests/test_data_freshness.py 30~31·35~36은 timestamp만 있는 payload를 "확인불가(수집시각 없음)"으로 고정한다(timestamp를 수집시각으로 보지 않는 기존 설계). D4 다는 이 시험과 반대이고 날짜 점검에 경과 시간 판정을 더하지도 않는다 | 257차 C50-f CK·TK·DG, 256차 C48 FM |
| F66 | PR 검사(260~261차): data_pipeline_tests.yml의 pull_request paths에 system_health.py·daily_data_pipeline.py·data_freshness.py·tests/test_data_freshness.py·tests/test_system_health_freshness.py가 있어 W9 코드 PR에서 실행된다. PR #50(기록 파일만 변경)에서는 Jarvis production UI validation·Risk score regression tests·Investment decision regression tests가 push 3번(09:29·09:34·09:39 UTC)마다 실행되어 9 run 모두 success였고, 이 3개와 data_pipeline_tests 모두 active, 커밋 메시지 skip 지시어 0개. C54의 `no checks reported`는 원인을 확정하지 않았다(push 직후 조회로 추정). ui-validation.yml 126~130은 docs/index.html에 healthOutdated·item.fetched_at·item.data_age_hours·freshness_status·`"유니버스 미확정"].includes` 문자열이 있는지 grep한다. 필수 검사 지정 여부는 미확인 | C56-c·C58-c·C58-d 출력 |
| F67 | 12-19(토) 10:15 KST risk_score(a929b37): KOSPI·KOSDAQ as_of 2026-12-17(코스피 5153.66, +2.26%는 12-16 종가 5039.69 대비로 맞아 12-17 종가임), S&P500·나스닥·다우·yield_curve 12-18, 원달러 12-19. market_data_as_of는 risk_score.py 197줄에서 kospi_drawdown_pct.as_of로 정함(FRED 날짜 아님). 장 마감 하루 뒤에도 Yahoo ^KS11에 12-18 행이 없었던 것으로 봄(추정). 12-21 08:40 화면도 이 파일(그날 아침 risk_score 커밋 0개) | 268·270차 M52·M54 출력 |
| F68 | 자가검증 기대 거래일은 KRX Open API 공개 시각 규칙(다음 세션 PUBLISH_HOUR_KST 11시, system_health.py 78~90줄)이라 12-19(토) 10:16에 expected 12-17·previous 12-16, risk_score 12-17을 183줄(market_date >= expected)로 정상 판정. 같은 시각 tick 판단은 대상 12-18(run_guard last_closed, D1-1a·E32). 금요일 마감부터 월요일 11:00까지 약 2.5일 동안 직전 거래일 누락을 못 잡음. 364줄 '확인불가'(CHECKS용 182·194줄)와 377줄 '확인 불가'(KRX 점검용 262·278·280줄)는 각자 검사 대상 표기와 맞아 결함 아님(표기 통일은 미실시) | 271·272차 M56·M58 출력 |
| F69 | tick 2층 작동: backtest dispatch run 50690641361(12-21 07:47 KST, actor github-actions[bot], tick 판단 '가드 실행, 같은 주 아니오') → 데이터 커밋 1961720(07:51) → schedule run 50695531552(08:35, cron 17 20 * * 0보다 약 3시간 18분 늦음, actor kkandelo-arch) 가드 '건너뜀, 같은 주 예'. Daily dispatch run 50423812889(12-19 10:14, tick 판단 '대상 2026-12-18, 기준일 2026-12-17, success_with_warnings'). EH backtest 조건 충족. backtest.yml 5줄 주석(UTC 20:00 = 월요일 05:00)이 cron 분 17과 맞지 않음(미수정) | 268·269차 M52·M54 출력 |
| F70 | 273차 F1: 브랜치 feat/w9-freshness-d5 커밋 3acfd2b(기준 f5cf7e4). 바뀐 파일 5개: system_health.py, daily_data_pipeline.py, docs/index.html, .github/workflows/data_pipeline_tests.yml, tests/test_w9_freshness_rules.py. 274차 C62를 이 브랜치에서 실행해 시험 8개 파일 56건 OK(test_w9_freshness_rules는 C62 목록 밖, CI에서 실행). PR #50은 2026-12-21 08:43 KST squash merge(f5cf7e4) | 274차 C62·R1 출력 |
| F71 | 274~276차 push 거부와 복구: F1 push(3acfd2b, 12-21 09:43:49 KST)가 Daily push paths에 있는 daily_data_pipeline.py를 바꿨고 트리거 branches에 "feat/**"가 있어(daily_data_pipeline.yml 5줄) 브랜치에서 Daily run 50702770330이 실행됨. 이 run이 dc-jarvis-bot 커밋 8261742(09:45:41, data/ 18개, data/ 밖 0개)를 브랜치에 올려 R1 push(53d1a42)가 non-fast-forward로 거부됨. R3에서 53d1a42를 8261742 위로 rebase(56e11fb)하고 data/를 f5cf7e4로 되돌림(21ec111), 강제 push 없음. 브랜치 Daily 결과: status success, 경고 0개(portfolio_snapshot 경고 사라짐), health_expected 2026-12-17, risk_score 정상. 8261742의 pull_request 검사 5개는 action_required. 12-21 10:14까지 main Daily run 0개(09:37 schedule 없음, 원인 미확인) | R1·R3·R5 출력 (274~276차) |
| F72 | risk_score 장중 행: 브랜치 Daily가 12-21 09:44:39 KST에 만든 risk_score에 KOSPI as_of 2026-12-21 값 5197.85, market_data_as_of 2026-12-21, 낙폭 as_of 2026-12-21이 들어감. 09:44는 장 마감(15:30, run_guard CLOSE) 전이라 종가가 아님. Yahoo 마지막 행을 현재값·기준일로 쓰기 때문(F58). F67(12-19 실행의 직전 거래일 행 누락)과 반대 방향의 결함이며, D5는 기준일이 마지막 마감 거래일보다 늦은 경우를 잡지 못해 정상으로 판정 | R3 RS·SH 출력 (276차) |
| F73 | W9·D4·D5 merge(277차): PR #51 squash merge 0e18afe(12-21 10:38 KST, 검사 6개 통과, PR 파일 6개·data/ 0개). merge로 실행된 main Daily run 50708813956(push, success, 12-21 10:38 KST, data 커밋 d1019f5): Daily 상태 success, 경고 0개(없음), 기대 거래일 2026-12-17, risk_score market_data_as_of 2026-12-21, system_health의 risk_score 점검 2026-12-21/정상, portfolio_snapshot 경고 0 개. 11:00 전 실행이라 기대 거래일 예상값은 12-17이고, 장중 값은 F72(W13) 범위 | 277차 R6 출력, 278차 R7 DR·SM 줄 |
| F74 | W12 범위(278차): Daily(daily_data_pipeline.yml 5줄) push branches를 [main, "feat/**"]에서 [main]으로 줄인다(안 2). push 이벤트는 그 커밋의 워크플로 파일로 branches 필터를 평가하므로 이 수정 뒤 브랜치 push로는 Daily가 실행되지 않는다. 안 1(커밋 단계 main 한정)은 보류(커밋 단계 원문은 R7 YM 줄). 브랜치 ref로 workflow_dispatch를 실행하면 그 브랜치에 data가 올라갈 경로는 남는다(R32로 막음) | F71, 275차 YL 5줄, B28 |
| F75 | W12 merge 뒤 확인과 오늘 Daily 누락 판단(279~280차): PR #52 squash merge 09587e1(PR 파일 2개·data/ 0개, 검사 3개 통과). merge로 실행된 main Daily 50710283815(push, 생성 12-21 10:52 KST, success, 경고 0개, any_stale False, portfolio_snapshot 점검 0개). 같은 as_of 2026-12-21에 KOSPI가 09:44 5197.85, 10:39 5187.74, 10:52 5183.12로 바뀌어 F72 재현. 12-21 00:00~10:59 tick schedule은 22회 예정 중 4개만 생성(F55와 같은 GitHub schedule 누락)이고 Daily schedule run은 0개. 08:00~13:00 창 안 tick은 10:59 1개이며 Daily 가드 판단은 건너뜀(대상 2026-12-18, 기준일 2026-12-18, 상태 success): 12-19 10:16 KST Daily(a929b37, target 12-18)가 이미 마지막 마감 거래일을 반영함. 09:37 schedule이 생성됐어도 같은 판단이었을 것이라 새 작업은 만들지 않음. risk_score.yml은 push branches main·paths risk_score.py·workflow_dispatch만 있고 schedule 없음(최근 run 12-01). W11 12-21 08:40 관찰: 12-21 risk_score 커밋은 10:40·10:53 Daily 2개뿐이라 08:40 실행이 없어 관찰 못 함 | 279차 R8, 280차 R9 출력 |
| F76 | W13 범위(280~281차, D6 가): risk_score.py에 drop_unclosed_krx_rows·_closed_history를 두고 Yahoo history 호출을 모두 _closed_history로 바꿈. ^KS11·^KQ11만 index를 KST로 바꿔 오늘 15:40 전 행과 미래 날짜 행을 뺀다. 낙폭·종합점수·화면 코스피·코스닥 값과 등락률이 모두 마감 종가 기준이 되고 아침 화면에는 직전 거래일 종가가 나온다. 미국 지수·VIX·환율은 그대로. system_health evaluate_risk_score_freshness는 기준일이 생성 시점 마감 거래일보다 뒤이면 RISK_SCORE_INTRADAY_STATUS(장중 값(마감 거래일 뒤 기준일))를 돌려준다. 경고만 하고 any_stale 조건 밖이라 재실행하지 않는다. 15:40은 run_guard·system_health·risk_score 세 곳에 있어 시험으로 같은 값인지 확인한다. 바뀐 파일은 Daily paths 밖이라 merge로 Daily(KRX 요청)는 실행되지 않고 main의 risk_score.yml이 실행된다. 브랜치 fix/w13-risk-score-closed-rows는 Daily·risk_score.yml 모두 push branches main이라 실행되지 않는다(R32). docs/index.html 1441줄 낙폭 라벨 기본 문구 한국 당일 기준은 이 PR에서 고치지 않음 | 281차 R10, D6 사용자 결정 |
| F77 | W13 merge 뒤 확인(282~286차): 281차 R10은 D6 결정을 Read-Host로 받아 한글 입력·Ctrl+V 모두 빈 값으로 두 번 중단(E54, 쓰기 없음) → 고정값 R10b. 284차 R10은 commit 뒤 TR에서 중단: build_etf_master_list.yml(쓰기, KRX·공공데이터 키 사용) push에 branches 없이 paths(etf_brand.py·build_etf_master_list.py)만 있는데 TR이 paths를 보지 않아 실행으로 오판(E55, R33). 이 워크플로는 merge/pr13-code-into-main·feat/stock-first-signal-prioritization 브랜치 push run 이력이 있음 → W14. 285차 R10c(TR에 paths 판정)로 PR #53 squash merge e4001ba(12-21 11:59 KST): PR 파일 5개·data/ 0개, 검사 4개 통과, 브랜치 run은 pull_request 회귀 시험 4개, 브랜치 data 커밋 0개. merge 커밋 run 4개(데이터 파이프라인 회귀 시험·위험도 스코어링·투자 결정 회귀 시험·pages-build-deployment), Daily 0개. risk_score.yml 50718010867 success → bot 커밋 c3745af(12:00 KST): market_data_as_of 2026-12-18, 코스피 5150.48(-0.06%), 코스닥 746.92(0.47%), 낙폭 -6.66(W13 전 장중 -6.07, 고점 약 5518.0은 같음), 종합 44 주의. R7·R8 값과 등락률로 거꾸로 계산한 12-18 종가(코스피 약 5150.7, 코스닥 약 746.9)와 맞음. risk_score.json as_of 중 market_data_as_of보다 뒤인 항목: market_indices.usdkrw 2026-12-21 (W13은 미국 지수·VIX·환율 행을 그대로 둠, system_health는 market_data_as_of로 판정). system_health.json(65fd70e, 10:53 KST)은 W13 전 코드 결과라 새 판정은 다음 Daily에서 확인. W11 시작 조건을 12-22 오전 Daily(risk_score as_of 2026-12-21) 뒤로 바꿈 | 282~286차 R10·R10b·R10c·R11·R12 출력 |
| F78 | W14 결과(288~293차): R14에서 origin/main 워크플로 28개 중 push에 branches 필터가 없는 3개(build_etf_master_list·test_etf_holdings·probe_issuer_holdings)를 찾음. 최근 100개 run 중 main 밖 브랜치 실행: build_etf_master_list push 5회(merge/pr13-code-into-main 1회 success, feat/stock-first-signal-prioritization 4회 failure, contents write), test_etf_holdings push 4회(fix/·feat/ 브랜치, KRX PDF 조회), probe_issuer_holdings push 3회·pull_request 3회(feat/issuer-holdings-audit-gates). PR #55(e257503)로 3개 push에 branches: [main]을 넣고 test_etf_holdings·probe_issuer_holdings는 자기 yml을 paths에서 뺌. merge 뒤 대상 3개 run 0개(R15 MD, R16 TG). R15 TR에 외부 요청 열을 더해 krx_etf_reference_live_check.yml을 찾음: push branches [feat/**], push paths에 daily_data_pipeline.py·krx_web_session.py·자기 yml, pull_request(main) paths에 daily_data_pipeline.py·자기 yml, KRX_ID·PW로 KRX 조회·상품 상세 수집, contents read. 최근 100개 run 중 feat/ 브랜치 push 9회(feat/w9-freshness-d5 12-21 1회 포함), pull_request 91회(feat/stock-first-signal-prioritization 79회) → W14a | 288~292차 R13D·R13b·R14·R15·R16 출력 |
| F79 | W14a 결과(294차): krx_etf_reference_live_check.yml(KRX_ID·KRX_PW로 KRX 로그인, KIND 상품자료 증분 수집, contents read)의 push 트리거(branches feat/**, paths 9개, 자기 yml 포함)를 지우고 pull_request paths에서 자기 yml을 빼고(7개 → 6개) workflow_dispatch를 추가. 88줄 → 76줄, numstat 1 13. 삭제 전 최근 100개 run 중 feat/ 브랜치 push 9회, pull_request 91회(293차 R16 KR). PR #57 run 4개 모두 pull_request, KRX 실확인 0개. merge(c77ab3e) 뒤 run 2개(투자 결정 회귀 시험·pages-build-deployment) success, R18 시작 뒤 KRX 실확인 새 run 0개. R18부터 쓰기 스크립트 TR에 pull_request 판정(base main)을 더함. 남은 것: pull_request paths에는 지운 push paths의 krx_web_session.py·build_dc_etf_pre_screen.py가 없음(실행 범위를 늘리지 않으려고 그대로 둠). 원격에 남은 예전 브랜치에는 예전 yml이 있어 그 브랜치에 push하면 실행될 수 있음(추정, B28). 원격 브랜치는 지우지 않음 | 293차 R16, 294차 R17·R18 출력 |
| F80 | DQ1~DQ3(298~300차, origin/main 1b54c4c): ① D1-2 범위 대부분이 이미 있음. 데이터셋별 기대 기준일 판정(run_guard.py FILES 7개·d_* 함수), 오래된 것만 dispatch·최소 간격·하루 상한(tick.py POLICY, 60~66줄, 상한은 오늘 workflow_dispatch run 수), system_health 거래일 하루 1회(plan_health 69~81줄, 창 11:05~13:00), risk_monitor 마감 뒤 최종 1회(run_guard 128~133줄), ETF 랭킹 장중 건너뜀(117~125줄). 상태 파일은 run 이력으로 대신함 ② 실제 병목은 tick 실행 빈도. tick.yml cron 11,41(하루 48회 예정)인데 schedule run은 12-18~12-21 하루 4~5개. 15분마다 workflow_dispatch로 돈 12-17(47개)에는 risk_monitor 27개·system_health 2개·Daily dispatch 2개, schedule만 있던 평일 12-18·12-21에는 risk_monitor 4·2개, system_health 1·0개, ETF 랭킹 1·0개(12-21은 14:49 조회 기준) ③ 다른 워크플로 dispatch 경로는 tick.py:137과 system_health.py:423 둘뿐. system_health 경로는 상한이 없지만 system_health 실행(tick 1회·schedule 1회)에 묶임 ④ 자가검증 커밋은 하루 0~2개(timestamp 2줄 때문에 실행마다 커밋) | DQ1·DQ2·DQ3 출력 |
| F81 | DW1~DW4(301~304차): DW1이 기록 v32 merge(PR #59, 4f70e21). v32 D1-3 행의 PAT·cron-job.org 연결은 302차 사용자 지시(tick이 이미 있음)로 철회. DW2(302차)는 기록 버전 기대값 31, DW3(303차)는 B 표 칸 수 기대값 3·4(실제 5)로 중단, 둘 다 되돌림·변경 0. D1-3을 tick.yml 자체 반복으로 바꿈: run 하나가 330분 동안 15분마다 최신 코드를 받아 ci/tick.py 실행, 끝에 GITHUB_TOKEN으로 다음 tick dispatch, concurrency로 실행 1개·대기 1개, schedule 11,41 유지. tick.py·run_guard.py 변경 없음. 브랜치 미리보기 run(dry_run, loop_minutes 0) 1회 뒤 merge | DQ1~DQ3·DW1~DW4 출력(298~304차), B32 |
| F82 | DQ4(305차, origin/main aab078a, bdb0dcc 뒤 data/ 커밋만): tick 자체 반복 run 50749171117(12-21 16:12 시작)이 risk_monitor 50749233331·stock_master 50749237688·etf_ranking 50749242701·etfro 50753515622를 dispatch, 4개 모두 success(DW4 미리보기 판단과 같음). D1-2b 원문: system_health.yml 37줄은 FORCE_ALL만 넘기고 CHECK_ONLY 없음 → 오래된 데이터가 있으면 schedule·tick run마다 system_health.py 423줄이 Daily를 직접 dispatch(tick 상한 밖). build_etf_ranking.py 17~19줄 조회 종료일이 datetime.now()(runner UTC) → 장중 수동 dispatch 때 오늘 장중 값 포함. risk_monitor.py 251~260줄 출력에 장중 구분 없음. 데이터셋별 기준일 표시는 docs/index.html 653·680줄에 이미 있음. 자가검증 커밋은 run 수만큼(SJ: 12-16~18 하루 1~2개) | 305차 DQ4 출력(RN·DQ4-b·DQ4-c) |
| F83 | DW5(306차): PR #61(→ fe63fe8) merge. system_health.yml에 CHECK_ONLY 추가(force_all이 true가 아니면 확인만. system_health.py 17줄이 "true"와 비교, 423줄은 CHECK_ONLY면 dispatch 안 함 → 복구 dispatch는 tick만), build_etf_ranking.py 조회 종료일 15:40 KST 기준, risk_monitor.py market_session. tick 반복 run 50749171117 진행. DW6(307차)는 F10 확인에서 중단(E63), DW7(308차)이 docs/index.html 가격변동 경보 위에 market_session·생성 시각 표시 | 306~308차 DW5·DW6·DW7 출력 |
| F84 | DQ5(309차, 12-22 08:29 KST, origin/main dbc6682): tick 반복 run 16:12(50749171117) → 21:42(50803096476) → 03:12(50866519003, in_progress), 12-21 17:47 schedule run은 cancelled, 03:52 schedule은 pending. Daily 12-22 08:13 workflow_dispatch success(데이터 커밋 72fe60f 08:14). 그 커밋의 risk_score: market_data_as_of 2026-12-18, kospi as_of 2026-12-18(12-21 거래일 행 없음, F58과 같은 모양), sp500·nasdaq·dow·usdkrw 2026-12-21, composite 44(주의), coverage 100. W11 시작 조건(as_of 2026-12-21)은 08:14 Daily로 충족 안 됨, W11 행 v29 메모(W13으로 아침 값이 직전 거래일 종가)와 다름. Daily 가드는 ETF 기준일만 보고 risk_score는 보지 않음. index.html market_session 1줄(DW7 반영 확인) | 309차 DQ5 RN·CM·RS·IX, R9 run_guard 95~102 |
| F85 | DQ6~DQ8(311~313차, 12-22 09:33~10:00 KST): (1) 12-22 08:13 Daily의 risk_score는 KOSPI as_of 12-18(12-21 행 없음), composite 44. system_health는 '지연(마감 거래일 미반영)'으로 판정, any_stale False(406줄, 지연은 재실행 조건 아님). 화면 index.html 640줄은 '정상'으로 시작하지 않는 상태를 stale로 보고 '⚠️ 원천 데이터 확인 필요'를 띄움. Daily 상태 target 12-21이라 가드(d_daily)가 Daily를 다시 돌리지 않음. (2) risk_score.py drop_unclosed_krx_rows는 now_kst 기준 당일 미마감 행만 뺌(64·68줄, 55~63줄 미확인). 12-19 10:15 run도 12-18 행이 없었으므로 원인은 Yahoo 반영 지연(F58)으로 봄. (3) investment_decisions.classify_opportunity_action은 market_risk_score 인자를 받지만 327~355줄 본문에서 쓰지 않음. composite는 출력 market_risk_score(1012줄)로만 남고 ETF 다섯 판단을 바꾸지 않음(313차 '판단까지 다시 계산' 설명 정정). (4) Daily run 약 2분(파이프라인 단계 74초). (5) 알림 수단: send_push.py(pywebpush) send_notification을 risk_monitor.py 245·295·310줄과 etf_discovery.py 1006줄이 호출, docs/sw.js가 push 수신. 실제 발송은 미확인. (6) tick이 risk_monitor를 09:13부터 15분 간격으로 dispatch, risk_alerts market_session '장중 잠정'. system_health 11:05 확인 전용 run은 미확인. (7) etf_discovery 날짜별 캐시 .cache/etf_market_history(Actions 캐시 etf-market-history-v2 약 23 MiB, 보존 400일·조회 380일)는 KRX 일별 응답 열을 그대로 저장. 상장좌수·순자산 열 포함 여부는 미확인 | DQ6·DQ7·DQ8 출력 |
| F86 | 사용자 목적(313차): 자비스는 사용자의 실행 조작 없이 자동으로 최신 데이터를 수집·분석해 위기와 기회를 구분 판정하고, 적시에 사용자에게 명확하게 알려야 하며, 이 동작이 안정적으로 지속되어야 한다. 선택지는 이 목적과 docs/JARVIS_CORE_PURPOSE.md(ETF별 위기·기회, 다섯 가지 판단, 기준일·결측 표시)를 기준으로 고른다 | 사용자 입력 313차 |
| F87 | DW9(314차, 12-22 10:46~10:49 KST): (1) PR #64 squash merge 7879d05, 기록 v37, 검사 3개 통과. (2) risk_score.drop_unclosed_krx_rows(54~69)는 now를 KST로 바꿔 KST 날짜 기준 당일 행만 15:40 전에 뺀다. 12-22 08:13 run의 12-21 KOSPI 행 누락은 이 함수 때문이 아니며 Yahoo 반영 지연(F58)으로 판단한다. (3) etf_discovery.py 1003~1010은 top5의 매수후보마다 run마다 send_notification을 호출하고 중복 방지가 없다. B' 재실행 때 같은 알림이 반복되므로 같은 KST 날짜·같은 종목명은 1회로 막는다(315차, etf_discovery.json notification_log). (4) send_push.py는 구독 파일이 없거나 VAPID_PRIVATE_KEY·VAPID_SUBJECT가 없으면 보내지 않고 False를 돌려준다. 실제 발송 여부는 미확인. (5) tests/test_run_guard.py test_daily의 f()는 Daily 상태 파일만 준다(47~49). (6) 10:49 기준 12-22 11:00 뒤 system_health run 없음 | jarvis_dw9 출력 |
| F88 | DW10(315차, 12-22 10:58 KST 실행): (1) PR #65 squash merge 0b465b0, 기록 v38, 검사 5개 통과(dashboard-ui, data-pipeline-tests 2개, decision-tests, risk-score-tests), 로컬 test_run_guard 11개·test_tick 8개 통과. (2) merge 직후 오늘 Daily run은 08:13 dispatch 1개, system_health 오늘 run 0개, risk_score market_data_as_of 2026-12-18(timestamp 2026-12-21T23:13:52Z). (3) 사용자 확인(316차): 웹 푸시 알림은 실제로 수신되고 있다. 알림이 오는 것과 그 ETF가 제대로 분석·판단됐는지는 별개다. (4) 매수후보 알림은 etf_discovery.py가 top5 중 decision '매수후보'에 보내며 제목 종목명, 본문 별점·조정점수·사유다(1004~1008줄). 목적 문서 46줄의 데이터 기준일·반대 근거·결측 여부는 본문에 없고, 이 매수후보가 다섯 가지 판단(investment_decisions.py)과 같은 판단인지는 확인하지 않았다. risk_monitor.py 245·295·310줄도 알림을 보낸다. (5) tick.yml 루프는 회차마다 origin/main을 fetch·reset해 최신 ci/tick.py·run_guard.py로 판단한다(49~54줄). 오늘 Daily 재실행 여유는 하루 4회·간격 60분·13:00 창에서 최대 2회 안팎(추정) | 사용자 입력 316차, jarvis_dw10.txt, jarvis_dw9.txt, jarvis_dq7.txt |
| F89 | DW11(316차, 12-22 11:14 KST 실행): (1) PR #66(기록 v39, 문서 1개만 변경) 검사 중 decision-tests 실패(run 50952130409), dashboard-ui·risk-score-tests 통과. 원인 미확인이라 merge 안 함. (2) 11:13 Daily workflow_dispatch run 50951847744 성공(tick dispatch 추정). 로그의 단계 머리말은 '전체 KRX 상장 ETF 가격·NAV 이력 사전수집'까지 4개만 나오고 '시장 위험지표 수집'과 [알림] 줄이 없음. origin/main risk_score는 timestamp 2026-12-21T23:13Z·market_data_as_of 2026-12-18 그대로, etf_discovery timestamp 2026-12-21T23:14Z 그대로, notification_log 없음. 즉 Daily를 다시 실행해도 risk_score를 다시 계산하지 않아 W11 B'의 효과가 없음(생략 조건은 코드 미확인, 315차 설계 때 Daily 재실행이 risk_score 단계까지 가는지 코드로 확인하지 않았음). Daily 상태는 completed_at 2026-12-22T02:14Z, data_dates에 etf_discovery 키 없음(d_daily가 읽는 키라 다음 판단은 판단 불가로 실행될 수 있음, 추정). merge 뒤 Daily push run 없음. (3) system_health 11:13 workflow_dispatch run 50951859128 로그에 CHECK_ONLY: true. (4) 매수후보 알림은 etf_discovery get_decision(711줄) 결과로 Daily 354줄 단계에서 보내고, 다섯 가지 판단은 investment_decisions(418줄 단계, 매수 검토·분할 매수 검토·매수 대기 등)에서 나중에 만든다. 알림 판단과 화면 판단이 다른 코드임 | jarvis_dw11.txt, jarvis_dq8.txt, jarvis_dq7.txt, 사용자 입력 316차 |
| F90 | DW12(317차, 12-22 11:33 KST 실행): (1) PR #66 decision-tests 실패는 test_dc_etf_universe_policy 4개(master 1199 != 1206 2건, pre_screen 생성 12-21T23:13Z가 master 수집 12-22T02:14Z보다 앞섬, 단순화 유니버스 결과 0개)로, 문서 변경과 무관한 저장 데이터 일관성 실패. dashboard-ui·risk-score-tests 통과. (2) 11:13 Daily(workflow_dispatch)는 is_analysis_universe_ready가 거짓이라 daily_data_pipeline 306~348 분기로 사전수집 뒤 자가검증만 하고 종료(risk_score·etf_discovery·investment_decisions 생략). KIND 상품자료 연결 실패 경고, completed_steps 4개, data_dates에서 etf_discovery 빠짐, risk_score as_of 12-18·timestamp 12-21T23:13Z 그대로. 유니버스가 미준비로 판정된 원인은 미확인. (3) 그래서 W11 B'는 오늘 KOSPI를 다시 받지 못했고, 재실행이 상태 파일과 저장 데이터 일관성을 나쁘게 바꿈. data_dates에 etf_discovery가 없으면 d_daily는 판단 불가로 실행하므로 Daily 정책 횟수 안에서 다시 실행될 수 있음. (4) etf_discovery.get_decision(711~724)은 adjusted_score 75·60·45 구간과 신뢰도 낮음 한 단계 강등만으로 매수후보를 정하고 NAV 프리미엄·모멘텀·자금흐름을 보지 않음. investment_decisions 340~352는 NAV 프리미엄이 기준 이상이면 매수 대기, 점수 75 이상이고 모멘텀 0 이상·자금흐름 양수(값이 없으면 조건 통과)이면 매수 검토. 알림과 화면 판단이 다를 수 있는 구조를 원문으로 확인 | jarvis_dw12 출력 317차 |
| F91 | DW13(318차, 12-22 14:04 KST 실행): (1) PR #66 squash merge 0ae2d5f, 기록 v39, 검사 3개(dashboard-ui·decision-tests·risk-score-tests) 통과. origin/main ec2d2d2에서 test_dc_etf_universe_policy 로컬 7개 통과(12:28 Daily 뒤 저장 데이터 일관성 회복, R43 적용 불필요). (2) 12:28 Daily workflow_dispatch run 50963353131 성공: risk_score market_data_as_of 2026-12-21(composite 38, timestamp 03:29Z), etf_discovery timestamp 03:29Z, Daily 상태 success, data_dates에 etf_discovery 복구. 실행 사유(KOSPI 조건 또는 etf_discovery 키 누락)는 tick 로그 미확인. (3) is_analysis_universe_ready(114~123)는 status simplified_screen_ready·scope·account_type DC와 audit.krx_master_as_of = 기대 master 기준일을 요구. 11:13 미준비 원인은 미확정. (4) risk_score.yml은 push(risk_score.py)·workflow_dispatch만 있고 가드 단계가 없으며 결과를 git pull -X ours 뒤 push. tick POLICY와 run_guard DECIDERS에 risk_score 없음. (5) 보유 판단 이름: 매도 검토·비중 축소 검토·보유 유지·비중 확대 검토·판단보류. action_display_label이 이미 있음(매수 검토 → 신규 매수 후보). judgment_evidence에 지표별 availability_status와 규칙 조건 상태가 저장됨. investment_decisions.py는 send_push를 쓰지 않음. (6) 오늘 top5 5개는 알림 매수후보와 화면 매수 검토가 일치. 화면 매수 쪽 판단 247개(매수 검토 215, 분할 매수 검토 32), 보유 판단 0개 | DW13 출력 |
| F92 | DW14(319차, 12-22 15:04 KST 실행): (1) PR #67 squash merge 03a838b, 기록 v40, 검사 3개 통과. (2) 12:28 Daily workflow_dispatch run 50963353131은 분석 단계까지 실행되어 risk_score market_data_as_of 2026-12-21, etf_discovery 03:29Z 재계산. 12:29 KST 매수후보 알림 5개 발송(오늘 이미 알린 0개 제외: 08:13 파일에 notification_log 없음), 그 뒤 notification_log(kst_date 2026-12-22, 5개) 저장. (3) etf_discovery leading_actor 값은 'ETF 순설정 추정' 616·'ETF 순환매 추정' 419·'중립/자료부족' 14로 투자자 유형이 아님. docs/index.html 1349는 'ETF 순유입'·'ETF 순유출'일 때만 태그를 표시해 현재 값과 맞지 않음(태그 미표시). (4) 외국인·기관 순매수: constituent_market_monitor·investment_decisions는 미확보로 표시. kbsec_investor_flow.py(KB증권 Open API IVU10430 종목별 투자자 순매수 어댑터, 시험 있음)가 있으나 판단에 연결되지 않음. (5) action_display_label(investment_decisions 311~324) 표시 이름 확인, 보유 판단 0개, 매수 쪽 247개 중 핵심 지표 결측 0개. 직전 파일 65fd70e의 매수 쪽 0개라 '새로 매수 쪽' 247개. (6) 12:28 run 뒤 유니버스 krx_master_as_of 2026-12-22·1206개, pre_screen master_count 1206으로 일치. 12:28 run에는 'DC ETF 1차 적격성 검토대상 자동 분류' 단계가 있고 11:13 run에는 없음. (7) tick POLICY·run_guard FILES·DECIDERS에 risk_score 없음, risk_score.yml 오늘 run 0개 | 319차 DW14 |
| F93 | DW15(320차, 12-22 15:25 KST 실행): (1) PR #68 squash merge 1a93c59, 기록 v41, 검사 3개 통과. (2) 11:13 Daily는 tick 가드가 KOSPI 2026-12-18을 이유로 실행(오늘 2/4, W11 B' 조건 동작). 그러나 KRX KIND 상품자료 연결에서 HTTP 403, collect_krx_etf_product_details.py 종료 코드 1, 분류 단계 생략, 분석 유니버스 미준비로 조기 종료(F90 원인 확정, 403 원인 미확인). (3) 12:28 Daily는 가드 사유 '판단 불가라 실행(KeyError: etf_discovery)'(11:13 run이 data_dates에서 etf_discovery를 뺀 결과, KOSPI 조건 아님). KIND 연결 성공, 분류 1206개, risk_score 12-21 반영. (4) 08:13 run(23:14Z)과 12:28 run이 같은 매수후보 5개(TIGER 200 등)를 발송, 사용자가 두 번 받았다고 확인(320차). 08:13 run은 중복 방지(PR #65, 10:58 merge) 전이라 notification_log 없음. (5) risk_score.py는 수집 실패를 구성요소 결측으로 두고 결과를 항상 data/risk_score.json에 os.replace(256~297). (6) investment_actions 매수 쪽 247개 점수순 1위 1Q 미국AI테크플랫폼TOP10(분할 매수 검토 98), 5위 점수 94 동점 4개, 지금 알림 5개와 다름. 1위는 52주 위치·60일 대체·추세 입력 평가 불가, 충족률 80%, 가용 지표 재정규화. 보유 판단 0개 | DW15 출력 |
| F94 | DW16(321차, 12-22 15:48 KST 실행): (1) PR #69 squash merge 138cf12, 기록 v42, 검사 3개 통과. (2) 보유 판단 0개 원인: investment_decisions main 1092~1095줄이 계좌 자료를 읽지 않도록 portfolio={}, holdings=[]로 고정. data/holdings.json(2개)·portfolio_snapshot.json(12-09)은 있으나 판단에 쓰이지 않음. (3) 새 알림 미리보기(발송 안 함): 매수 쪽 247개, 정렬 기회점수→20일 수익률→티커, 10위 93점 동점 2개 모두 10위 안. 상위 10개 중 자료 없음 줄 5개, 매수 쪽 충족률 100 미만 8개 중 3개가 상위 10위 안(1·2·5위, 80%). 지금 알림 5개의 새 순위 TIGER 200 43위, KODEX 200 65위, KODEX 200타겟위클리커버드콜 164위, TIGER 미국나스닥100 187위, KODEX 미국나스닥100 206위. (4) etf_discovery 알림은 1020~1027줄 send_notification(title·body·url), 판단 단계는 Daily 418줄, VAPID는 daily_data_pipeline.yml 78~79줄에서 main일 때만 전달, investment_decisions.yml은 VAPID 없음. (5) risk_score.py collect_component는 실패 시 score None, build_risk_result는 가용 가중치 50% 미만이면 ValueError, market_data_as_of는 KOSPI 구성요소 as_of | DW16 출력 |
| F95 | DW17(322차, 12-22 16:32 KST)·DW18(324차, 17:21 조회)·DW19(325차, 17:37): (1) PR #70 squash merge 0d9c004, 기록 v43, 검사 3개 pass. DW17은 개수 몇 곳을 빈 값으로 출력(E67). 17:07 DW17 재실행은 v43 merge 뒤라 가드가 중단(정상). (2) holdings.json 2개(0183J0 TIGER 미국우주테크, 0218J0 RISE 미국우주&로봇TOP2미국채혼합50). investment_decisions main 1092~1095는 계좌 자료를 읽지 않음(a1846ae 12-02 의도한 설계). 보유 쪽 판단은 1049개 전체에 계산(비중 확대 247·보유 유지 786·비중 축소 2·판단보류 14), 보유 2개는 비중 확대 검토(84점·77점). classify_holding_action 358~389의 입력은 ETF 지표뿐. (3) 점수와 추정 순자산 순위상관 0.061, 5분위 평균 점수 57.0~61.7, 매수 쪽 비율 최저는 가장 작은 1분위 20%, 상위 10 중 7개가 작은 2개 분위, 상위 30 분위별 6·9·4·5·6개, 추정 순자산 50억 미만 44개 중 매수 쪽 5개, 상위 30에 이름상 같은 노출 중복(양자컴퓨팅 4, 나스닥100(H) 3 등). 판단 항목에 순자산·거래대금·상장일 키 없음. (4) DW19는 R43이 이미 있어 쓰기 전 중단(E72). (5) 326차 사용자: KRX Open API 사용기간은 사용자가 계속 연장 | DW17·DW18·DW19 출력, 326차 사용자 |
| F96 | DW20(326차, 12-22 17:50 KST 실행): (1) PR #71 squash merge 4910cf4, 기록 v44, 검사 3개 pass, '지금' 단계 W12-a. (2) investment_actions.json(timestamp 12-22 07:02Z) actions 1049개. 항목 키에 holding_action·holding_action_label·holding_reason·judgment_target_date·close_as_of·coverage_pct·fund_flow_net_eok·judgment_evidence.metrics(momentum_20d·band_252d_position 등). source_timestamps.portfolio null. (3) 보유 2개(holdings.json 티커 0183J0·0218J0) 모두 holding_action 비중 확대 검토(label 추가 매수 검토), 점수 77·84, 사유에 NAV 프리미엄 1.86%·1.03% 주의. (4) 대체 후보 범위(매수 검토·분할 매수 검토, 충족률 100, 보유 제외) 237개, 상위 3: 0184V0 UNICORN K바이오액티브 95, 494330 ACE 라이프자산주주가치액티브 95, 371450 TIGER 글로벌클라우드컴퓨팅INDXX 94. (5) 매수후보 알림은 etf_discovery.py 1020~1027(send_push.send_notification, 실패 시 False 반환), 중복 방지는 etf_discovery.json notification_log(KST 날짜). Daily 판단 단계 daily_data_pipeline.py 418줄, 자가검증 421줄. 판단 재계산은 etf_discovery.yml·investment_decisions.yml·dart_smart_score.yml에도 있음. (6) etf_market_history_manifest: 출처 KRX Open API etf_bydd_trd, 조회 380일, 1203종목, 시작일 2025-12-08~2026-12-15, 행 수 중앙 271, 최신일 일치 87.57% | DW20 출력 |
| F97 | DW21(327차, 12-22 18:07 KST): (1) PR #72 squash merge 99bed1a, 기록 v45, 검사 6개 pass(daily_data_pipeline.py 변경으로 data-pipeline-tests 2개·live-check가 더 붙음). (2) main에 holding_alerts.py(build_alerts), daily_data_pipeline.py 판단 단계 뒤 "보유 ETF 판정 알림 (W12-a)" 단계, daily_data_pipeline.yml 커밋 목록에 data/holding_alert_state.json, tests/test_holding_alerts.py(HoldingAlertTests). 새 시험 10개 ok, Daily 시험 12개 결과는 수정 전과 같음. (3) 발송 없는 미리보기: 보유 2개(0183J0·0218J0) 모두 비중 확대 검토, 사유에 NAV 프리미엄 주의. 축소 가정 대체 후보 UNICORN K바이오액티브 95·ACE 라이프자산주주가치액티브 95·TIGER 글로벌클라우드컴퓨팅INDXX 94. 상태 파일 by_ticker 빈 값. (4) merge 직후 Daily run 51018609992(캐시 저장 09:11Z)가 있었고 첫 발송 여부는 DW23-c 출력 | DW21 출력, DW22 AC·LM |
| F98 | DW22(328차, 12-22 18:16 KST, 조회만): (1) krx_openapi.py FIELD_MAP(25~45)에 NAV·거래대금·시가총액·순자산총액·상장좌수·기초지수명·기초지수종가가 있고, 포털 PORTAL_ETF_PAIRS(221~227)도 같은 항목을 대응(기초지수대비·기초지수등락률은 없음). _fetch_portal_items(286~325)는 basDt 한 날짜씩 요청, 페이지 10000행·최대 5쪽. (2) etf_discovery._load_or_fetch_market_day(358~406)는 하루 전종목을 받아도 wanted(현재 대상) 티커만 캐시에 남기고(394) 캐시 보관은 400일(200) → 이 캐시는 상장폐지 ETF가 빠져 W14 과거 자료로 쓸 수 없음(생존 편향). (3) 이력 manifest: ETF 1203개, 시작일 2025-12-08 1009개, 250행 이상 1025개, status partial. (4) krx_etf_listing_master 1206개는 현재 상장분(delisted_history_included False, total_fee 0/1206). krx_etf_product_details(KIND) 1206개는 listing_date·underlying_index·total_fee_pct 모두 채움(현재 상장분만). 상장폐지 ETF의 기초지수는 일별 자료의 기초지수명으로만 얻음. (5) 저장소 45.5 MiB(data/ 43.9 MiB, 최대 etfro_holdings 17.06 MiB), Actions 캐시 etf-market-history-v2 23.56 MiB. (6) backtest.py 14줄 pykrx 그대로(B4). (7) W10 사전 등록 문서 19줄 "01-29까지라 그 전에 받는다"는 326차 결정과 달라 329차에 고침(측정 전) | DW22 출력 |
| F99 | DW23(329차, 12-22 18:38 KST): (1) PR #73 squash merge 8176866, 기록 v46, 검사 3개 pass. (2) PR #72 merge(99bed1a)의 push 이벤트로 Daily run 51018609992(09:09Z)가 돌았고(E73), 09:11:09Z 로그에 보유 알림 2건 '[알림 발송 성공]'(TIGER 미국우주테크·RISE 미국우주&로봇TOP2미국채혼합50, 비중 확대 검토). data/holding_alert_state.json에 두 종목 judgment_date 2026-12-21·sent_at 기록, 같은 기준일 재발송 없음. (3) 330차 사용자: 알림을 받지 못함. '[알림 발송 성공]'은 send_push.py 56~62줄 webpush 호출이 예외 없이 끝났다는 뜻이고 기기 수신 확인이 아님. 호출에 ttl 인자 없음(원인 후보 B41, D6) | DW23 AL·AR·AG, send_push.py, 330차 사용자 |
| F100 | DW24(330차, 12-22 18:52 KST): (1) PR #74 squash merge 9eaa1dc, 기록 v47, 검사 3개 pass. (2) send_push.py 56~61줄 webpush 호출에 ttl 인자 없음, 로컬 pywebpush.webpush 서명 ttl 기본 0. 구독 endpoint 호스트 fcm.googleapis.com(08-27 갱신). docs/sw.js 22줄은 push → showNotification. 331차 사용자: 알림은 오늘도 몇 번 받음, 조사 중단(D6). (3) W14-1b 준비: krx_openapi.fetch_etf_daily_trade(357~383)는 기준일 1개, KRX 우선·실패 시 포털. Daily secret KRX_OPEN_API_KEY·DATA_GO_KR_SERVICE_KEY(DY 72~73). Release 0개. 기본 워크플로 토큰 권한 write | 330차 DW24 출력 |
| F101 | DW25~DW28(331~334차): (1) PR #75 squash merge b6b2108(DW26), 기록 v48, 검사 3개 pass. merge 뒤 run은 회귀 시험·Pages뿐(Daily 없음). (2) 시험 수집 run 51198911178(2020-01-02~01-10, 7일 각 450행), 전체 수집 run 51199156744(12-22 23:35:36Z~12-23 00:08:05Z, success): 요청 2020-01-02~2026-12-22 평일 1,819일, 1,365,002행, 0행 0, 실패 0, 남은 날 0. Release etf-history-v1 자산 14개(csv.gz 7개 90,140,068 bytes), manifest sha256 7개 일치. 열 20개(순자산총액·상장좌수·NAV·거래대금·기초지수명 포함), 종목 고유 1,420, (종목,기준일) 중복 0. (3) KRX는 평일 휴장일에도 기준일=요청일로 전종목 행을 주고 그날 거래대금 합이 0(1,819일 중 107일). 이 날을 빼면 거래일 2020 248·2021 248·2022 246·2023 245·2024 244·2025 242·2026(12-22까지) 239. 2020~2023은 웹 검색 연간 거래일수와 같음. F19의 휴장일 0건 가정은 KRX에 대해 틀림(E77). (4) 상장폐지 추정 2020 29·2021 25·2022 6·2023 14·2024 51·2025 50·2026 39(B42 웹 집계와 2024만 1개 차이), 신규 상장 추정 47·90·139·160·174·173·187, 상장 중간에 빠진 거래일 있는 종목 0. 상장폐지 종목이 자료에 남음. (5) 2026-12-22 1,206종목: 순자산총액 p10/p50/p90 6,730,428,398/41,524,115,951/663,145,060,170, 20일 평균 거래대금 19,003,116/299,898,085/6,646,223,111(단위 확인 전), 상장 1년 미만 190·3년 미만 510, 252거래일 이력(12-1 모멘텀 계산 가능) 1,010, 기초지수 고유 912, 같은 지수 ETF 2개 이상 96개 지수·390종목(S&P 500 26, 코스피 200 25, NASDAQ 100 17). 현재 점수의 과거 분포는 미측정 | DW25~DW28 출력, 웹 검색(연간 거래일수·2025~2026 휴장일) |
| F102 | DW32~DW38(337~344차, 12-23 조회): Daily 수급(가중치 0.40)이 12-18 하루치 잘못된 캐시를 썼다. 12-19(토) 10:15 KST 수동 run 50423812889가 12-18 값을 처음 받아 success로 저장(종목 1199, 종가·NAV 유효 1199, 상태 normal). 그 값은 순자산총액 0이고 NAV는 1050개 중 1048개가 수집 자료와 달랐다(상대차 중앙값 0.022%, 최대 3.39%). 12-17·12-21 끝 파일 NAV는 모두 같음. 12-18 끝 파일은 1036개 중 1035개가 순설정률 -50% 미만, 12-21·12-22 끝 파일은 순설정 방향 342~343개 반대·순위상관 0.83. TIGER 200은 12-18 순자산 0·NAV 79,991.94로 놓으면 차이 없음(12-22 알림 5,039.23억, 수집 자료 2,581.99억). 원인 코드: 빈 응답이 아니면 success, 성공 캐시는 다시 받지 않음(371~372줄), 400일 보관, 순자산 검사 없음. KRX 원본이 0을 줬는지는 미확인(DW38 KF 출력 없음). DW33 SN은 공식 수집 자료로 계산해 영향 없음. 수정: 저장 전 양수 비율 0.9 검사, 성공 캐시도 읽을 때 재검사, 최근 7일 안 다음 평일 0시(KST) 전 수집분 재수집, 0 이하 값 없음 처리, 캐시 키 v3. 평일 휴장일은 모름 | DW32~DW38 출력, 345차 수정 PR |

### B. 벤치마킹 근거 (R22: 코드·설정 개선 항목은 이 표에 근거가 있어야 PR을 만든다)
| ID | 작업 | 근거 요약 | 출처(검색) | 반영 |
|---|---|---|---|---|
| B1 | W10 | 팩터 검증 표준(Alphalens): Spearman 순위 IC, 분위 수익의 단조성, 보유기간 1·5·21일, 롤링 IC, 회전율을 함께 본다. 주식 평균 IC 0.10 초과면 강함. 실전 IC가 백테스트의 절반이면 흔한 수준 | medium.com, github.com(alphalens), quantrocket.com 등 (140차) | W10-1 지표·합격 기준 |
| B2 | W10 | 학술 연구는 대체로 ETF 흐름(상장좌수 변화)과 이후 수익의 음(-)의 관계(가격 압력 뒤 반전)를 보고한다. 공매도 등 비수요 설정도 있어 해석 주의 | aeaweb.org, efmaefm.org 등 (140차) | 수급 40% 방향을 W10-2에서 먼저 측정 |
| B3 | D1 | GitHub Actions schedule은 best-effort. 정각 부근 부하로 지연되고 누락될 수 있으며 누락 시 run·로그가 없다. 대응: 정각 회피, 외부 스케줄러의 workflow_dispatch 호출, heartbeat 감시 | GitHub Docs·Community, watchgoose.com 등 (140차) | D1 선택지 |
| B4 | W10·W1 | KRX 공지는 pykrx 같은 비공식 라이브러리 이용을 금지하고 공식 Open API를 권장. 12-25부터 일반 통계 화면은 비로그인 | 웹 검색 결과(주소 미제공) (140차) | backtest.py의 pykrx를 공식 API로 교체 |
| B5 | W10 | 사전 등록(신호식·규칙·보유기간·지표를 시험 전에 고정), 시험한 모든 버전 기록, OOS를 보고 고치면 새 OOS 필요, walk-forward, 포워드 6~12개월, 설정 ±10% 민감도 | algopolis.com, backtrex.com 등 (140차) | W10-1 사전 등록, W10-4 포워드 기록 |
| B6 | W6 | 금융위원회 API는 연계받은 영업일 하루 뒤 오후 1시 이후 갱신 | 첨부 금융위원회_증권상품시세정보_활용자가이드 p.3 | PUBLISH_HOUR_KST 14 |
| B7 | W10 | ETF 일별 흐름 표준 계산은 (당일 상장좌수 − 전일 상장좌수) × 당일 NAV. AUM 변화 = 흐름 + 시장 손익 − 분배금·보수라 흐름과 다르다. 상장좌수 보고 시점(T+0·T+1) 차이, 분할·병합 보정 필요 | CFRA Research, Morningstar Community 등(주소 미제공) (141차) | W10-1·2에서 AUM 방식과 Δ상장좌수×NAV 방식 비교, 분배금 영향 확인 |
| B8 | W9 | Google SRE: 모든 경고는 조치 가능해야 하며 조치할 것이 없는 경고는 없앤다. 조치 없는 경고가 쌓이면 경고 피로로 실제 문제를 놓친다 | sre.google, incident.io 등 (141차) | D2 C1: 범위 밖 portfolio_snapshot 점검·경고 제거 |
| B9 | D1 | concurrency 그룹은 실행 1·대기 1만 둔다. 새 실행이 대기에 들어오면 기존 대기 실행은 취소된다(cancel-in-progress와 무관). 막으려면 queue: max(최대 100 대기, 순서 처리), cancel-in-progress: true와 같이 못 쓴다 | github.com(Docs·Community), stackoverflow.com 등 (141차) | Daily concurrency·push 실행이 schedule·dispatch 실행을 취소하는지 확인 |
| B10 | D1 | schedule 지연은 수 시간에 이르고 기록 없이 빠지기도 한다. run에 예정 시각(scheduled_for)이 없어 지연·누락 구분이 어렵다. 정각 회피는 일관된 해결이 아니라는 보고가 많다. 외부 스케줄러(cron-job.org·Cloudflare Workers·Cloud Scheduler·VPS)가 POST /repos/{owner}/{repo}/actions/workflows/{file}/dispatches(ref 필수, fine-grained PAT는 해당 저장소만·Actions 읽기·쓰기)를 호출하는 방식이 널리 권장. on: schedule을 남기면 두 번 돌 수 있다. watermark(마지막 성공 기록)·외부 감시 병행 | github.com, dev.to, stackoverflow.com 등 (141차) | D1 선택지·멱등성 설계 |
| B11 | D1 | 2026년 schedule 지연이 계속 커진다는 보고(created_at부터 늦음, 스케줄러 병목), 비정각 분으로 옮겨도 효과 없음. workflow_dispatch는 즉시 실행. 외부 스케줄러(cron-job.org·EventBridge·Runhooks·Cronitor 등)가 dispatches API를 호출하는 방식 권장. Cloudflare Workers 무료는 Worker당 cron 3개, 실패 재시도·알림 없음, at-least-once(중복 가능). 멱등 로직이 있으면 늦은 schedule을 건너뛰어 schedule을 백업으로 둘 수 있다. GitHub은 빠진 schedule을 알리지 않으므로 heartbeat(성공 시 ping, 주기+유예 안에 없으면 알림, healthchecks.io 등) 필요 | github.com, cronguard.app, runhooks.app, devactivity.com, cloudflare.com, healthchecks.io 등 (142차) | D1-a 제안, D1-b 제외. schedule은 지우지 않고 멱등 가드와 함께 백업 |
| B12 | W10 | 흐름 = Δ상장좌수×NAV_t, AUM 변화 = 흐름 + 시장 손익. Morningstar는 총수익률을 써서 미재투자 분배금 항을 따로 더한다. 분배락에 NAV가 분배금만큼 떨어진다. 대부분 운용사는 상장좌수를 T+1로 보고 | cfraresearch.com, morningstar.com 등 (142차) | E24. 지금 식은 NAV 비율을 써서 분배금 보정이 따로 필요 없다. W10-2는 AUM≈상장좌수×NAV 정합성·보고 시점만 확인 |
| B13 | D1 | dispatch API는 fine-grained PAT에 Actions 쓰기 권한 필요(일부 403 보고). PAT 만료 7·30·60·90일·사용자 지정(최대 1년)·무기한. GITHUB_TOKEN 이벤트는 새 run을 만들지 않지만 workflow_dispatch·repository_dispatch는 예외. 2026-02-19부터 return_run_details=true면 200과 workflow_run_id·run_url, 없으면 204. 공개 저장소 표준 러너는 무료. 공개 저장소 schedule은 60일 활동이 없으면 비활성 | github.com, github.blog, dev.to 등 (143차) | 외부 호출 PAT는 이 저장소·Actions 쓰기만·만료 1년 제안(Q3). 외부·복구 dispatch 모두 204 판정 유지 |
| B14 | D1 | cron-job.org: 실행 제한 30초, User-Agent·Connection 외 사용자 헤더와 POST 본문 지정, 실패·복구 이메일, 25회 연속 실패 시 작업 자동 비활성화, 작업별 최근 50회 실행 이력·응답 2일 보관 | cron-job.org FAQ (143차) | D1-2 Q1 제안. 15분 작업은 약 하루 실패로 꺼지므로 실패 이메일 필수 |
| B15 | W10 | 사전 등록은 가설·측정 방법·표본 기간·실패 조건(kill condition)을 미리 적는다. Harvey·Liu·Zhu(2016)는 새 팩터 t 기준 3.0 이상 제안. 겹치는 보유기간 수익은 OLS t를 부풀려 Newey-West(HAC) 보정, 장기에서는 보정 후에도 과대 가능. 포털 getETFPriceInfo_V2는 nav=순자산총액/상장좌수, beginBasDt(이상)·endBasDt(미만) 기간 조회 | quantmemo.com, duke.edu, cos.io, 증권상품시세정보 활용자가이드 p.6·8 (143차) | W10-1 합격 기준(t>3, HAC)·실패 조건. W10-2 정합성 확인은 보고 시점(T+0/T+1)만, 기간 조회 끝 날짜는 하루 뒤로 |
| B16 | D1 | level-triggered(현재 상태를 원하는 상태와 비교해 차이를 메움)는 이벤트가 빠져도 다음 확인에서 수렴, edge-triggered는 이벤트 유실 시 잘못된 상태에 머물고 중복 이벤트에 중복 작업. 멱등 작업은 처리 완료 기록으로 건너뜀. 놓친 실행 정책을 명시(K8s CronJob은 누락 100회 초과 시 최신 1회, Airflow catchup). 겹침은 잠금으로 방지 | 검색 결과(주소 없음) (144차) | D1을 시각 실행에서 상태 맞추기(system_health reconciler)로 전환. 가드는 거래일 완료 기록 기준. Daily는 최신 거래일만 따라잡고 빠진 날은 기록 |
| B17 | D1 | fine-grained PAT 무기한 선택 가능(조직 정책이 막을 수 있음, GitHub는 만료 설정 강력 권장). GitHub-Authentication-Token-Expiration 헤더로 만료일 확인, 무기한이면 헤더 없음, 잘못된 값 보고 있음. cron-job.org REST API(api.cron-job.org, API 키)로 작업 조회·수정. 2xx 외 실패 판정 설명은 유사 서비스(fastcron) 출처라 재확인 필요. Cloudflare Workers 무료는 cron 5개·재시도와 실패 알림 없음·CPU 10ms, GitHub App은 JWT로 설치 토큰 발급 | github.com, stackoverflow.com, cloudflare.com, docs.cron-job.org (144차) | D1-3 PAT 무기한 제안(사람 교체 의존 제거, 범위는 이 저장소 Actions 쓰기만). 외부 작업 1개. Cloudflare·GitHub App 보류. cron-job.org 자동 재활성화는 문서 확인 후 결정 |
| B18 | D1 | GitHub 장애 2026-12-02 16:00~19:42 UTC Actions 지연·시작 실패, 12-07 19:29~20:09 UTC Actions Major Outage. 2026년 하반기 schedule이 created_at부터 수 시간 지연된다는 보고 지속, schedule은 best-effort | githubstatus.com 등(주소 없음) (144차) | 12-02 장애 시각(KST 12-03 01:00~04:42)이 Daily 12-02분 21h 지연·12-03분 누락, build_dart_corp_map 12-03 run과 겹침. GitHub schedule은 백업으로만 사용 |
| B19 | D1-1 | 같은 브랜치에 여러 워크플로가 push하면 하나만 성공하고 나머지는 거부됨. pull 후 재시도와 지수 백오프 루프로 대응, concurrency로 같은 그룹 직렬화. 실행 중 job을 성공으로 끝내는 기본 명령은 없고, job 수준 if로 건너뛴 job은 Success로 보고됨 | stackoverflow.com, github.com (145차) | 가드는 별도 job(run 출력), 본 job은 needs+if. push는 Daily 방식(fetch·merge -X ours)에 백오프를 더한 공통 스크립트로 Daily 외 7개에 적용 |
| B20 | D1·W10 | 2026-12-31(목) KRX 연말 휴장, 마지막 매매일 12-30. 2027 휴장일은 검색 결과에 예상만 있음 | tistory.com, krx.co.kr (145차) | EF에서 KRX_HOLIDAYS에 12-31 포함 여부 확인. 2027 휴장일은 KRX 공지 확인 전 추가하지 않음 |
| B21 | D1-1·D1-2 | 끝나지 않은 봉(부분 일봉)은 거래마다 값이 바뀌어 신호가 나타났다 사라질 수 있고, 봉이 닫힌 뒤 확인하는 것이 관행. pykrx는 실시간 API가 아니라 일자별 시세 조회용이며 보통 장 마감 뒤 수집에 씀 | github.com, stackoverflow.com, pypi.org (146차) | ETF 랭킹: schedule 장중 도착은 건너뛰고, data_as_of 당일 15:40 KST 이후 생성일 때만 완료. D1-2에서 risk_monitor 장중 결과 '장중 잠정' 표시, ETF 랭킹 조회 종료일을 마지막 마감 거래일로 고정 |
| B22 | D1-1·W9 | exchange_calendars가 XKRX 달력 지원(is_session, sessions_in_range). KRX 연말 휴장·연초 개장 최종 일정은 매년 12월 중순 보도자료로 확정. 2027년은 대체공휴일이 많고 노동절·제헌절 포함 예정 | github.com/gerrymanoim/exchange_calendars, 검색 요약 (146차) | 가드는 system_health.py의 KRX_HOLIDAYS를 ast로 읽어 단일 출처 유지(pykrx import 회피). 목록에 없는 휴장일이면 가드는 실행 쪽(지금보다 나빠지지 않음). 2027 휴장일은 KRX 공고 확인 뒤 추가, W9에서 목록 만료 경고. exchange_calendars 도입은 의존성 추가라 보류(판단) |
| B23 | W9·D1-2 | dbt source freshness: loaded_at_field(가장 최근 적재 시각 칸)로 신선도를 재고 warn_after·error_after(count·period)로 경고와 오류를 나눈다. 둘 다 없으면 그 자료는 신선도를 검사하지 않는다. 적재 시각 칸이 없으면 메타데이터(마지막 수정 시각)로 대신할 수 있다 | docs.getdbt.com 검색 요약 (257차) | D4: 쓰기 시각(timestamp)을 적재 시각으로 인정하는 안 검토, 기준 시각이 없는 자료의 "확인불가"를 경고로 쓸지 D4에서 결정 |
| B24 | D5 | dbt freshness: warn_after·error_after 두 단계로 경고와 오류를 나눔. 업무 시각 기준 열은 주말 같은 조용한 기간에 파이프라인이 정상이어도 오래돼 보이므로 적재 시각을 쓰라고 권장 | getdbt.com 등 검색 요약 (274차) | risk_score를 지연(마감 거래일 미반영, 경고만)과 오래됨(재실행) 두 단계로 나눔. 달력 시간 대신 거래소 달력의 마지막 마감 거래일과 비교해 주말 오판을 피함 |
| B25 | D5 | exchange_calendars: 세션(거래일)과 previous_close(주어진 시각 직전 마감) 개념으로 마지막 마감 세션을 구함, XKRX 지원 | github.com/gerrymanoim/exchange_calendars·PyPI 검색 요약 (274차) | 같은 개념이 run_guard.last_closed(CLOSE_DONE 15:40)에 있어 D5 판정에 재사용. 라이브러리 도입은 B22대로 보류 |
| B26 | 운영 | PowerShell: 여러 줄 코드를 콘솔에 붙여 넣으면 잘리거나 >> 연속 입력이 될 수 있음. 한 줄을 넘는 코드는 .ps1로 저장해 -File로 실행하는 것이 표준 | microsoft.com 등 검색 요약 (274차) | R28 |
| B27 | W12·W13·R31 | ① (v29 수정) 새 브랜치 첫 push도 paths는 push된 가장 깊은 커밋의 부모와 two-dot diff로 평가한다(GitHub 워크플로 문법 문서). 이전 서술 '비교 대상이 없어 전체 변경으로 평가할 수 있음'은 틀림. branches 없이 paths만 있는 build_etf_master_list.yml도 feat/w9·fix/w12 첫 push에서 실행되지 않음(284차 R11) ② 저장소에 쓰는 단계는 if: github.ref == refs/heads/main 조건으로 main에서만 실행할 수 있음 ③ git push --force-with-lease=브랜치:기대커밋은 원격이 기대값일 때만 덮어씀 ④ PowerShell 함수는 return이 없어도 Write-Output을 포함한 모든 출력을 반환값으로 내보내므로 로그는 Write-Host로 분리 | starsling.dev, GitHub Actions·git-scm 검색 요약, Microsoft PowerShell 문서 (275~276차) | W12 안 1·안 2 근거(①②), 이번 복구는 강제 push 대신 rebase와 data 되돌림(③), R31 로그 규칙(④) |
| B28 | W12 | GitHub Actions: push 이벤트는 그 커밋(SHA)에 있는 워크플로 파일을 쓰고 branches 필터는 push된 ref 이름으로 평가한다. 쓰는 작업은 branches 필터나 job·step의 if: github.ref 조건으로 main에 한정할 수 있다 | stackoverflow.com, dev.to, kenmuse.com, github.com(278차 검색) | W12 안 2, PR 브랜치 접두사 fix/(R32) |
| B29 | W13 | yfinance interval 1d: 장이 열려 있는 동안 당일 행은 요청 시점까지의 미완성 봉이라 값이 계속 바뀐다. 일봉 index 시각을 UTC로 그대로 바꾸면 날짜가 어긋날 수 있어 거래소 시간대(KST)로 바꿔 날짜를 비교한다 | github.com·github.io(279차 검색), TickDB(280차 검색 요약), yfinance 저장소·stackoverflow 요약(281차 검색) | W13 drop_unclosed_krx_rows |
| B30 | W14a | pull_request 이벤트의 GITHUB_SHA는 PR head를 base에 합친 임시 merge 커밋(refs/pull/N/merge)이고 actions/checkout도 이 ref를 받는다. paths 필터는 PR의 변경 파일 전체로 판정한다. 따라서 PR에서 고친 yml이 그 PR의 실행 여부를 정하고, 자기 yml이 pull_request paths에 남아 있으면 yml만 고친 PR도 실행된다(추정, W14a에서 TR로 확인) | medium.com·stackoverflow.com·github.com(293차 검색 요약) | W14a pull_request paths 검토 |
| B31 | W14a | workflow_dispatch의 실행 버튼(Actions 화면)은 워크플로 파일이 기본 브랜치에 있을 때만 보인다. 기본 브랜치가 아닌 브랜치도 gh workflow run 워크플로 --ref 브랜치나 REST API로 실행할 수 있다는 사례가 있다. 294차 응답의 '기본 브랜치에 있어야 쓸 수 있다'는 화면 버튼에만 맞는 설명이라 고침 | github.com·stackoverflow.com·damirscorner.com(295차 검색 요약) | W14a에서 workflow_dispatch: {}를 main에 넣음. dispatch는 KRX 실제 요청이라 실행 전에 밝힌다(R6) |
| B32 | GitHub Actions 실행 계기: tick 자체 반복(D1-3) | schedule은 최선 노력 방식이라 부하 때(특히 정각) 늦어지거나 빠질 수 있다. GITHUB_TOKEN으로 만든 이벤트는 새 run을 만들지 않지만 workflow_dispatch·repository_dispatch는 예외다. job 하나는 최대 6시간(timeout-minutes 기본 360분) | github.com 문서·커뮤니티 등(302~304차 웹 검색), F55·DQ3(schedule tick run 하루 4~5개) | 반영(v33): tick.yml run 하나가 330분 동안 15분마다 ci/tick.py로 판단하고 끝에 GITHUB_TOKEN으로 다음 tick.yml run을 dispatch. schedule(11,41)은 끊겼을 때 다시 시작하는 용도 |
| B33 | D1-2b: system_health 확인 전용·ETF 랭킹 조회 종료일·risk_monitor 장중 잠정 | workflow_dispatch가 아닌 이벤트(schedule 등)에서 inputs 값은 null(없는 속성은 빈 문자열), 식 비교는 느슨한 비교로 null·false·빈 문자열은 0, true는 1 → inputs.force_all != true는 schedule·입력 없는 dispatch에서 true. KRX 정규시장 09:00~15:30, 장 마감 동시호가 15:20~15:30, 시간외 종가 15:40~16:00, 애프터마켓 16:00~20:00(2026-09-14 신설) | 웹 검색(306차, 주소 미제공): GitHub Docs(contexts·expressions), KRX 매매시간 안내 | PR(306차): system_health.yml CHECK_ONLY, build_etf_ranking.py 조회 종료일, risk_monitor.py market_session |
| B34 | W14 | 순자산(AUM): 광범위 ETF는 5천만~1억 달러를 운용사 수익성 최소선으로 보고, 청산 위험을 피하려고 1억 달러 이상을 권하는 사례가 있음. AUM은 유동성 지표가 아님 | stockember.com, etfdb.com 등 검색 요약 (328차) | 투자 가능성 필터에서 청산 위험 항목으로만 씀. 문턱 금액은 미국 금액을 옮기지 않고 W14-1c 분포로 정함 |
| B35 | W14 | 평균 거래량은 실제로 거래할 수 있는 규모를 잘못 보여 줄 수 있고, ETF 유동성은 기초자산 바스켓이 좌우함 | blackrock.com 등 검색 요약 (328차) | 거래대금 하나로 거르지 않고 괴리율과 함께 봄 |
| B36 | W14 | 상장 후 18~36개월 안에 자산을 모으지 못하면 운용사가 청산을 결정할 수 있고, 일부 판매 채널은 3년 이력을 요구함 | alliancebernstein.com 등 검색 요약 (328차) | 상장 기간 필터 근거. 12-1 모멘텀 계산에도 이력 필요 |
| B37 | W14·S6 | 추적 차이는 비용이 반영된 성과 격차의 크기, 추적 오차는 그 일관성. 같은 지수면 보수가 높을수록 추적 차이가 큼. Morningstar 실사 항목: 보수, 스프레드, 거래 마찰, 포트폴리오 투명성 | morningstar.com 등 검색 요약 (328차) | 같은 노출 안 대체 후보 선정(S6)과 투자 가능성 필터 항목 |
| B38 | W14-1 | KRX Open API: 인증키당 일 10,000회, ETF 일별매매정보는 2010-01-04 자료부터, 호출 1회에 기준일 1개. 포털 증권상품시세: 2021-11-16 등록, 개발계정 트래픽 10,000, numOfRows 최대 10,000(넘으면 pageNo) | krx.co.kr, data.go.kr·fsc.go.kr 검색 요약 (329차) | 수집 호출 수(2010-01-04~2026-12-21 평일 약 4,430회) 계산. 포털이 2021-11 이전 날짜를 주는지는 미확인 |
| B39 | W14-1 | GitHub: 파일 50 MiB 넘으면 경고, 100 MiB 넘으면 push 거부. 저장소 1 GB 미만 권장(5 GB 미만 강력 권장). Release 자산은 파일당 2 GiB 미만, 총량 제한 없음. 공개 저장소 artifact·로그 보관은 최대 90일 | github.com(Docs) 검색 요약 (329차) | 과거 자료 저장 위치 선택지(6장 질문). artifact는 90일이라 제외 |
| B40 | W14-1 | KRX Open API 약관(검색 요약): 결과에 대가 청구 금지, 결과에 다른 내용 삽입·왜곡·변조 금지, 인증키 양도 금지, pykrx 같은 비공식 라이브러리 금지. 포털의 일부 KRX 자료는 공공누리 1유형(출처 표시) | 웹 검색(주소 없음) (329차) | 저장소가 PUBLIC(F55)이라 과거 자료는 원값 그대로 두고 출처를 표시함 |
| B41 | W12·알림 | pywebpush send의 ttl 기본값은 0이고, 0이면 수신 기기가 그 순간 연결돼 있지 않을 때 푸시 서비스가 메시지를 저장하지 않고 버림(now or never). 웹 푸시 규약(RFC 8030)은 TTL 헤더를 요구 | github.com(pywebpush), web.dev, RFC 8030 등 검색 요약 (330차) | D6: send_push.py에 ttl 지정 검토 |
| B42 | W14-1 | 국내 ETF 상장폐지 2020년 29개, 2021년 25개, 2022년 6개, 2023년 14개, 2024년 50개(집계 시점에 따라 35~42개 보도), 2025년 50개. 2018~2022년은 모두 운용사 소규모 임의해지 | 자본시장연구원·연합인포맥스·뉴스1 등 검색 요약 (330차) | 별도 수집 없이 일별 전종목 저장에 포함. 측정 포함 여부는 W14-2 사전 등록 |
| B43 | W14-1 | GitHub 호스트 러너는 작업(job)당 최대 6시간이고 늘릴 수 없음. 워크플로 실행 전체는 최대 35일. 기본 GITHUB_TOKEN으로 만든 push·태그·Release는 새 워크플로 실행을 만들지 않음(workflow_dispatch·repository_dispatch 제외) | docs.github.com 등 검색 요약 (331차) | 수집 시간 예산 300분·다시 실행하면 이어 받음. 목록 커밋이 Daily를 다시 돌리지 않음 |
| B44 | F102 | 저장 전 검증: Great Expectations는 Expectation(값 없음 금지 등)을 Checkpoint로 자료가 들어올 때 실행해 잘못된 자료가 저장소에 닿기 전에 막는다. dbt는 not_null·expression_is_true(>= 0 등) 시험과 warn·error 심각도를 둔다. 늦게 확정되는 자료는 다시 받아도 결과가 같게(멱등) 설계한다. 국내 ETF NAV는 장 마감 뒤 저녁에 산출돼 다음 날 공개 | greatexpectations.io, getdbt.com, KB 검색 요약 (345차) | 저장 전 거부, 성공 캐시 읽을 때 재검사, 다음 평일 전 수집분 재수집, 캐시 키 v3로 반영 |

## 3. 공공데이터 API 메모 (활용가이드 확인)

> v6(130차): F15의 'KRX 0건이면 전환 안 함' 빈틈은 F19로 해소됐다.


> v5(129차): v4의 '주식 마스터 빈 열 6개', '주식 일별 ISU_CD 대응 확인'은 F17로 해소됐다(영향 없음). 포털 전환에서 남은 빈틈은 'KRX가 빈 결과를 줄 때 전환하지 않음'(F15) 하나다.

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

> v5 정정(E13): daily_data_pipeline.py 50~52줄 로그인은 try 안이고, 실패하면 비로그인으로 진행한다(F16). 로그인 실패가 곧 실패가 되는 곳은 verify_krx_etf_reference_sources.py 24~31줄(return 1, 점검용)이다. build_krx_etf_finder.py:60은 세션이 없으면 create_krx_authenticated_session을 부른다(호출하는 쪽의 예외 처리는 확인 전).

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

### v6 변경 (130차, 'v5 작업 정의'보다 우선)
- W1: 코드 반영(F20). 남은 것은 12-25 이후 첫 PDF 수집 로그에서 실제 비로그인 응답(이용제한·401/403·비JSON·LOGOUT 여부) 확인.
- W3: (a)(b) 반영(F19). 테스트는 v5에 적은 test_krx_openapi.py 대신 새 파일 tests/test_krx_portal_fallback.py에 넣었다(기존 파일 중간 삽입 위험 회피). CI 실행 목록·감시 경로에 빠진 테스트·파일을 추가했다.
- 남은 순서: W7 확인 → W6 → W2 남은 대상 → W5 (10장).


### v5 작업 정의 (129차, 이 블록이 아래 이전 서술보다 우선)
- W1 (12-24까지): krx_etf_holdings.py `read_with_diagnostics`(105~107)가 세션이 없을 때 RuntimeError를 내지 않고 비로그인으로 요청하게 한다. `_ensure_krx_login`(38~43)과 처리 방식을 맞춘다. pykrx 세션(`get_headers()`, `.session`)과 익명 `requests.Session`의 헤더 차이를 처리한다.
- W2: Daily는 로그인에 실패하면 이미 비로그인으로 진행한다(F16). 남은 대상은 verify_krx_etf_reference_sources.py 24~31(점검용, return 1)과 build_krx_etf_finder.py:60이다.
- W3 (재정의): 새 어댑터를 만드는 작업이 아니다. (a) KRX가 예외 없이 빈 결과를 주고 `_can_fall_back()`이 참이면 포털을 한 번 더 시도한다(ETF·주식 두 경로). (b) F15의 A~H 경우를 tests/test_krx_openapi.py에 넣는다. 주식 마스터 빈 열과 ISU_CD는 범위에서 뺀다(F17).
- W5: 01-29 이후 `MARKET_DATA_SOURCE=portal`로 지정해 KRX를 먼저 시도하지 않게 한다. krx_etf_single_date_diagnostic.yml:421의 KRX 직접 호출을 정리한다.
- W6: 포털 갱신 시각(F5) 때문에 09:30 Daily가 2영업일 전 자료를 쓸 수 있다(추정). 기대 거래일과 date_used가 다르면 경고한다.
- W7: 원인(Daily 95줄 stash -u, 5036f98) 확정. .gitignore 수정 merge(PR #29, 582f331). 582f331 이후 첫 Daily 로그에서 `Cache saved`를 확인하면 닫는다.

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

### v7 변경 (132차)
- W7을 닫는다(F22).
- W6 범위 재정의(R11·R13): 기대 거래일 판정을 새로 만들지 않는다. F24 기능이 date_used를 어떻게 점검하는지 본문으로 확인하고, 빠진 부분만 연결한다. 후보: (1) PUBLISH_HOUR_KST와 포털 갱신 시각(영업일 다음 날 13시 이후, F5)의 차이 (2) Daily 안에서 경고가 나는지 (3) 0건 전환 경고 문구(F23).
- 코드 기준 커밋 2219b4b. 이후 main 커밋은 data/ 파일만 바꿨다(132차 DS 1번에서 확인).

### v8 변경 (133차)
- W8 신설(최우선): W3(a) 회귀 수정(F27·E17).
  - (a) KRX 0건 뒤 포털 시도가 실패하면 예외를 내지 않고 KRX의 0건 결과를 돌려준다. W3(a) 이전보다 나빠지지 않게 한다(R16). ETF·주식 두 경로.
  - (b) 0건 뒤 포털 시도 문구에서 '실패'를 빼고 [정보]로 바꾼다. KRX 예외로 전환할 때의 문구는 그대로 둔다.
  - (c) 테스트: KRX 0건 + 포털 예외 → 빈 결과·예외 없음(ETF·주식). 기존 테스트는 유지.
  - (d) 후보: 조회일이 오늘(KST)이면 0건 뒤 포털 시도를 생략(F30). DT 본문을 보고 134차에 정한다.
- W6 축소: 후보 (2) Daily 안 경고는 이미 있다(F29). 후보 (3) 문구는 W8(b)로 옮긴다. 남은 것은 (1) PUBLISH_HOUR_KST=11과 포털 갱신(13시 이후, F5)의 차이로, KRX Open API 종료(2027-01-29, F3) 전에 정한다. daily_data_pipeline.py 405줄의 `!= "정상"` 비교가 '정상(직전 거래일 기준, …)'을 최신성 미충족으로 세는지는 DT 3번 본문으로 확인한다.
- 코드 기준 커밋 2219b4b 유지(DS 1번: 이후 커밋 8개는 data/만 바꿈).

### v9 변경 (134차)
- W8 구현(코드와 이 기록을 같은 PR로 반영):
  - (a) 과거 날짜에 KRX 0건 → 포털 확인이 예외면 KRX 0건을 돌려준다(fetch_etf_daily_trade, _fetch_krx_records). KRX 예외 → 포털 예외는 그대로 전파(F15 동작 유지).
  - (b) 0건 문구는 [정보]('0건 → 공공데이터포털에서 확인', '확인 안 됨 → KRX 0건 결과 유지'). KRX 예외 전환 문구(_warn_fallback)는 그대로.
  - (c) tests/test_krx_zero_rows_retry.py 7개(새 파일, CI 실행 목록·감시 경로 추가). test_krx_portal_fallback.py는 건드리지 않음.
  - (d) 채택: 조회일 >= 오늘(KST)이면 0건 뒤 포털 확인 생략(_skip_zero_row_retry, F5·F30).
  - (e) 포털 응답에 response.header가 없으면 응답 앞 200자를 인증키를 가려 오류 문구에 붙인다(F28·F31).
- 기준일 상태 문자열 정리(F33)와 portfolio_snapshot 미충족 원인은 W9로 둔다(읽기 전용 확인부터).

### v10 변경 (135차)
- W8 반영: PR #34 → main 9ab0b67. 코드 기준 커밋을 9ab0b67로 바꾼다. Daily 확인 결과는 F35, 주식 마스터·ETFro schedule 확인은 12-16(10장 3번).
- F33 정정은 F36. E18: 134차에 364·377 두 줄만 보고 '띄어쓰기 불일치'와 'any_stale 기준'으로 적었다. 값을 만드는 줄(182·194·245~297)과 짝지어 보지 않았고, 364가 재실행 조건이며 제외 목록이 있다는 점을 놓쳤다. R17: 상태 문자열 비교의 불일치를 적기 전에 그 값을 만드는 줄과 비교하는 줄을 짝지어 확인한다.
- W9 범위 변경: 띄어쓰기 통일은 뺀다. (1) portfolio_snapshot 갱신 주체와 12-09에서 멈춘 원인 (2) (1)에 따라 Daily 405의 경고를 유지할지 [정보]로 낮출지 정한다.
- W6: F37. 출처를 포털로 바꿀 때 PUBLISH_HOUR_KST를 14로 올린다(01-29 전).

### v11 변경 (136차)
- 기록 v10: PR #35 → main d820caa. 코드 기준 커밋은 9ab0b67 그대로.
- W9 사실은 F38, any_stale 확인은 F39. W9 방향: 경고 조정이 아니라 portfolio_snapshot 갱신 복구.
- 원인 후보(미확인): (1) 12-09 이후 Daily가 portfolio_analysis.py를 부르지 않음 (2) 부르지만 실패하거나 저장 전에 끝남 (3) 시세 출처(pykrx) 조회 실패로 저장을 건너뜀. DW에서 호출부·본문·12-08~12-11 변경·12-09 전후 Daily 로그로 가린다.

### v12 변경 (137차)
- 기록 v11: PR #36 → main af7c29c. 코드 기준 커밋은 9ab0b67 그대로.
- W9 사실은 F40. 복구 방식은 138차에 정한다: (1) 호출 위치(Daily 안 vs portfolio_analysis.yml schedule) (2) 시세 출처(pykrx 로그인 vs 검증된 KRX Open API 일별매매 경로, W1 12-25 영향) (3) 날짜 기준(UTC vs KST).
- E19: DW 3번에서 '다음 Daily 커밋'을 git log --reverse a..HEAD 첫 항목으로 골라 12-01 커밋 dd18907이 나왔다(범위 안 커밋이 날짜 순이 아님, 병합 추정). 그 결과는 쓰지 않는다. R18: '다음 커밋'은 커밋 시각 기준으로 고른다.
- W10 신설(F41): '백테스트 미검증' 표시의 현재 구현 확인 → 검증 방식 결정. 대안 후보: 포워드 기록 검증(git 이력의 판단 기록 + 이후 N일 수익률), walk-forward/OOS, look-ahead 점검(F5 공개 시각), 생존 편향 점검, 반복 시험 보정(DSR·PBO). W9 다음.

### v13 변경 (138차)
- 기록 v12: PR #37 → main 52250a3. 코드 기준 커밋은 9ab0b67 그대로.
- W9 사실은 F42. 7772116이 의도한 분리라면 복구는 Daily 재삽입이 아니라 portfolio_analysis.yml 자동 실행(Daily 뒤)으로 한다. 그 전에 12-01 실패 원인을 본다. 시세 출처 후보: KRX Open API etf_bydd_trd(2010-01-04부터), data.go.kr getETFPriceInfo_V2(basDt·clpr).
- W10 사실은 F43. 현재 검증은 우주의 약 95%에 결과를 주지 못한다. 방법의 타당성(미래 정보·표본·보유 기간)과 점수 영향은 DY 3번에서 본다.
- E20: DX 2번 pickaxe에 docs를 빼지 않아 diff 앞 3건 중 2건이 기록 파일이었고, -S는 병합 diff를 보지 않아 병합 경유 삭제를 놓쳤을 수 있다(추정). R19: 코드 줄이 사라진 시점은 main first-parent 커밋의 파일 내용을 직접 비교해 찾는다.

### v14 변경 (139차)
- 기록 v13: PR #38 → main 3df05e6. 코드 기준 커밋은 9ab0b67 그대로.
- W9: F44로 F38(갱신 복구 결정)을 철회한다. D2(사용자 결정): 보유 평가를 Daily와 분리된 별도 워크플로로 되살릴지(B), 범위 밖으로 확정하고 portfolio_snapshot 점검·경고·소비처를 정리할지(C). 어느 쪽이든 investment_actions가 12-09 가격으로 보유 판단을 내는지 먼저 확인한다(DZ 2번).
- W10 판단: 현재 백테스트는 실제 점수의 예측력 근거가 아니다. (1) 검증 점수가 실제 점수와 다름(수급·DART 제외), (2) 현재 거래 상위 종목만 대상(선택·생존 편향), (3) 절대 승률만 보고 그 밖 그룹·기준 대비 비교가 없음, (4) 5일 간격·20일 보유로 표본이 겹침, (5) 종목별 라벨이 배수로 점수와 판단을 바꿈. 미검증 비율은 F43의 94.7%가 아니라 라벨 기준 97.5%.
- W10 방향: 모델 단위 횡단면 검증(기준일마다 그날 상장된 전 종목, Spearman 순위 IC·상하위 분위 차, 같은 날 중앙값 대비 초과 수익, 겹치지 않는 표본, KRX Open API etf_bydd_trd 2010-01-04부터, 수급은 상장좌수 변화로 재구성, DART는 검증 범위 밖으로 표시) + 포워드 기록(덧붙이기 전용, 기준값 사전 고정, 시험 횟수 기록). 표시는 종목별 '미검증' 대신 모델 검증 결과 한 줄로 바꾼다.
- E21: DY 2번에서 두 번째 부모 쪽 목록을 12건으로 잘라 7772116이 보이지 않았다. DZ에서 조상 여부를 직접 확인한다.

### v15 변경 (140차)
- 기록 v14: PR #39 → main bec5ec5. 코드 기준 커밋 9ab0b67 그대로.
- 사용자 요청(140차): 남은 작업 재점검, 매 차수 기록 확인 후 순서대로 진행, 순서 변경 시 기록, 모든 개선 방안은 벤치마킹 검색 후 마련. → 10장에 운영 규칙 R20~R23과 순서 변경 이력 표, 2장에 B 표(벤치마킹 근거) 신설.
- W9: F46으로 '12-09 가격으로 보유 판단' 우려 해소. 남은 영향은 portfolio_snapshot 점검으로 인한 Daily 최신성 경고. D2는 사용자 결정(제안: C).
- W10: F47로 문제 #5(검증 29종목 우대 배수) 확정. 백테스트 밖인 부분은 DART가 아니라 수급 40%(E22). B2에 따라 수급 점수 방향을 먼저 측정한다. W10을 W10-1(사전 등록)·W10-2(자료 확보·측정)·W10-3(결정·PR)·W10-4(포워드 기록·표시)로 나눈다.
- D1: B3에 따라 EA에서 cron과 Daily schedule 이력을 본 뒤 선택지를 정한다.
- E22: 139차의 'DART 점수가 판단 점수에 들어간다'는 틀렸다(etf_discovery.py 846줄, base_metrics).

### v16 변경 (141차)
- 기록 v15: PR #40 → main de2ceb7. 코드 기준 커밋 9ab0b67 그대로.
- EA 해석(F48): 모든 schedule 워크플로가 예정보다 8~21시간 늦게 생성된다. D1을 'Daily 09:30 누락'에서 '전 schedule 지연·누락'으로 넓히고 W9 앞으로 옮긴다. '12-15 09:30 Daily 없음'은 누락이 아니라 지연 중일 수 있다.
- E23: W8의 '11:52·13:55'는 cron 시각이 아니라 지연된 실제 생성 시각이었다(cron 15:50·17:00 KST). W8은 시각과 무관하게 다음 schedule run으로 확인한다.
- W10: 수급 추정은 AUM 변화−NAV 수익률 방식이고 표준은 Δ상장좌수×NAV(B7). 상장좌수 필드는 이미 받는다. 점수 방향은 EB에서 코드·데이터로 확인한다.
- W9: D2 제안을 C1(portfolio_snapshot 점검·경고만 제거, B8)으로 구체화. holdings.json 사용은 C2로 따로 결정.
- 벤치마킹 B7~B10 추가.

### v17 변경 (142차)
- 기록 v16: PR #41 → main 23fc821. 코드 기준 커밋 9ab0b67 그대로.
- EB 해석(F49): 수급 점수는 순유입에 가점(Spearman +0.939). B2(흐름과 이후 수익의 음의 관계)와 반대이므로 W10-1 사전 등록에 가설로 적고, W10-2 측정 전에는 코드를 바꾸지 않는다(B5).
- E24: 141차의 '분배금이 AUM 방식에서 유출처럼 잡힐 수 있다'는 틀렸다. 식이 NAV 비율을 써서 Δ상장좌수×NAV와 같다(B12).
- D1: 전 schedule 지연이 매일 커지고(약 1→20시간) 비정각 cron도 같다. risk_monitor는 예정의 3.6%만 생성. D1-b 제외, 제안 D1-a(외부 스케줄러 dispatch + schedule 백업 + 거래일 멱등 가드 + heartbeat, B11). 설계 사실은 EC에서 확인.
- W10-1 시작 조건을 EC 다음으로 바꿈(D1·D2가 모두 사용자 결정 대기라 W10-1까지 막히는 것을 막음, 01-29 기한 보호).
- 벤치마킹 B11·B12 추가.

### v18 변경 (143차)
- 기록 v17: PR #42 → main 78b6470. 코드 기준 커밋 9ab0b67 그대로.
- EC 해석(F50): 외부 dispatch용 PAT 없음. concurrency는 Daily·ETFro만. Daily에 같은 거래일 건너뛰기 없음. 늦은 schedule·복구 dispatch·외부 호출이 겹치면 중복 실행과 push 충돌 가능(판단).
- D1을 D1-1(멱등 가드·concurrency, 스케줄러 선택과 무관)과 D1-2(외부 스케줄러 연결, 사용자 선택 Q1 스케줄러·Q2 대상·Q3 PAT)로 나눔. D1-1은 외부 호출이 없어도 12-10·11 같은 중복을 막는다. risk_monitor는 평일 KST 09:00~15:59 밖에서 시작하면 건너뛰는 안.
- E25: 142차 지연 표에서 build_dart_corp_map(cron 있음)이 빠졌다. ED에서 cron·이력 확인.
- W10: 포털 nav 정의(순자산총액/상장좌수)로 AUM≈상장좌수×NAV는 정의상 성립, W10-2는 보고 시점만 확인. W10-1에 B15(t>3, HAC, 실패 조건) 반영.
- 벤치마킹 B13~B15 추가.

### v19 변경 (144차)
- 기록 v18: PR #43 → main 7ce926b. 코드 기준 커밋 9ab0b67 그대로.
- 사용자 지적(144차): 실패 이메일은 안정성 장치가 아니다. 자비스 목적에 맞는 무인 안정 구동을 기준으로 판단한다.
- 안정 구동 기준(판단): 정확성(거래일마다 올바른 기준일로 한 번), 완결성(빠진 날을 사람 없이 메움), 적시성, 자가 회복(부품 고장 시 지금 수준 아래로 내려가지 않음), 드러남(대시보드에 데이터셋별 기준일로 표시).
- E26: 143차의 '실패 이메일 필수'는 사람 대응을 안정성 장치로 둔 잘못된 판단. PAT 만료·작업 비활성처럼 사람이 고쳐야 하는 고장 경로를 줄이는 쪽으로 바꾼다.
- E27: 143차 D1-1은 워크플로 간 push 충돌을 빠뜨렸다. Daily 외 7개는 push 재시도가 없다(F51). 워크플로별 concurrency는 서로 다른 워크플로의 동시 push를 막지 못하고, 공통 그룹은 대기 run을 취소하므로(B9) 쓰지 않는다.
- D1 재구성: 시각 실행에서 상태 맞추기로(B16). D1-1 가드·concurrency·push 재시도, D1-2 system_health reconciler 확장(데이터셋별 기준일 비교, 오래된 것만 dispatch, 재시도 간격·하루 상한, risk_monitor 장중 15분, 상태 변화 시만 커밋), D1-3 외부 tick 1개(cron-job.org 15분 → system_health). 143차 Q2(외부에서 6개 직접 호출)는 폐기. GitHub schedule은 백업으로만 둔다.
- GitHub schedule 문제는 만성(F51: risk_monitor 10월 중순부터 약 6%, build_dart_corp_map 9~11월 2.5~3.8h 지연). 12-02 장애 시각과 Daily·build_dart_corp_map 이상이 겹침(B18).
- 벤치마킹 B16~B18 추가.

### v20 변경 (145차)
- 기록 v19: PR #44 → main 442a7aa. 코드 기준 커밋 9ab0b67 그대로.
- 사용자 결정(145차): D1-3 PAT 무기한(범위는 이 저장소 Actions 쓰기만), D2=C1. 결정 대기 없음. PAT는 D1-2 merge 전에는 만들지 않는다(가드 없이 tick을 붙이면 데이터가 오래된 동안 Daily가 15분마다 다시 실행될 수 있음).
- 가드 원칙(판단): 최신 main의 출력 날짜 키가 대상 거래일 이상이라고 확실할 때만 건너뛴다. 판단할 수 없거나 오류면 실행한다(지금보다 나빠지지 않음). 상태는 run을 실행시킨 시점의 커밋이 아니라 최신 main에서 읽는다. 가드는 별도 job으로 둔다(B19).
- 중복 실행 경로가 schedule만이 아님: Daily 최근 6건 중 push 5건, 코드 변경 없음(F52). push 이벤트를 가드가 통과시킬지 막을지는 EF로 정한다.
- ETF 랭킹 data_as_of가 장중 생성일과 같음(F52). 실행일인지 장중 가격인지 EF에서 확인(장중 가격이면 정확성 문제).
- risk_monitor는 일봉 소스(F52). 15분 보장은 장중 당일 행 갱신 여부를 확인한 뒤 정한다.
- reconciler 시도 기록은 system_health.json이 아닌 전용 상태 파일에 둔다(system_health.json은 Daily도 씀, 추정).
- 순서: EF 추가, W9를 D1-2 앞으로(같은 system_health.py, reconciler가 쓸 신선도 기준을 먼저 통일). B19·B20 추가.

### v21 변경 (146차)
- 기록 v20: PR #45 → main 801e06a. 이 차수 PR(ci/d1-1-guard)로 코드 기준 커밋이 9ab0b67에서 바뀐다(merge 커밋은 147차에 기입).
- D1-1 구현: ci/run_guard.py(schedule 이벤트만 판단, 최신 main의 출력 날짜가 대상 이상이라고 확실할 때만 건너뜀, 판단 불가·오류면 실행, 가드 job이 실패해도 본 job 실행), ci/push_with_retry.sh(같은 브랜치에 pull -X ours 뒤 push, 5회 지수 백오프), 7개 워크플로 가드 job, 워크플로별 concurrency(cancel false), Daily 외 push 재시도, 주식 마스터·dart_corp_map timeout 45분, tests/test_run_guard.py.
- 범위 변경(판단): push(코드 변경)·workflow_dispatch(수동·복구)는 항상 실행하므로 force 입력은 넣지 않는다. 복구 dispatch 횟수 제한은 D1-2 reconciler가 맡는다.
- E28(정정): 143~145차의 'risk_monitor 장중 밖 종료'는 실제로 나오던 결과 14/15건(장외 실행)을 없애는 설계였다. '장중이면 실행, 장 마감 뒤에는 거래일마다 최종 1회'로 바꾼다.
- E29(정정): 145차에 Daily push run 출처를 미확인으로 적었으나 12-15 16:11 run은 PR #34 merge(9ab0b67) 자체였다. run sha를 대조하지 않았다.
- E30: (150차) 진행 중인 run의 가드 로그를 gh run view --log로 읽으려 해 [가드] 줄을 못 찍음(run 전체가 끝나야 로그를 줌).
- E31: (151~152차) gh api .../actions/jobs/{job_id}/logs는 로그에 터미널 escape 문자가 있다며 출력을 거부(종료 코드 1). 이후 가드 로그는 gh run view --job {job_id} --log로 읽는다.
- E32: (146차 설계, 153차 발견) 가드가 Daily·주식 마스터 대상일을 공개 시각(PUBLISH_HOUR_KST=11) 기준으로 잡아 11시 전에는 이틀 전 거래일이 대상이 됨. Daily 09:30 정시 schedule run이 직전 거래일 자료를 받지 못하고 건너뛰게 되어 가드가 없을 때보다 나빠짐(145차 원칙 위반). D1-1a에서 마지막으로 마감한 거래일 기준으로 고치고, 공개 시각 기준은 D1-2 지연 판단에만 쓴다. 순서는 사용자 결정 안 A(기록 순서 유지, D1-1a를 작업 표 2a로 추가).
- E33: (157차) EJ-s에서 Windows PowerShell 5.1 ConvertFrom-Json이 JSON 배열을 배열 하나로 내보내는데 @()로 감싸 원소 1개짜리 배열이 되어 날짜 Parse 실패. 결과를 변수에 받은 뒤 다시 풀어 쓴다.
- E34: (154차) gh run view --job {job_id} --log를 돌려 본 적 없다고 잘못 적음. 실제로는 EG4 1단계에서 이 방법으로 [가드] 줄을 읽었음(155차 정정).
- E35 (188~190차) F9(키 등록)·F4(지수시세 활용 승인)·F5(13시 갱신)를 먼저 찾지 않고 키 적용 여부를 확인할 수 없다고 답하거나 활용 신청 여부를 새로 확인한 것처럼 적음(R10·R13, E3·E8 재발)
- E36 (189~194차) 작업 전에 기록 전체를 읽지 않음(0장 8줄). 0단계에서 기록 버전만 확인하고 바뀐 파일·main 최신화를 빠뜨림(R8, 로컬 behind 36). 공공데이터 실제 요청이 든 스크립트를 읽기 전용으로만 소개함(R6). 0장 8줄과 같은 내용을 새 R로 넣자고 제안함(193차). 고점 기간을 함수 본문 확인 전에 2개월로 적음(0장 15줄, 194차)
- E37 (189~192차) 189차 Read-Host -AsSecureString에 Ctrl+V → 1글자 입력, 401. 191차 수정 줄만 조각으로 안내 → 따로 실행되어 빈 출력. 192차 키를 복사한 뒤 스크립트를 복사하게 안내 → 클립보드의 1677자가 키로 전송, 403(길이 검사는 20자 미만만 막음). 잘못된 키로 401·403 모두 나온다
- ETF 랭킹 장중 부분 일봉(F53): 가드가 schedule 장중 도착을 건너뛰고 장중 생성분은 완료로 보지 않는다. D1-2 전까지는 갱신이 줄 수 있다(부분 데이터보다 낫다고 판단).
- 출력 전달: 146차부터 스크립트 출력은 %TEMP% 로그와 클립보드로 남긴다(콘솔 앞부분 잘림 대응).

### v25 변경 (257차)
- 사용자 결정(252차, 251차 제안 수용): 1 가 = EH는 backtest·dart_corp_map 외 5개 기준으로 완료, backtest(12-21)·dart_corp_map(01-02)은 날짜 조건 확인 / 2 나 = 보유종목 화면에 저장 가격(snapshot) 기준일 표시 / 3 = docs/index.html 640·ui-validation.yml 130은 W9에 넣고 1128·1130 "?"는 W9 뒤 별도 PR / 4 다 = "정상"으로 시작하는 상태와 "분석 유니버스 확인 필요"는 최신성 경고에서 뺀다 / 5 가 = KRX_HOLIDAYS 목록 끝 30일 전(2027-01-10)부터 경고
- 사용자 지시(253차): 자동 수집·분석·안정 구동과 함께 데이터 신선도(최신 데이터 유지)를 목적 수행 기준으로 삼는다. 결정 2를 "저장 가격 기준일 + 기대 거래일보다 이전이면 오래됨 표시"로 보강(W9로 portfolio_snapshot 점검을 빼면 화면이 유일한 신호, portfolio_analysis.yml은 workflow_dispatch만)
- 사용자 지시(256차): 기록을 확인하고 작업하며, 기록할 내용이 생기면 수시로 갱신한다(R25)
- W9 설계(252~255차): 경고 판정은 system_health의 is_warning_status 하나로 하고 결과(freshness_warnings·calendar_warning)를 system_health.json에 쓴다. Daily는 system_health를 subprocess로 돌린 뒤 그 결과만 읽는다(예전 형식이면 status로 대신). 패치는 원문 문자열이 정확히 1곳 일치할 때만 바꾸고, 모든 검사를 통과한 뒤에만 파일을 쓴다

## 6. 결정 대기 (여기에만 적고, 상태가 바뀔 때만 언급한다)
- D1 스케줄러: 해소. D1-1·D1-2·D1-3로 나눠 작업 표 2·6·7번에서 진행(순서 변경 이력 v18~v20, 145차 결정). v25에서 정리
- D3 (196차) risk_score 기준가·고점. (a) 직전 거래일 행이 빠졌을 때: 후보 1 change_pct 미확정 표시, 후보 3 장 마감 뒤 확정 종가 보관, 후보 6 지수시세 API로 검증·교정(W11). 후보 2·4·5는 내용을 기록에서 확인하지 못함. (b) 낙폭 고점을 최근 20거래일(F58)로 둘지 연중 등 다른 기간으로 바꿀지 (F57·F58) → 274차: (a)의 판정 쪽은 D5 가로 처리(누락을 경고로 드러냄, F67·F68). 데이터 교정(후보 6)은 W11, 지수시세 API 실제 호출 여부는 사용자 답 대기
- D4 (257차, 258차 수정) 화면 신선도 판정(index.html 640줄): status가 정상인 최신 파일도 freshness_status가 "확인불가(수집시각 없음)"이면 stale이 되어 747줄 "원천 데이터 확인 필요"가 늘 뜬다(F62·F65). 가: 생성 코드마다 fetched_at 기록. 나: 640줄 stale 조건에서 "확인불가(수집시각 없음)"만 빼고 "오래됨"·"확인불가(미래 수집시각)"는 유지. 다: FETCH_TIME_FIELDS에 timestamp 추가. 제안은 나(257차 제안 다를 F65로 변경, E41). 사용자 답 대기. → 272차 사용자 결정: 나(화면 640줄 stale 조건에서 확인불가(수집시각 없음)만 뺌). W9 PR(feat/w9-freshness-d5)에 반영
- D5 (271차) 자가검증 기대 거래일(KRX 공개 시각 기준)이 Yahoo 출처 risk_score에도 쓰여 주말·월요일 오전의 직전 거래일 누락을 못 잡음(F68). 가: risk_score만 파일 생성 시각의 마지막 마감 거래일(run_guard last_closed, 15:40) 기준으로 지연(마감 거래일 미반영) 판정, 경고만·재실행 안 함 / 나: W11 데이터 교정만 / 다: 기록만 → 272차 사용자 결정: 가. 273차에 별도 PR 대신 W9 PR에 합침 (B24·B25) → 313차: W11 B'로 '재실행 안 함'을 바꿈. 직전 거래일 KOSPI가 빠지면 Daily 가드가 다시 실행(지연 판정은 그대로, F85·F86)
- W14-1b(330차 사용자 답, 332~335차 완료): 2020-01-02~2026-12-22 수집 완료(F101). Release etf-history-v1, 파일 목록·sha256은 data/etf_history_archive_manifest.json. 분석은 etf_history_reader.py로 휴장일(그날 전종목 거래대금 합 0)을 빼고 읽음. 이어서 W14-1 현재 점수의 과거 분포 측정
- D6 (330차) 보유 알림 2건(12-22 18:11 KST 발송 성공 로그, F99) 미수신: 331차 사용자 지시로 조사 중단(알림에 골몰하지 말고 핵심 문제 개선을 집행). 다른 알림은 같은 날 여러 번 수신(사용자). 원인 미확인(후보: webpush ttl 기본 0, B41). 다시 문제가 될 때만 연다

## 7. 다음 작업
- 다음 작업은 10장 작업 표가 정한다(R20). 이 장에는 따로 적지 않는다(261차, 오래된 3줄 삭제)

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

### v5 추가 (129차)
- E12 (127차): 자동 전환은 F11(PR #20, becc2d7)에 이미 기록돼 있었는데, 새로 확인할 일처럼 답했다. 사용자가 "자동전환 이미 반영하지 않았어?"라고 되물었다. → R13
- E13 (127차): daily_data_pipeline.py 50~52줄 로그인이 try 밖이라서 실패하면 Daily가 멈춘다고 적었다. 실제로는 49~61줄 try 안에 있고, 실패하면 비로그인으로 진행한다(F16). 4장을 정정했다.
- R13: 질문에 답하기 전에 2장(F)에서 먼저 찾는다. 이미 있으면 그 사실을 먼저 말하고, 남은 빈틈만 구분해 적는다.

### v6 추가 (130차)
- E14 (129차 DP 7·8번): gh의 JSON 배열을 PowerShell 5.1 ConvertFrom-Json이 한 덩어리로 돌려줘서 Kst 변환 오류가 났고, W7·schedule 확인이 실행되지 않았다. → R14
- R14: gh 출력 JSON 목록은 `ConvertFrom-Json | ForEach-Object { $_ }`로 풀어서 쓴다.

- E15 (129~131차): W6을 '기대 거래일과 date_used가 다르면 경고'라는 새 작업으로 정의하면서 R11(이미 있는 기능 확인)을 하지 않았다. system_health.py에 기대 거래일·신선도 판정이 이미 있었다(F24).
- E16 (131차): DR 3번이 로그를 묶음마다 8줄로 잘라 Traceback 본문을 보지 못했다.
- R15: 로그에서 Traceback이 나오면 앞뒤 줄을 함께 출력하고, 그 내용을 보기 전에는 run을 '정상'으로 적지 않는다.

- E17 (130차, PR #31): W3(a)가 KRX 0건 경로에서 포털 예외를 호출 쪽으로 그대로 내보내게 만들었다. 0건은 오전 실행마다 생기는 정상 상황이라, W3(a) 전에는 없던 PDF 구성자료 갱신 실패가 생겼다(F27). 새 테스트 11개에 'KRX 0건 + 포털 예외' 경우가 없었다.
- R16: 대체 경로를 추가할 때는 '대체 경로가 실패하면 원래 결과로 돌아간다'를 테스트로 확인한다. 대체 경로 때문에 원래 동작보다 나빠지면 안 된다.



### v25 추가 (257차)
- E14 반복(251차): PowerShell 5.1 ConvertFrom-Json의 배열 처리를 다시 고려하지 않았다. 새 E 번호를 주지 않는다 → R14
- E38 (254차, C42): 패치 안전장치가 stale을 단어 단위로 세어 주석(daily_data_pipeline.py 308)과 오류 문구(360)까지 남은 변수로 판정해 멈췄다. 254차는 그 출력을 보지 않고 "교체 범위를 잘못 잡았다"고 추정했고, C44에서 범위(405~407)가 맞았음이 확인됐다 → R26
- E39 (255차, C46): "_health_warnings(health) 사용 2곳" 개수 검사에 정의 줄(def)이 들어가 3곳이 된 것으로 보인다(추정). 실패 문구에 실제 개수와 줄이 없어 확정하지 못했다 → R26
- E40 (254~255차): W11 날짜 조건(12-18 08:40 관찰)을 시각이 지난 뒤에도 처리하지 않았다(R20 위반). 256차 기록 확인에서 발견 → R27
- E41 (257차): D4 다를 "쓴 시각이 있는 파일은 실제 경과 시간으로 판정된다"고 제안했으나, date_field 점검에는 max_age_hours가 없어 경과 시간 판정이 생기지 않고(data_freshness.py 53) 기존 시험(test_data_freshness 30~36)은 timestamp를 수집시각으로 보지 않게 고정돼 있었다. 판정식·시험을 보기 전에 효과를 단정했다(F65). → R11
- E42 (256~261차): 스크립트 출력 결함. C54 VC 줄에 개수 변수가 찍히지 않았고, C56 DP 조회가 1~60줄만 받아 W9 대상 318~323·405~407을 놓쳤고, C58 기록 보충이 `7장 옛 첫 줄 1곳 (기대 0)`으로 멈췄을 때 그 줄 위치를 출력하지 않았다(R26 위반). C60부터 검사 항목마다 개수와 일치 줄을 함께 출력하고, 지울 옛 줄은 줄 전체 일치로 센다
- E43 (259차): D1-3이 PR #48로 끝났다고 판단했으나 작업 표 D1-3 상태는 `진행`이었다(1층 외부 tick·PAT는 D1-2 merge 뒤). 다음 작업이 W9라는 결론은 같다
- E44 (260~261차): C54의 `no checks reported` 한 줄만 보고 PR #50에 검사가 없다고 판단했다. C58-d 브랜치 run 목록에서 9 run 모두 success였다(F66). 검사 유무는 브랜치 run 목록으로 교차 확인한다
- E45 (266~273차): 사용자가 266차에 W9 패치(C64) 실행을 요청했으나 264차 블록을 다시 주지 않고 '고치지 않고 그대로 실행'만 5차례 안내했고, 그 사이 읽기 전용 조회 M51~M60을 6번 내며 조회마다 새 질문을 만들었다. 실제 코드 수정은 273차 F1까지 0회. 사용자 지적(273차 '겉도는 반복작업'). → R29
- E46 (266~268차): 조회 스크립트 결함. jq 식 안의 큰따옴표가 PowerShell 5.1에서 깨짐(M50, 대화 가칭 E45). 중첩 JSON을 { }로 출력(M52, 가칭 E47, M54부터 ConvertTo-Json -Depth로 해결)
- E47 (268·271차): 시각 조건을 놓침. 12-21 08:40 W11 관찰을 그 시각에 하지 못하고 git 이력으로 사후 확인(가칭 E46). M58을 Daily schedule(09:37) 전인 09:27에 실행하게 안내해 당일 결과를 얻지 못함(가칭 E48)
- E48 (273차): F1을 D5 코드 PR까지 한 번에 진행하게 짜면서 2장 B 행을 먼저 남기지 않음(R22 위반). 274차 v26에서 merge 전에 B24·B25 보충
- E49 (274차): 이전 스크립트 6개(M54·M52·M51·M50·C64·C62)의 끝부분이 잘린 채 한꺼번에 붙여 넣어짐(M51은 닫히지 않은 문자열, C64는 닫히지 않은 괄호에서 끊김). 콘솔이 >> 연속 입력으로 받았고 출력은 C62만 나옴. 변경 파일 0으로 상태 변화 없음. → R28
- E50 (273차): F1에 "dispatch·KRX 요청 안 함"이라고 적었으나 브랜치 push가 실행할 워크플로를 확인하지 않음. Daily yml 5줄 branches에 "feat/**"가 있고 F1이 Daily paths의 daily_data_pipeline.py를 바꿔 브랜치 Daily가 data 커밋을 올림(F71)
- E51 (274차): R1 PS 줄에 origin 8261742와 HEAD 3acfd2b가 다르게 찍혔는데 멈춤 조건에 넣지 않아 기록 commit 뒤 push 단계에서 거부됨
- E52 (275차): R3의 줄 위치 함수가 Write-Output 로그를 반환값과 함께 내보내 위치가 배열이 됨. 비교와 InsertRange가 실패해 기록 단계가 중단됨(파일은 쓰지 않음)
- E53 (276차): R5의 작업 표 W9 행 검사가 2곳 일치로 멈춤. 검사 범위를 작업 표로 한정하지 않았고, 실패 때 일치한 줄 번호와 내용을 출력하지 않아 한 차수를 더 씀
- E54 (282~283차): 쓰기 스크립트 R10이 실행 중 D6 결정을 Read-Host로 받게 만듦. 한글 입력(IME)과 Ctrl+V 붙여넣기(^V로 찍힘) 모두 빈 값이 되어 두 번 중단(쓰기 없음). 282차 우회 방법(클립보드)을 이 환경에서 확인하지 않고 줌
- E55 (284차): R9에서 risk_score.yml 트리거만 조회하고 쓰기 워크플로 전체의 push 트리거를 조회하지 않음. R10 TR이 branches만 보고 paths를 보지 않아 build_etf_master_list.yml을 실행으로 오판했고, commit 뒤에야 멈춰 한 차수를 더 씀(push 전, 원격 변경 없음)
- E56 (285~286차): 큰따옴표 문자열에서 $변수 바로 뒤 한글이 변수 이름으로 읽혀 빈칸이 되는 문제를 RH 줄 1곳만 고침. 같은 형태 3줄(PF data/ 개수, CK 조회 횟수, MD Daily 개수)이 빈칸으로 찍혀 R12로 다시 확인. 286차에 CK 괄호 안 종료 코드 설명(0 통과, 8 진행 중)을 개수로 잘못 읽음
- E57 (288~289차): 287차 R13의 TR Python 코드 변수 $TRP와 경로 변수 $trp가 대소문자만 달라 PowerShell에서 같은 변수가 됨. 경로가 코드를 덮어써 tr.py가 48바이트(경로 한 줄)로 저장되고 commit 뒤 TR 단계에서 실패. TR Python을 미리 따로 실행·문법 검사하지 않음. 원격 변경은 없었고 R13b로 두 곳만 $TRCODE로 바꿔 다시 실행(PR #54)
- E58 (296차) R19b 41줄 ( ) 안에 세미콜론으로 두 문장을 넣어 구문 오류. 실행 전 구문 검사를 하지 않음
- E59 (295~296차) R19 출력이 두 번째 실행 결과일 가능성을 보지 않고 R19 밖에서 작성됐다고 추정해 조회 스크립트 2개(R19b·R19b2)를 더 냄
- E60 (298~300차) D1-2 설계 전 조회를 3번(DQ1~DQ3) 나눠 냄. tick 빈도 부족은 DQ1에서 이미 보였는데 수정에 필요 없는 조회(누가 tick을 실행했는지)와 질문을 더하고, 145차에 결정된 D1-3을 다시 결정 요청함. 사용자 지시(301차): 안정 구동에 필요한 수정을 즉시 하고 같은 작업 반복을 멈출 것
- E61 (301~303차) tick이 이미 있는데 PAT 발급·cron-job.org 설정을 사용자에게 요구함(301차). 쓰기 스크립트가 기록 버전과 B 표 칸 수를 원문 확인 없이 고정값으로 기대해 두 번 중단(DW2 버전 31, DW3 칸 3·4) → R39
- E62 (305차) DQ4가 gh run list JSON을 PS 5.1에서 펼치지 않고 처리(기존 규칙 "JSON은 펼친 뒤 셈" 위반)해 createdAt 배열을 DateTime으로 바꾸다 오류, RN 시각이 잘못 나옴(run id·event·결론은 정상으로 읽힘). 이후 스크립트는 ConvertFrom-Json 결과를 변수에 담아 foreach 문으로 펼친다
- E63 (307차) DW6가 개수 4곳(변경 파일·index market_session·index 줄 수·기록 줄 수)을 빈 값으로 출력하고도 검사를 통과시켰고, F10의 PR #60 확인에서 F10 원문을 보이지 않은 채 중단함. 원인(309차 확인): 큰따옴표 문자열에서 $변수 바로 뒤에 한글이 오면 한글까지 변수 이름으로 읽혀 빈 값이 됨. DW7도 같은 원인으로 빈 칸을 출력함(numstat·DF·PR 검사는 정상) → R40. DW7은 개수를 빈 줄을 뺀 배열로 세고, F10은 커밋 해시로 확인하며 끝부분을 출력함(R39)
- E64 (311~313차) W11 결정 위임(311차)·B안(312차)·B'안(313차)과 사용자 목적 문장을 기록에 남기지 않은 채 조회(DQ6~DQ8)를 세 번 이어감. 313차에는 B'가 판단 결과까지 갱신한다고 설명했으나 DQ8에서 시장 위험 점수가 ETF 판단에 쓰이지 않음을 확인함(F85). → R41
- E65 (315~317차) W11 B'를 설계할 때 Daily 재실행이 risk_score 단계까지 가는지(daily_data_pipeline 306~348 조기 종료 분기)를 원문으로 확인하지 않음. 11:13 재실행은 효과가 없었고 상태 파일과 저장 데이터 일관성을 나쁘게 바꿈(F90). 316차에는 알림 개선을 기준일·반대 근거로만 적어 핵심인 판정 근거를 빠뜨림(317차 사용자 지적)
- E66 (320차) 320차 답변에 '화면 판단의 상위 5개는 지금 알림 5개와 같은 종목'이라고 적었으나, DW13 비교는 알림 5개의 화면 판단이 매수 검토인지만 본 것이고 점수순 상위는 확인하지 않았음. DW15에서 점수순 상위가 다른 종목임을 확인(F93). 미리보기는 실제 선정 규칙으로 계산한 결과만 적는다
- E67 (322~323차) DW17이 개수 몇 곳(변경 파일·기록 줄 수·통과 아님·F94)을 빈 값으로 출력. merge 조건의 '통과 아님' 개수가 빈 값이라 실패 검사가 있어도 통과로 판단됐을 수 있음(추정, 실제 검사 3개는 pass). 개수는 @(...).Count로 센다
- E68 (322~323차) holdings.json에 수량·평단·매수일이 이미 있는데 '티커만 등록'을 제안했고, 보유 판정 알림을 매수 상위 10 알림과 묶어 W14 뒤로 미룸. 원인을 '보유 정보 없음'으로 설명함(실제는 main 1094~1095 고정값, a1846ae 의도한 설계). 324차 사용자 지적
- E69 (322~323차) '작은 ETF가 구조적으로 상위에 오른다'고 측정 없이 설명함. DW18에서 전체 규모 편향은 약하고(순위상관 0.061) 맨 위쪽만 작은 쪽 쏠림(F95)
- E70 (324차) DW18이 시작할 때 기록 버전과 작업 행을 출력하지 않음(R41 위반)
- E71 (325차) KRX Open API 01-29를 W14-1 기한으로 내세우고 공공데이터포털 전환 여부를 묻겠다고 함. 기록에 F4(포털 5종 승인)·W5(포털 기본 전환)·W6가, 코드에 KRX 실패 시 포털 대체(PR #20 becc2d7)가 이미 있었음. 326차 사용자 지적: 기간은 사용자가 연장, 포털 전환은 이미 기록에 있음
- E72 (325차) DW19가 새 규칙 번호를 R43으로 고정했으나 기록에 R43이 이미 있었음(F91 언급). 마지막 번호를 기록에서 읽지 않음. 가드가 쓰기 전에 중단
- E73 (327~328차) 첫 보유 알림을 "다음 Daily가 판단을 만들 때(12-23 오전 예상)"라고 안내함. PR #72가 daily_data_pipeline.yml·daily_data_pipeline.py를 바꿔 merge 자체가 Daily 실행을 만든다(yml 트리거 paths, run_guard는 push를 항상 실행)는 점을 R42대로 확인하지 않음. DW22의 Daily 캐시(run 51018609992, 09:11Z)와 상장 기본정보 collected_at 09:10Z가 merge 직후 실행을 가리킴. 실제 발송은 DW23-c로 확인
- E74 (329차) 상장폐지 ETF의 상장일·기초지수를 따로 얻어야 한다고 '확인하지 못한 것'에 적음. 일별 전종목 응답에 기초지수명이 있고(F98), 상장 기간은 2020-01-02 이후 첫 등장일로 셀 수 있어 별도 자료가 필요 없었음. 330차 사용자 지적
- E75 (330차) 사용자가 "안 왔어"라고 한 보유 알림 2건을 D6(알림 전체 문제)로 키우고 기기·이력 질문 2개를 냄. 331차 사용자 지적: 알림은 오늘도 몇 번 받았음, 알림에 골몰하지 말고 핵심 문제(W14) 개선을 집행할 것
- E76 (331~334차) Windows PowerShell 5.1 동작 차이를 놓친 스크립트 오류: DW25 723줄 --jq 식 안의 큰따옴표로 인자가 쪼개져(accepts at most 1 arg(s), received 2) merge 전에 중단(merge는 DW26에서 함). DW26 132줄 ConvertFrom-Json 배열을 괄호 없이 Where-Object에 넘겨 같은 오류가 반복되고 run 대기 확인이 멈춤(수집은 정상 완료). DW26·DW28이 개수 몇 곳(변경 파일, 검사 그 밖, 내려받은 파일)을 빈 값으로 출력함. 333차에 @()로 세겠다고 한 뒤 DW28에서 지키지 않음. 실제 검사는 모두 pass였음 → R45
- E77 (331~334차) 휴장일 응답을 확인하지 않고 0행인 날을 휴장일로 보는 가정(F19)으로 수집 결과 해석을 안내함. DW27에서 0행 0일을 보고 의심했고, DW28에서 KRX가 휴장일에도 거래대금 0인 전종목 행을 준다는 것을 확인(F101). 분석은 etf_history_reader.py로 휴장일을 뺌
- E78 (337~344차) 순설정 불일치를 조회만 7차례(DW32~DW38) 이어 가며 기록 PR을 내지 않음(R41 위반). DW34~DW37은 시작할 때 기록 상태를 출력하지 않음(R44 위반). 가설 정정: 빈 값을 0으로 채운다(341차, 틀림), 장중 수집(342차, 틀림), 12-18 09:33 run에서 12-18 미게시(343차, 로그는 20261217 미게시), 12-17 값은 12-18 09:34에 받았다·12-18은 목요일(344차, 틀림, 금요일). 343차에 주문 금액 '3천~5천원'을 '3천만~5천만원'으로 가정해 계산함(사용자 확인 대기)

## 9. 변경 이력
- v1 2026-12-15: 대화 119~123차까지의 내용으로 생성
- v2 2026-12-15 (124차): DK·DJ 결과 반영. F9, F10, 응답 항목·필드 대응, Open API 위치·워크플로 10개·cron·기준일 함수, E8, R10
- v3 2026-12-15 (125차): DL 결과 반영. F11(포털 대체 경로), F12(107줄 원인), F13(캐시 미저장 직접 원인), W3 재정의, E9, R11
- v4 2026-12-15 (126차): DM·DN 1번 결과 반영. F11 보강(주소 상수 2개·auto 모드·키 전달 7개), F12 보강(익명 세션 함수 존재), F13 원인 확정과 .gitignore 수정, F14, 3장 상장주식수 판단 정정·ISU_CD 확인 항목, 4장 기준일 함수·Daily 저장 단계, W1·W2·W3·W7 갱신, E10, R12

- v5 (2026-12-15, 129차): 0장 규칙 2개 추가, F10에 PR #29, F15~F18 추가, 3장 해소 표시, 4장 E13 정정, 5장 v5 작업 정의, 8장 E12·E13·R13, '이어서 할 작업' 장 신설

- v6 (2026-12-15, 130차): W1·W3(a)(b) 코드 PR, F19~F21, 3장 해소 표시, 5장 v6 변경, 8장 E14·R14, 10장 갱신
- v7 (132차): PR #32 → 0f12f7c. 내용은 5장 "v7 변경" (v25에서 소급, F10)
- v8 (133차): PR #33 → 8091010. 내용은 5장 "v8 변경" (v25에서 소급, F10)
- v9 (134차): PR #34 → 9ab0b67, W8 코드와 같은 PR. 내용은 5장 "v9 변경" (v25에서 소급, F10)
- v10 (135차): PR #35 → d820caa. 내용은 5장 "v10 변경" (v25에서 소급, F10)
- v11 (136차): PR #36 → af7c29c. 내용은 5장 "v11 변경" (v25에서 소급, F10)
- v12 (137차): PR #37 → 52250a3. 내용은 5장 "v12 변경" (v25에서 소급, F10)
- v13 (138차): PR #38 → 3df05e6. 내용은 5장 "v13 변경" (v25에서 소급, F10)
- v14 (139차): PR #39 → bec5ec5. 내용은 5장 "v14 변경" (v25에서 소급, F10)
- v15 (140차): PR #40 → de2ceb7. 내용은 5장 "v15 변경" (v25에서 소급, F10)
- v16 (141차): PR #41 → 23fc821. 내용은 5장 "v16 변경" (v25에서 소급, F10)
- v17 (142차): PR #42 → 78b6470. 내용은 5장 "v17 변경" (v25에서 소급, F10)
- v18 (143차): PR #43 → 7ce926b. 내용은 5장 "v18 변경" (v25에서 소급, F10)
- v19 (144차): PR #44 → 442a7aa. 내용은 5장 "v19 변경" (v25에서 소급, F10)
- v20 (145차): PR #45 → 801e06a. 내용은 5장 "v20 변경" (v25에서 소급, F10)
- v21 (146차): PR #46 → 9e49fe1, D1-1 코드와 같은 PR. 내용은 5장 "v21 변경" (v25에서 소급, F10)
- v22 (154차): PR #47 → 2eb9b23, D1-1a 코드와 같은 PR. 내용은 순서 변경 이력 v22 (v25에서 소급, F10)
- v23 (158차): PR #48 → b0e0ffd, 제목 ci(D1-3): tick으로 늦거나 빠진 schedule run 메우기 + cron 분  …. 내용은 순서 변경 이력 v23 (v25에서 소급, F10)
- v24 2026-12-17 (196차): F56(로컬 키)·F57(지수시세 API)·F58(risk_score 기준가·고점), E35~E37, R24, D3(6장), W11(작업 표 15번), F10에 PR #46~#48, 머리말 마지막 갱신, 10장 결정 대기 줄. 남은 정리(WR2, 원문 출력 뒤): 9장 v7~v23, 순서 변경 이력 v22·v23, 6장 D1 줄, 7장, 작업 표 A' 순서(F55)
- v25 2026-12-18 (257차): 머리말(코드 기준 커밋 b0e0ffd), 5장 v25 변경(252차 결정 1~5, 신선도 기준, W9 설계), 6장 D1 정리·D4, 8장 v25 추가(E14 반복, E38~E40), F59~F64, B23, R25~R27, 작업 표 EH·W9·W11, 순서 변경 이력 v22·v23(소급)·v25, 9장 v7~v23(소급), 10장 기한·결정 대기 줄. 남은 정리: 7장(원문 미확인, 261차 정리). 258차 보충 커밋: D4 제안 다→나(F65), E41. 259차 보충: W8 완료(C52). 261차 보충: 7장 정리, F66, E42~E44.
- v26 2026-12-21 (274차): 머리말, F67~F70, B24~B26, E45~E49(대화 가칭 E45~E48 포함), R28~R30, 6장 D3·D4 보충·D5 추가, 결정 대기 줄, 작업 표 EH·W9·W11, 순서 변경 이력 v26 / 275~277차 보충: F71·F72, B27, E50~E53, R31, 작업 표 W12·W13, 순서 변경 이력 v26(275~276차)
- v27 2026-12-21 (278차): 머리말(버전 27, 코드 기준 커밋 0e18afe), F10에 PR #51, F73(W9 merge·main Daily 실측), F74(W12 안 2), B28, R32, 작업 표 W9 완료·W12 PR. W12 merge 번호는 v28에서 기입
- v28 2026-12-21 (279~281차): 머리말(버전 28, 코드 기준 커밋 09587e1), F75(W12 merge 뒤 Daily, 오늘 Daily 누락은 가드 건너뜀, risk_score.yml 트리거, W11 08:40 관찰), F76(W13 범위, D6 가), B29, 작업 표 W12 완료·W13 PR. W13 merge 번호는 v29에서 기입
- v29 2026-12-21 (282~287차): 머리말(버전 29, 코드 기준 커밋 e4001ba), F10에 PR #52·#53, F77(W13 merge 결과·TR 오판·빈칸 출력), B27 ① 수정, E54~E56, R33·R34, 작업 표 W13 완료·W14 추가(5c)·W11 시작 조건, 순서 변경 이력 v29
- v30 2026-12-21 (288~293차): 머리말(버전 30, 코드 기준 커밋 e257503), F10에 PR #54·#55, F78(W14 결과·krx_etf_reference_live_check 발견), B30, E57, R35·R36, 작업 표 W14 완료·W14a 추가(5d), 순서 변경 이력 v30
- v31 2026-12-21 (294~295차): 머리말(버전 31, 코드 기준 커밋 c77ab3e), F10에 PR #56·#57, F79(W14a 결과·pull_request paths 차이·예전 브랜치 yml), B31(workflow_dispatch 실행 조건), 작업 표 W14a 완료
- v32 2026-12-21 (296~301차): F80, E58~E60, R35 확장, R37·R38, 작업 표 D1-2 완료 처리·D1-2b(7a) 추가·D1-3 시작 조건과 대상(tick.yml), 순서 변경 이력 v32, F10에 PR #58, 머리말
- v33 2026-12-21 (302~304차): D1-3 tick.yml 자체 반복(작업 표 7번), F81, B32, E61, R39, F10에 PR #59, 순서 변경 이력 v33, 머리말
- v34 2026-12-21 (305~306차): D1-2b 코드 PR(system_health 확인 전용, ETF 랭킹 조회 종료일 마감 기준, risk_monitor market_session), F82, B33, E62, F10에 PR #60, 작업 표 D1-3·D1-2b 상태, 머리말
- v35 2026-12-22 (307~308차): D1-2b 대시보드 표시(가격변동 경보 market_session), F83, E63, F10에 PR #60·#61 확인, 작업 표 7a 완료, 머리말
- v36 2026-12-22 (309~310차): W10-1 검증 사전 등록 문서(docs/JARVIS_W10_PREREGISTRATION.md), 작업 표 8번 완료, F84, R40, E63 원인, v35 날짜(12-21 → 12-22), F10에 PR #62, 머리말
- v37 2026-12-22 (311~314차): W11을 B'로 결정(313차, 사용자 위임)하고 작업 표 15번 갱신, W10-2 시작 조건에 W11 추가(순서 변경), D5 가 '재실행 안 함' 변경, F85(DQ6~DQ8), F86(사용자 목적), E64, R41(기록 우선), F10에 PR #63, 머리말
- v38 2026-12-22 (315차): W11 B' 코드 — ci/run_guard.py d_daily에 risk_score market_data_as_of ≥ 마지막 마감 거래일 조건(RISK_FILE), tests/test_run_guard.py test_daily 시험 추가(12-22·12-19 사례, 값·파일 없음은 실행), etf_discovery.py 매수후보 알림을 같은 KST 날짜·종목명 1회로 제한(notification_log). F87, F10에 PR #64. Daily 정책(08:00~13:00, 60분, 하루 4회)은 바꾸지 않음(13:00 뒤 Yahoo 반영은 다음 날로 넘어감, 관찰 뒤 판단). 코드 기준 커밋·W11 완료 표시는 merge 확인 뒤 v39
- v39 2026-12-22 (316차): F88(DW10 결과, 사용자 알림 수신 확인, 매수후보 알림 내용과 다섯 가지 판단의 관계 미확인), F10에 PR #65. 코드 변경 없음. W11 완료 표시와 코드 기준 커밋은 첫 재실행 관찰 뒤 v40 / 317차 보강: F89(DW11 관찰: 11:13 Daily 재실행이 risk_score·etf_discovery를 다시 계산하지 않음, PR #66 decision-tests 실패), 작업 표 16번 W12(알림 내용 점검, 316차 사용자 지시), W10-2 시작 조건에 16번 추가(317차 순서 변경) / 318차 보강: F90(DW12 결과), W11 B' 효과 없음·B 전환 방향, W12 사용자 결정(다섯 가지 판단 기준 알림, 명확한 판단 이름, 반대 근거·결측 한 줄, 자세한 내용은 대시보드), E65, R42·R43
- v40 2026-12-22 (319차): F91(DW13 결과), W11·W12 상태 갱신(알림 형식안 수용), 17번 W13(외국인·기관 수급 근거 검토) 추가, F10에 PR #66. 코드 변경 없음
- v41 2026-12-22 (320차): F92(DW14 결과), W12 알림 대상 범위 '나' 결정(매일 신규 매수 쪽 기회점수 상위 5개), F10에 PR #67. 코드 변경 없음
- v42 2026-12-22 (321차): F93(DW15 결과), E66, W12에 320차 사용자 답(보유 신호 항상, 제목 순위, 상위 10), W13 판단(목적 부합, KB증권 계좌·API 없어 지금 실행 불가), F10에 PR #68. 코드 변경 없음
- v43 2026-12-22 (322차): F94(DW16 결과), W12에 322차 사용자 답(상위 10은 판정 기준 충족 종목만, 순서 변경 수용, 보유 신호·충족률 조건은 답 대기), W13 보류(KB증권 계좌·API 안 함, 공식 자동 수집 경로 없음), F10에 PR #69. 코드 변경 없음
- v44 2026-12-22 (323~326차): 작업 순서 표(10장 첫머리)·R44, F95(DW17~DW19 결과), E67~E72, W12에 326차 사용자 동의 3개(W12-a 먼저, 판단 기준일이 바뀐 거래일마다 보유 종목별 1건·변경 표시, 축소·매도 판정 때 대체 후보 3개), W13 제외(324차), 18번 W14 추가(최우선, W10-2 합침, 01-29에 묶지 않음), F10에 PR #70. 코드 변경 없음
- v45 2026-12-22 (327차): 작업 순서 S2 W12-a 완료(PR), '지금'은 S3 W14-1. W12-a 코드(holding_alerts.py, Daily 판단 단계 뒤 1줄, 상태 data/holding_alert_state.json과 Daily 커밋 목록, 시험 tests/test_holding_alerts.py), F96(DW20 결과), W12 상태, F10에 PR #71. 판단 코드 변경 없음
- v46 2026-12-22 (328~329차): F97(DW21), F98(DW22), E73(첫 보유 알림 시점 안내), B34~B40(W14 투자 가능성·대체 기준, 수집 한도, 저장 위치, KRX 약관), 18번 W14 상태 진행, 6장에 W14-1b 질문 2개, F10에 PR #72, W10 사전 등록 문서 자료 줄 정정(326차 결정). 코드 변경 없음
- v47 2026-12-22 (330차): F99(DW23, 보유 알림 미수신), E74, B41~B42, 6장 W14-1b 사용자 답(2020-01-02부터, Release 자산, 상장폐지 ETF 별도 수집 없음)과 D6(알림 미수신), 18번 W14 상태, F10에 PR #73
- v48 2026-12-22 (331차): F100(DW24 결과), B43(Actions 6시간·GITHUB_TOKEN), E75(알림 조사 확대), D6 조사 중단, 6장 W14-1b 답·코드 반영, F10에 PR #74. W14-1b 코드(collect_etf_history_archive.py, .github/workflows/etf_history_archive.yml, tests/test_collect_etf_history_archive.py)를 같은 PR로
- v49 2026-12-23 (332~335차): F101(W14-1b 수집·검증·분포 1차), E76·E77, R45, F19 정정 표시, 6장 W14-1b 완료, F10에 PR #75. 같은 PR에 etf_history_reader.py(휴장일 제외 읽기)와 tests/test_etf_history_reader.py(7개)
- v50 2026-12-23 (337~345차): F102(Daily 12-18 순자산 0·확정 전 NAV 캐시), E78, B44, 작업 순서에 S3-0(F102 수정, 지금) 추가하고 S3 W14-1을 대기로 바꿈. 수정 PR과 같은 PR. R45 보강은 내용 미정으로 뺌. F10의 PR 번호는 merge 차수에 적음



## 10. 이어서 할 작업 (다음 작업의 시작점)

### 작업 순서 (R44. 327차 갱신. 모든 작업은 이 표의 '지금' 단계부터 진행한다. 날짜 조건 항목은 R20에 따른다)

| 순서 | 단계 | 내용 | 상태 |
|---|---|---|---|
| S1 | 기록 v44 | 작업 순서 표·R44, F95(DW17~DW19), E67~E72, W12에 326차 사용자 동의 3개, W13 제외, 18번 W14 추가 | 완료(PR, 326차) |
| S2 | W12-a | 보유 알림 코드(16번 W12): holdings.json은 티커만 사용. 판정은 investment_actions.json의 보유 쪽 판단(지금 규칙). 판단 기준일이 바뀐 거래일마다 보유 종목별 1건(유지 포함), 판정이 바뀌면 제목에 변경 표시, 비중 축소 검토·매도 검토면 대체 후보 3개(현 규칙). 판단 코드는 바꾸지 않음 | 완료(PR, 327차) |
| S3-0 | F102 | Daily 일별 캐시 수정: 저장 전·읽을 때 NAV·순자산 양수 비율 검사, 다음 평일 전 수집분 재수집, 순설정 계산에서 0 이하 제외, 캐시 키 v3 (345차, 기록 v50과 같은 PR) | 지금 |
| S3 | W14-1 | 과거 자료 확보(기존 출처 F4·W5 경로, W10-2 합침)와 점수·규모·노출 분포 측정 | 대기 |
| S4 | W14-2 | 점수 후보 사전 등록(W10-1 형식): 투자 가능성 필터, 모멘텀 기간 12-1, 위험 조정, 자금흐름 방향(B2), 같은 노출 중복 | 대기 |
| S5 | W14-3 | 현 점수와 후보 점수 비교 측정 | 대기 |
| S6 | W14-4 | 사용자 승인 뒤 판단 코드 교체. 보유 판정·대체 후보·매수 상위 10 알림(W12-b)을 W14 기준으로 전환 | 대기 |
| S7 | W11 B | risk_score 재실행 조건(15번 W11) | 대기 |

시작 절차: main을 최신으로 받는다 → `기록 버전`이 스크립트 기대값과 같은지 확인한다 → 이 장(운영 규칙·작업 표·순서 변경 이력), 2장(F 표·B 표), 5장 'v21 변경'부터 'v5 작업 정의'까지를 읽는다 → R20에 따라 진행할 항목을 고른다.

### 운영 규칙
- R20(순서): 작업 표에서 시작 조건을 만족하는 첫 미완료 항목부터 진행한다. 날짜 조건 항목은 조건이 충족된 차수에 맨 앞에서 처리한다. 사용자 결정 대기 항목은 결정이 올 때까지 건너뛰고 다음 항목을 진행한다. 이 두 경우는 순서 변경으로 보지 않는다.
- R21(순서 변경 기록): 항목 추가·삭제·순서 바꿈·나누기는 같은 차수의 기록 버전에서 '순서 변경 이력'에 버전·차수·내용·사유를 남긴다. 기한 항목(W6, W10-2 자료 확보)이 2027-01-15까지 끝나지 않으면 맨 앞으로 당기고 기록한다.
- R22(벤치마킹): 코드·설정을 바꾸는 개선 항목은 PR 전에 공식 문서·학술 자료·오픈소스 사례를 검색하고 2장 B 표에 근거와 반영 여부를 남긴다. B 행이 없으면 코드 PR을 만들지 않는다. 확인 전용 항목은 대상이 아니다.
- R23(보존): 10장을 다시 쓸 때 운영 규칙과 순서 변경 이력은 지우지 않고 옮긴다.
- R24 로컬에서 공공데이터 API를 부를 때는 F56 키 파일만 쓴다. 401·403을 해석하기 전에 키 길이(64)를 먼저 확인한다. 스크립트를 고칠 때는 고친 전체 스크립트를 준다. 공공데이터 실제 요청이 들어 있으면 그 사실을 먼저 밝힌다(R6) (E37, 196차)
- R25(수시 기록): 작업 전에 기록 버전·작업 표·6장을 먼저 읽는다. 확정 사실(F)·사용자 결정·실수(E)·날짜 조건 결과가 생기면 코드 PR을 기다리지 않고 그 차수 안에 docs PR로 기록 버전을 올린다 (256차 사용자 지시)
- R26(안전장치): 패치 안전장치의 개수 검사는 정의와 사용을 나눠 세고 주석·문자열은 세지 않는다. 실패하면 실제 개수와 일치한 줄 번호·원문을 출력하고, 원인은 그 출력을 본 뒤 판단한다 (E38·E39)
- R27(날짜 조건): 매 차수 시작 때 작업 표의 날짜·시각 조건을 현재 시각과 비교한다. 지났으면 그 차수 맨 앞에서 처리하고, 놓쳤으면 E로 기록하고 다음 관찰 시각을 정한다 (E40)
- R28(파일 실행): 스크립트는 콘솔에 붙여 넣지 않는다. 클립보드를 %TEMP%의 .ps1(UTF-8 BOM)로 저장하고 powershell -File로 실행한다. 한 차수에 스크립트 1개 (E49, B26, 274차)
- R29(조회 상한): 읽기 전용 조회는 그 결과로 정할 결정을 조회 전에 적을 때만 낸다. 조회가 2차수 이어지면 다음 차수는 수정 스크립트나 결정 요청이다. 사용자가 실행을 요청한 스크립트는 전체 본문을 그 차수에 다시 준다 (E45, 274차)
- R30(기록 동시): 기록 갱신은 코드와 같은 PR에 넣고 'merge 뒤 한 번에'로 미루지 않는다. 대화 중 붙인 가칭 번호(E45 등)는 기록에 넣을 때 다음 번호로 다시 매기고 가칭을 함께 적는다 (E46·E47, 274차)
- R31 (277차): 쓰기 스크립트는 ① push 직전 원격 브랜치가 기대 커밋인지 확인하고 다르면 멈춘다 ② 브랜치 push가 실행할 워크플로(특히 git push가 있는 워크플로의 feat/** 트리거)를 스크립트 머리에 적는다 ③ merge 전 PR 파일 목록에 data/가 0개인지 확인한다 ④ 로그는 Write-Host로만 내고 위치 함수는 정수만 반환한다 ⑤ 기준 줄은 해당 표·구역 안에서만 찾고, 개수가 다르면 일치한 줄 번호와 앞부분을 모두 출력한다 (E50~E53)
- R32 (278차, 쓰기 트리거 밖 브랜치): 코드 PR 브랜치는 쓰기 워크플로의 push branches에 없는 접두사(fix/)로 만든다. 스크립트 머리에 그 브랜치 push가 실행할 워크플로를 적는다(R31 ②). workflow_dispatch는 main ref로만 실행한다.
- R33 (285차, 트리거 검사): 쓰기 스크립트의 push 트리거 검사(TR)는 branches·branches-ignore와 paths·paths-ignore를 함께 평가한다. 변경 목록은 git diff --name-only origin/main HEAD로 구한다. 패턴에 ? + [ ] !가 있거나 변경 목록을 얻지 못하면 실행되는 것으로 본다. 같은 검사를 main 기준(merge 뒤 실행)으로도 한다. push 전에 모든 쓰기 워크플로의 on: 원문을 조회한다 (E55)
- R34 (286차, 실행 입력·출력 문자열): 쓰기 스크립트는 실행 중 입력(Read-Host)을 받지 않고 결정은 실행 전에 스크립트 안에 고정한다. 출력 문자열은 + 로 이어 붙이고 큰따옴표 안에서 $변수 바로 뒤에 글자를 붙이지 않는다 (E54·E56)
- R35 (289차, 변수 이름·Python 검사): 스크립트 안에서 대소문자만 다른 변수 이름을 쓰지 않는다. 스크립트에 넣는 Python은 먼저 파일로 쓰고 py_compile 종료 코드가 0일 때만 진행한다 (E57) 297차부터 PowerShell 스크립트도 Parser.ParseFile 오류 0개일 때만 실행한다(E58).
- R36 (293차, 트리거 범위): 외부 요청이나 쓰기를 하는 워크플로의 push 트리거에는 branches: [main]을 넣는다. 이런 워크플로는 자기 yml을 push·pull_request paths에 넣지 않고 yml 시험은 workflow_dispatch로 한다. 트리거 검사(TR)는 쓰기와 외부 요청을 함께 본다 (W14, F78, B30)
- R37(완료 검사): 쓰기 스크립트의 시작 검사는 목표 상태가 이미 origin/main에 있는지 먼저 보고, 있으면 [이미 완료]로 출력하고 끝낸다(E59).
- R38(반복 금지): 조회는 수정에 필요한 원문만 한 차수에 한 번으로 끝낸다. 실행 주체·경위처럼 수정 내용을 바꾸지 않는 사항은 조회하거나 묻지 않는다. 기록에 결정이 있는 항목은 다시 결정을 요청하지 않고 진행한다. 조회 결과가 근거로 충분하면 같은 차수에 쓰기 스크립트를 낸다(E60, 사용자 지시 301차).
- R39(사용자 작업·형식): 사용자 작업(토큰 발급·외부 서비스 설정)은 저장소 안에서 해결할 수 없을 때만 요구한다. 쓰기 스크립트는 표 칸 수·머리줄·줄 수를 고정값으로 기대하지 않고 실행할 때 원문에서 읽어 같은 형식으로 쓴다. 고칠 기준 줄이 1개로 정해지고 새 번호가 비어 있으면 멈추지 않는다(E61)
- R40(스크립트 출력): 큰따옴표 문자열 안 변수는 항상 $( )로 감싼다(바로 뒤 한글이 변수 이름으로 읽힘). 개수·값이 빈 칸이면 검사를 통과시키지 않고 중단한다 (E63, 309차)
- R41(기록 우선, 313차 사용자 지시): 결정과 확인 결과는 수시로 기록한다. 결정이 나온 차수 또는 바로 다음 차수에 기록 PR을 내고, 기록 없이 조회만 하는 차수를 이어 가지 않는다. 모든 스크립트는 시작할 때 origin/main 기록의 버전과 이번 작업 행·관련 결정 줄을 출력하고, 버전이나 행이 기대와 다르면 중단한다. 답변은 기록 확인 결과를 먼저 적고 진행한다 (E64)
- R42(재실행 설계, 318차): 워크플로를 다시 실행하게 만드는 변경은 다시 실행될 때 거치는 분기(조기 종료·생략 조건)와 덮어쓰는 산출물·상태 파일을 원문으로 확인해 기록한 뒤 설계한다 (E65)
- R43(기록 PR 검사 실패, 318차): 기록 문서만 바꾼 PR에서 검사가 실패하면 같은 시험 파일을 origin/main 코드·데이터로 로컬에서 실행해, 실패한 시험 이름이 같을 때만 merge한다. 그 외에는 PR을 열어 두고 원인을 기록한다 (F90)
- R44(작업 순서·기록 확인, 325~326차 사용자 지시): 10장 첫머리 '작업 순서' 표에 단계와 상태(완료·지금·대기·제외)를 적고, 지시·결정·순서가 바뀐 차수에 기록 PR로 고친다. 모든 스크립트는 시작할 때 이 표, '지금' 단계, 주제 검색어로 찾은 기록 줄(기존 결정·출처·기한), F·E·R·B·W·v의 마지막 번호를 출력하고, 실행하려는 단계가 '지금'이 아니거나 새 번호가 이미 있으면 중단한다. 답변을 쓰기 전에 첨부된 기록 출력에서 주제 관련 기존 결정을 검색해 확인하고 근거 줄을 적는다 (E70·E71·E72)
- R45(PowerShell 5.1, 335차): 스크립트는 Windows PowerShell 5.1 기준으로 쓴다. 외부 명령 인자 안에 큰따옴표를 넣지 않는다(--jq 대신 --json 결과를 PowerShell에서 처리). ConvertFrom-Json 결과는 괄호로 감싼 뒤 다룬다. 개수는 @(...).Count로 세고, 판단에 쓰는 개수가 빈 값이면 중단한다 (E63·E67·E76)

### 작업 표
| 순서 | ID | 작업 | 시작 조건 | 벤치마킹 | 상태 |
|---|---|---|---|---|---|
| 1 | - | DP~EF (W1·W3 PR #31, W8 PR #34, 기록 v5~v20) | - | - | 완료(129~146차, F35~F53) |
| 2 | D1-1 | 실행 가드 ci/run_guard.py(schedule만 판단, 확실할 때만 건너뜀, 판단 불가·가드 실패면 실행) + 워크플로별 concurrency(cancel false) + Daily 외 push 재시도 ci/push_with_retry.sh + timeout → 코드 PR | - | B9·B11·B16·B19·B21·B22 | 완료(PR #46, 9e49fe1, 12-16 10:06 KST) |
| 2a | D1-1a | 가드 기준 수정(E32): Daily·주식 마스터의 건너뜀 기준을 공개 시각(11시) 대신 마지막으로 마감한 거래일(평일 15:40 이후는 당일)로 변경 + 단위 시험 | D1-1 merge, 12-17 09:30 Daily run 전 merge | B9·B11·B16·B19·B21·B22 | 완료(PR #47, 2eb9b23, 12-16 11:11 KST) |
| 3 | EH | 확인 전용: D1-1a merge 뒤 각 워크플로 첫 schedule run의 가드 판단(실행/건너뜀·사유)·push 재시도 로그·워크플로 파일 오류 없음 | D1-1a merge 뒤 run | 확인 전용 | 완료(backtest·dart_corp_map 외 5개, 251차 결정 1 가). backtest 12-21·dart_corp_map 01-02는 그날 가드 판단과 데이터 커밋까지 확인(날짜 조건); 274차: backtest 12-21 완료(F69). 남은 조건 dart_corp_map 01-02 |
| 4 | W8 | 12-16 이후 주식 마스터·ETFro의 다음 schedule run(시각 무관, E23)에서 Traceback 0, 'None None' 없음 | 12-16 이후 다음 run | 확인 전용 | 완료(259차, C52: 12-16 00:00 KST 이후 주식 마스터 run 10개(schedule 3)·ETFro run 5개(schedule 3) 모두 success, Traceback 0·None None 0. 가드는 schedule만 판단하므로 dispatch run(주식 마스터 7·ETFro 2)은 스크립트 실행분. ETFro schedule 중 refresh 실행 확인분 49711621505(12-16 12:38)) |
| 5 | W9 | D2=C1(145차 결정) → 코드 PR: system_health의 portfolio_snapshot 점검 제거(22·27~28·339~340·364) + 경고 기준을 is_warning_status 하나로 통일(결정 4 다, Daily 318~323·405~407은 system_health 결과만 읽음) + docs/index.html 640·ui-validation.yml 130(결정 3) + KRX_HOLIDAYS 목록 끝 30일 전 경고(결정 5 가, F61) + 보유종목 저장 가격 기준일·오래됨 표시(결정 2 나) + 화면 수집시각 판정(D4) + 시험 + 기록. tests/test_run_guard.py는 discover로 이미 실행(F60), 코드 변경 없음 | D1-1 merge | B8·B22·B23 | 완료(PR #51, 0e18afe, 12-21 10:38 KST) |
| 5a | W12 | Daily가 feat/** 브랜치 push에서 실행되어 브랜치에 data 커밋을 올림(F71). 안 1: 커밋·push 단계를 main에서만 실행(if: github.ref 조건) / 안 2: push 트리거 branches에서 feat/** 제거 → 코드 PR | W9 merge | B27 | 완료(PR #52, squash merge 09587e1, 검사 3개 통과, PR 파일 2개·data/ 0개. merge로 실행된 main Daily 50710283815 success·경고 0개, 279차 R8, F75) |
| 5b | W13 | risk_score에서 마지막 마감 거래일(run_guard last_closed, 15:40 KST) 뒤의 행을 기준값에서 빼고, 기준일이 그보다 늦으면 정상이 아닌 상태로 판정(F72) → 코드 PR. 새 브랜치 첫 push도 Daily를 실행할 수 있어(B27 ①) W12 다음 | W12 merge | B21·B27 | 완료(PR #53, e4001ba, 12-21 11:59 KST) |
| 5c | W14 | build_etf_master_list.yml(contents write, KRX·공공데이터 요청, data/etf_master_list.json 커밋)의 push에 branches: [main]을 넣어 브랜치 push 실행을 막는다. paths에 자기 yml이 없어 yml만 고친 merge로는 실행되지 않음(R11 YW 5~7줄). test_etf_holdings.yml(contents read, krx_etf_holdings.py 변경 push 때 KRX 요청)도 같이 검토 → 코드 PR | W13 merge | B28 | 완료(PR #55, e257503, 12-21 12:48 KST) |
| 5d | W14a | krx_etf_reference_live_check.yml(contents read, KRX_ID·PW로 KRX 조회·상품 상세 수집)의 push branches [feat/**] 실행을 막고, push·pull_request paths에서 자기 yml을 뺀다(F78: feat/ 브랜치 push 9회, R36). pull_request 트리거(paths에 daily_data_pipeline.py) 유지 여부는 yml 전체 확인 뒤 정함. TR에 pull_request 판정 추가(B30) → 코드 PR | W14 merge | B28·B30 | 완료(PR #57, c77ab3e, 12-21 13:38 KST) |
| 6 | D1-2 | system_health를 reconciler로 확장: 데이터셋별 기대 기준일·준비 시각 비교 → 오래된 워크플로만 dispatch(재시도 간격·하루 상한, 시도 기록은 reconciler 전용 상태 파일), risk_monitor는 장중 간격 + 마감 뒤 최종 1회(장중 결과 '장중 잠정' 표시), ETF 랭킹은 마감 뒤에만 dispatch하고 조회 종료일을 마지막 마감 거래일로 고정, 상태가 바뀔 때만 커밋, 데이터셋별 기준일 대시보드 표시, system_health schedule 백업(정각 회피) → 코드 PR | W9 merge | B11·B16·B18·B19·B20·B21 | 완료 처리(301차, F80 ①): 기대 기준일 비교·오래된 것만 dispatch·간격·하루 상한·risk_monitor 마감 뒤 최종 1회·ETF 랭킹 장중 건너뜀은 ci/tick.py·ci/run_guard.py에 있음. reconciler 상태 파일은 run 이력으로 대신함. 남은 항목은 D1-2b(7a) |
| 7 | D1-3 | tick 자체 반복: tick.yml run 하나가 330분 동안 15분마다 최신 코드를 받아 ci/tick.py로 판단(창·간격·상한은 tick.py), 끝에 GITHUB_TOKEN으로 다음 tick.yml run dispatch. schedule(11,41)은 끊겼을 때 재시작용. 멈출 때는 gh workflow disable tick.yml. PAT·cron-job.org는 쓰지 않음(v33 철회) | 지금 | B13·B14·B17·B32 | 완료(305차 확인, F82: 반복 run이 risk_monitor·stock_master·etf_ranking·etfro dispatch, 모두 success) |
| 7a | D1-2b | D1-2 남은 항목: risk_monitor 장중 잠정 표시, ETF 랭킹 조회 종료일 고정(수동 dispatch 대비), 데이터셋별 기준일 대시보드 표시, system_health 결과는 timestamp 밖 내용이 바뀔 때만 커밋, system_health의 Daily dispatch를 tick 상한 안으로 → 코드 PR | D1-3 확인 뒤 | B11·B16·B18·B21 | 완료(코드 PR #61 fe63fe8, 대시보드 표시 308차 PR, 12-21) |
| 8 | W10-1 | 검증 사전 등록 문서: 지표(순위 IC·분위 수익·회전율)·대상(기준일 상장 전 종목)·보유기간·합격 기준(t>3, HAC 보정)·실패 조건·시험 기록 방식·수급 가설(현재 순유입 가점 vs B2 역방향)·상장좌수 보고 시점 | EH 다음 | B1·B2·B5·B7·B12·B15 | 완료(310차 PR, docs/JARVIS_W10_PREREGISTRATION.md. W10-2 측정 시작 전까지만 고침, 이후 변경은 문서 7장에 버전으로 남김) |
| 9 | W10-2 | 공식 API로 과거 자료 확보(01-29 전, endBasDt는 미만) + 점수 구성 요소별 횡단면 측정(수급 방향 포함), 판단 코드는 바꾸지 않음 | 8번·15번(W11)·16번(W12) 다음(313차 순서 변경: W11 B'를 먼저. 317차 순서 변경: W12 알림 점검을 먼저) | B1·B2·B4·B7·B12·B15 | W14-1로 합침(323차 결정, 326차 기록). 326차 사용자: KRX Open API 사용기간은 사용자가 연장, 01-29는 일정 기준 아님 |
| 10 | W10-3 | 측정 결과로 배수 중립화·가중치·수급 방향 결정(사용자 승인) → 코드 PR, backtest.py의 pykrx 제거 | 9번 다음 | B1~B5·B7·B15 | 대기 |
| 11 | W10-4 | 포워드 기록(덧붙이기 전용, 빠진 거래일 표시) + 종목별 '백테스트 미검증' 표시를 모델 검증 한 줄로 교체 | 10번 다음 | B5·B16 | 대기 |
| 12 | W6 | 출처 전환 때 PUBLISH_HOUR_KST 11 → 14(F37) | 01-29 전 | B6 | 대기 |
| 13 | W2→W5 | verify_krx_etf_reference_sources.py 24~31, build_krx_etf_finder.py:60 | 12번 다음 | 미실시 | 대기 |
| 14 | W1 | 12-25 이후 첫 PDF 수집 로그에서 비로그인 응답(risk_monitor pykrx 포함) | 12-25 이후 | 확인 전용 | 대기 |
| 15 | W11 | B'(313차 결정, 사용자 위임 '목적에 부합하는 것으로'): ci/run_guard.py d_daily에 risk_score KOSPI 기준일 조건(market_data_as_of ≥ 마지막 마감 거래일)을 더해, 직전 거래일 KOSPI 행이 빠지면 tick이 Daily 정책(08:00~13:00, 간격 60분, 하루 4회) 안에서 Daily를 다시 실행 + tests/test_run_guard.py 수정·추가. D5 가의 '재실행 안 함'을 바꿈(지연 판정·화면 경고는 그대로). A(지수시세 API 대조)는 값을 바꾸지 않아 하지 않음, C(경고만)는 F86 목적에 못 미침. Daily 재실행이 중복 알림을 막을 수 없으면 B(risk_score.yml만 재실행)로 바꿈. 이전 범위(D3 후보 6, 지수시세 API 검증·교정)는 이 결정으로 대체 317~318차: 11:13 재실행은 daily_data_pipeline 306~348 분기(분석 유니버스 미준비)로 risk_score 단계 전에 끝나 KOSPI 값을 다시 받지 못했고, 상태 파일에서 etf_discovery 기준일이 빠지고 저장 데이터 일관성 시험 4개가 실패함(F90). B'는 효과 없음. 318차 방향(위임 범위): B(KOSPI 지연 시 risk_score 워크플로만 다시 실행)로 전환하고 d_daily의 KOSPI 조건은 되돌림. 원문 확인(DW13) 뒤 DW14 | v37 merge 뒤. Daily 재실행 때 중복 알림(etf_discovery.py 1006줄 send_notification) 여부를 먼저 확인 | F58·F85·F86 | 재설계(318차) / 319차: 12:28 Daily run(tick 추정)으로 risk_score as_of 2026-12-21 회복(F91). B 코드는 R42 확인(risk_score.py 재실행 동작) 뒤 DW15: tick POLICY·run_guard에 risk_score 판단 추가, d_daily KOSPI 조건 되돌림 |
| 16 | W12 | 알림 내용 점검(316차 사용자 지시 '진행'): 매수후보 알림이 다섯 가지 판단(investment_decisions)과 같은 판단인지 확인하고 맞춤. 알림 본문의 중심은 알림 대상이 된 판정 근거(317차 사용자 지적): 판단 이름, 판정 근거(규칙 조건과 수치), 데이터 기준일. 반대 근거·결측을 알림에 넣을지는 사용자 답 대기(목적 문서 14·46줄은 판단마다 핵심 근거·반대 근거·기준일·출처·결측을 요구). 같은 날 중복 방지(v38) 유지 318차 사용자 결정: 알림은 다섯 가지 판단 결과(investment_decisions)에 맞춘다. 판단 이름은 사용자가 헷갈리지 않는 명확한 표현으로 바꾼다(내부 action 값은 유지, 표시 이름만). 알림에는 판단 이름·판정 근거(규칙 조건과 수치)·데이터 기준일을 넣고, 반대 근거나 결측이 있으면 한 줄을 넣는다(나). 자세한 내용은 대시보드에 둔다. 표시 이름안과 알림 대상은 DW13 원문 확인 뒤 사용자 확인 320차 결정(사용자): 알림 대상 범위 '나' = 매일 신규 매수 쪽 판단(매수 검토·분할 매수 검토) 기회점수 상위 5개, 같은 KST 날짜 같은 종목 중복 방지(v38) 유지. 보유 ETF 행동 신호(비중 확대·축소·매도) 포함 여부와 제목 순위 표기는 사용자 답 대기 320차 사용자 답(321차 기록): 보유 ETF 신호(비중 확대·비중 축소·매도)는 신규 매수 상위 알림과 따로, 생기면 항상 보냄. 제목에 순위 표기(예: (1/247)). 신규 매수 상위 개수는 320차 답에 '상위 10'으로 적혀 5→10으로 받음(오타면 사용자 정정). 같은 점수 순서는 기회점수→20일 수익률→티커(안). 분할 매수 검토는 점수 75↑·20일 수익률≥0·자금>0이면서 NAV 프리미엄 1% 이상 3% 미만(investment_decisions 340~346, price_check 기준 1.0·3.0)이라 표시 이름 '나눠서 매수 신호 (NAV 괴리 1~3%)'. 새 알림 전환일에도 그날 notification_log를 이어받아 재발송 방지. 순서 제안: W12 코드(DW17) 먼저, W11 B(DW18) 다음 322차 사용자 답: (1) 매수 쪽 상위 10개는 판정 기준(매수 검토·분할 매수 검토)을 충족한 종목에서만 고르고, 충족 종목이 10개보다 적으면 그 수만 보냄. (2) 순서 변경 수용: W12 코드 먼저, W11 B 다음. (3) 보유 ETF 신호(321차 답 '생기면 항상')는 investment_decisions main이 계좌 자료를 읽지 않도록 portfolio={}, holdings=[]로 고정해 지금 생길 수 없음(1092~1095줄). 보유 티커 목록 등록 여부는 사용자 답 대기. (4) DW16 미리보기 상위 10개 중 3개(1·2·5위)가 지표 충족률 80%(52주 위치·60일 추세·추세 점수 평가 불가, 남은 지표로 재정규화). 알림 대상에 충족률 100% 조건을 둘지 사용자 답 대기 326차 사용자 동의(325차 질문 3개, R44 작업 순서 S2): ① W12-a(보유 알림)를 W14-1보다 먼저 ② 보유 알림은 판단 기준일이 바뀐 거래일마다 보유 종목별 1건(유지 포함, 주말·휴일 없음, 같은 기준일 재발송 없음), 직전 기준일과 판정이 다르면 제목에 '변경: 이전 → 지금' 표시 ③ 보유 ETF가 비중 축소 검토·매도 검토 판정이면 대체 후보 3개를 함께 표시(현 규칙: 신규 판단 매수 검토·분할 매수 검토 중 충족률 100%, 보유 종목 제외, 기회점수 → 20일 수익률 → 티커 순, 'W14 승인 전 현 규칙' 표시). 보유 판정은 W14 승인 전까지 지금 규칙(investment_decisions 358~389, 325차 지시). holdings.json은 티커만 판정에 쓰고 수량·평단·매수일·비중은 판정과 알림 선택에 쓰지 않음(324차 지시). 판단 코드는 바꾸지 않고 알림 단계에서 연결(a1846ae 설계 유지). | 15번(W11) 다음 | F86·F88·F89, docs/JARVIS_CORE_PURPOSE.md 14·46줄 | W12-a 지금(작업 순서 S2). W12-b(매수 상위 10)는 W14-4 뒤 / 327차: W12-a 코드 PR(holding_alerts.py를 Daily 판단 단계 뒤에 실행, 상태 data/holding_alert_state.json을 Daily 커밋 목록에 추가, 시험 tests/test_holding_alerts.py). 재실행(R42): 판단 단계에 가지 않는 재실행은 알림 단계도 없음, 같은 판단 기준일이면 상태 파일로 다시 보내지 않음, 발송 실패는 상태를 바꾸지 않아 다음 실행에서 다시 시도, 스크립트는 항상 종료 코드 0. 알림은 Daily에서만(etf_discovery.yml·investment_decisions.yml·dart_smart_score.yml의 판단 재계산은 알림 없음) |
| 17 | W13 | 외국인·기관 수급 근거 검토(319차 사용자 질문): 현재 판단의 자금흐름은 AUM·NAV 기반 ETF 전체 설정·환매 추정치이고 투자자별 순매수가 아님(investment_decisions 371, index.html 1334). etf_discovery top5의 leading_actor 원천 확인, 공식 출처 확보 가능성 조사(웹 검색: KRX Open API는 투자자별 거래실적 미제공, 2027-01-29 종료). 판단 입력 여부는 W10-2 방식 측정과 사용자 승인 뒤. 319차 제안: 그 전에는 알림 근거에 넣지 않음 321차 판단(320차 사용자 위임 '자비스 목적을 고려해 판단'): 목적 문서 5.1 첫 항목(ETF 자체의 투자자 유형별 순매수 수급)이고 58줄은 설정·환매로 대체 금지라 목적에 부합. 그러나 kbsec_investor_flow.py(3~4줄)는 사용자 명의 KB증권 계좌와 API 인증정보가 필요하고 사용자는 가입·신청한 것이 없어 지금은 실행 불가(웹 검색: 계좌 개설 → API 사용신청 → appKey·appSecret 발급, 비용 미확인). 응답 구조·ETF 코드 지원은 인증 응답으로 확인 전 미확인. ETF의 금융투자 순매수는 설정·환매(AP)·헤지 거래가 섞여 단순 해석 불가(웹 검색: 삼성증권, samsungfund.com)라 측정 필수. 사용자 계좌·API 신청 여부 답 대기, 신청 안 하면 대기 유지 322차: 사용자는 KB증권 계좌 개설·API 신청을 하지 않기로 함. 대안 웹 검색: KRX Data Marketplace 통계 화면은 12-25부터 로그인 없이 조회·다운로드 가능 예정이고 증권상품 개별종목 투자자별 거래실적을 제공하나, Open API에 없는 데이터는 화면 조회·다운로드만 허용하고 pykrx 등 비공식 라이브러리 이용은 금지. 자동 수집의 공식 경로는 데이터 상품 구매(회원가입·결제·이용목적 심사, 가격 미확인). 판단: 판단 입력·알림 자동 반영은 보류, 측정용 수동 다운로드 여부는 사용자 답 대기 | 16번(W12) 다음, leading_actor 확인은 DW14 | 미실시 | 제외(324차 사용자 지시: 외국인·기관 수급 제외) |
| 18 | W14 | 판단 점수 재설계(323~325차 사용자 지시, 최우선): W14-1 과거 자료 확보(기존 출처 F4·W5 경로, 9번 W10-2 합침)와 점수·규모·노출 분포 측정. W14-2 후보 사전 등록(8번 W10-1 형식: 투자 가능성 필터(순자산·거래대금·상장 기간·괴리율), 모멘텀 기간 12-1, 위험 조정, 자금흐름 방향(B2), 같은 노출 중복). W14-3 현 점수와 후보 비교 측정. W14-4 사용자 승인 뒤 판단 코드 교체, 보유 판정·대체 후보·매수 상위 10 알림(W12-b)을 W14 기준으로 전환. 01-29에 일정을 묶지 않음(326차 사용자: KRX Open API 사용기간은 사용자가 연장, 포털 전환은 F4·W5에 있음). DW18 측정은 F95 | 16번 W12-a 다음(326차 사용자 동의) | B1·B2·B4·B7·B12·B15 | 진행(S3 지금. W14-1a 조회 완료 328차 DW22 F98. W14-1b 수집은 330차 답 반영(2020-01-02부터, Release 자산), 코드는 DW24 조회 뒤) |

### 순서 변경 이력
| 기록 버전 | 차수 | 변경 | 사유 |
|---|---|---|---|
| v15 | 140차 | 작업 표에 시작 조건·벤치마킹 열 추가. W10을 W10-1~4로 나눔. D1을 작업 항목(5번)으로 올림. W9에서 '12-09 가격 보유 판단 확인' 제거 | 사용자 요청(재점검·순서 기록·벤치마킹), F46·F47, B3 |
| v16 | 141차 | EB 추가(2번). D1을 W9 앞(4번)으로 옮기고 범위를 Daily에서 전 schedule 워크플로로 넓힘. W8 시작 조건을 고정 시각에서 다음 schedule run으로 바꿈. W10-1·2에 수급 계산법 비교 추가. W9에 B8 연결 | F48(전 워크플로 8~21시간 지연), E23, B7~B10 |
| v17 | 142차 | EC 추가(2번). D1 상태를 결정 대기로 하고 제안을 D1-a로 좁힘(D1-b 제외). W10-1 시작 조건을 D1 다음에서 EC 다음으로 바꿈. W10-1·2의 수급 계산법 비교를 데이터 정합성 확인과 수급 방향 가설로 바꿈 | F49, E24, B11·B12, R20(결정 대기 항목 건너뛰기) |
| v18 | 143차 | ED 추가(2번). D1을 D1-1(멱등 가드·concurrency, 4번)과 D1-2(외부 스케줄러, 5번)로 나눔. W9 이하 한 칸씩 밀림. W10-1 시작 조건을 ED 다음으로 바꾸고 B15 연결. W10-2 정합성 확인을 보고 시점 확인으로 줄임 | F50, E25, B13~B15, F49(12-10·11 Daily 중복 실행), 결정 대기와 무관한 부분 분리 |
| v19 | 144차 | EE 추가(2번). D1을 D1-1(가드·concurrency·push 재시도, 4번)·D1-2(system_health reconciler 확장, 5번)·D1-3(외부 tick 1개, 6번)으로 다시 나눔. 143차 D1-2(외부에서 6개 직접 호출) 폐기. W9 이하 한 칸씩 밀림. W10-1 시작 조건을 EE 다음으로. W10-4에 빠진 거래일 표시, W1에 risk_monitor 포함 | 사용자 요청(사람 개입 없는 안정 구동), E26·E27, F51, B16~B18 |
| v20 | 145차 | EF 추가(2번). W9를 D1-2 앞(5번)으로 옮김(D2=C1 결정, 같은 system_health.py에서 신선도 기준 먼저 통일). D1-3 결정 완료(PAT 무기한). D1-1에 가드 원칙(확실할 때만 건너뜀, 최신 main 기준, 별도 job)·백오프, D1-2에 reconciler 전용 상태 파일 추가. W10-1 시작 조건을 EF 다음으로 | 사용자 결정(145차), F52, B19·B20 |
| v21 | 146차 | EF 완료. D1-1을 2번(코드 PR)으로, EH 추가(3번, merge 뒤 확인). D1-1 범위를 schedule 이벤트 판단으로 좁히고 force 입력 제거. risk_monitor '장중 밖 종료'를 '마감 뒤 최종 1회'로(E28). ETF 랭킹 장중 건너뜀 추가. W9에 휴장일 목록 만료 경고·가드 테스트 CI 추가. D1-2에 ETF 랭킹 조회 종료일 고정·risk_monitor 장중 잠정 표시 추가. W10-1 시작 조건을 EH 다음으로 | F53, E28·E29, B21·B22 |
| v22 | 154차 | D1-1a(2a) 추가: Daily·주식 마스터 가드 기준을 공개 시각 대신 마지막 마감 거래일로 (v25에서 소급 기록) | E32 |
| v23 | 158차 | D1-3 진행: ci/tick.py·tick.yml 먼저(1층 외부 tick·PAT는 D1-2 merge 뒤, 5장 v20). 순서 A'(사용자 위임) = EH 관찰, W8, D1-3, W9, D1-2, W10 (v25에서 소급 기록) | F55, 사용자 위임 |
| v24 | 196차 | W11 추가(15번). 작업 표 A' 순서 반영과 v22·v23 행은 WR2에서 | F57·F58, D3, 사용자 지시(키 저장 기록) |
| v25 | 257차 | EH 완료. W9 진행·범위 보충(결정 2~5, D4). W11 시작 조건 12-18 08:40 → 12-21 08:40(놓침, E40). 표 번호는 유지: A' 순서의 D1-3 코드분은 v23에서 merge됐고 남은 1층 tick·PAT는 D1-2 merge 뒤라 지금 표 순서와 같다 | 252차 사용자 결정, 253·256차 사용자 지시, E40, F59~F64 |
| v26 | 274차 | D5(risk_score 마감 거래일 판정)를 W9 다음 별도 PR에서 W9 PR로 합침. D4 나를 W9 PR에 포함 | 사용자 지시(273차 정확한 진단과 수정), F68, B24·B25 |
| v26 | 275~276차 | W12(Daily 브랜치 실행 차단)와 W13(risk_score 장중 행 제외)을 W9 바로 뒤, D1-2 앞에 추가. W13은 W12 뒤(브랜치 push가 Daily를 실행하는 동안에는 코드 PR마다 data 커밋이 섞임) | F71·F72, E50~E53, B27 |
| v29 | 285~287차 | W14(build_etf_master_list.yml push branches main, test_etf_holdings.yml 검토)를 W13 바로 뒤(5c), D1-2 앞에 추가. W11 시작 조건을 08:40 관찰에서 12-22 오전 Daily 뒤로 바꿈 | F77, E55, B28, W12와 같은 브랜치 쓰기 위험 |
| v30 | 292~293차 | W14a(krx_etf_reference_live_check.yml의 feat/** 브랜치 push 실행 차단, 자기 yml paths 제외)를 W14 바로 뒤(5d), D1-2 앞에 추가 | F78(feat/ 브랜치 push 9회, KRX 조회), B28·B30, W14와 같은 브랜치 외부 요청 위험 |
| v32 | 296~301차 | D1-2를 완료 처리하고 남은 항목을 D1-2b(7a, D1-3 확인 뒤)로 나눔. D1-3 시작 조건을 D1-2 merge에서 지금으로, 외부 호출 대상을 system_health에서 tick.yml로 바꿈. 145차 PAT 보류 조건(D1-2 merge 전에는 만들지 않음)은 tick.py 간격·상한으로 해소되어 해제 | F80, 사용자 지시(301차: 안정 구동에 필요한 수정 즉시, 반복 중단), E60, R38 |
| v33 | 302~304차 | D1-3을 외부 tick(PAT·cron-job.org)에서 tick.yml 자체 반복으로 바꿈. 사용자 작업 없음 | 사용자 지시(302차), F81, E61, B32 |

- 기한: KRX 통계 화면 비로그인 전환 12-25(F2). 12-31 KRX 연말 휴장(B20). KRX Open API는 2027-01-29까지(F3). backtest.py·risk_monitor.py도 pykrx를 쓴다(F45, F51, B4). GitHub schedule 지연·누락은 만성(F48·F49·F51)이라 D1 전까지 날짜 조건 확인(W8·W1)이 늦게 나오고 risk_monitor 감시는 사실상 멈춰 있다. PAT는 무기한(145차 결정)이라 만료 교체는 없고, 폐기·권한 변경 때만 다시 발급한다. 날짜 조건: 12-21 08:40 W11 관찰, 12-21 backtest·01-02 dart_corp_map 가드·데이터 커밋(EH). KRX_HOLIDAYS 목록은 2027-02-09에 끝나며 2027-01-10부터 경고(W9, F61).
- 결정 대기: D3(6장, 196차), D4(6장, 257차, 화면 신선도 판정). 145차 결정(D1-3 PAT 무기한·이 저장소 Actions 쓰기만, D2=C1)과 251차 제안 1~5(252차 수용)는 끝났다. 274차: D4·D5 결정 완료(272차). 남은 결정은 W11 지수시세 API 실제 호출 여부(R6·R24).
