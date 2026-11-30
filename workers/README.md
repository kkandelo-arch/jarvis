# 보유종목 저장 Worker 연동

`workers/holdings-route.mjs`는 기존 `dc-jarvis-chat` Worker의 채팅·시세·갱신 라우트를 교체하지 않고 `POST /holdings` 처리만 추가하기 위한 모듈입니다.

## 1. 필요한 Worker 환경변수

Cloudflare 대시보드에서 기존 Worker `dc-jarvis-chat`에 다음 설정을 추가합니다.

- Secret: `GITHUB_TOKEN` — 저장소 `kkandelo-arch/jarvis`의 `data/holdings.json`에 Contents write 권한이 있는 fine-grained token
- Secret: `HOLDINGS_ACCESS_KEY` — 사용자만 아는 별도 긴 무작위 문자열. GitHub token과 다른 값을 사용
- Variable: `GITHUB_OWNER=kkandelo-arch`
- Variable: `GITHUB_REPO=jarvis`
- Variable: `GITHUB_BRANCH=main`

두 Secret은 소스코드나 GitHub 저장소에 넣지 않습니다. `GITHUB_TOKEN`은 `data/holdings.json`만 수정하는 데 사용하며 Actions 권한은 필요하지 않습니다. `HOLDINGS_ACCESS_KEY`는 공개된 Pages 앱에서 임의 사용자가 보유내역을 바꾸지 못하도록 POST 요청을 인증합니다. 앱에서 최초 등록 시 이 보호키를 입력하면 브라우저 로컬 저장소에 보관됩니다. 보호키를 잊으면 Cloudflare Secret과 앱 저장값을 같은 새 값으로 교체해야 합니다.

## 2. 기존 Worker에 라우트 연결

기존 Worker의 `fetch(request, env)` 처리 초반에 다음 코드를 추가합니다. 기존 채팅·`/quote`·`/trigger` 처리는 그대로 유지합니다.

```js
// holdings-route.mjs 내용을 기존 Worker 코드에 함께 포함하거나,
// Cloudflare가 지원하는 모듈 구조로 파일을 배포합니다.
const holdingsResponse = await handleHoldingsRoute(request, env);
if (holdingsResponse) return holdingsResponse;
```

Cloudflare 대시보드의 단일 스크립트 편집 방식이라면 `holdings-route.mjs`의 함수들을 기존 Worker 코드에 병합한 뒤 위 라우트 호출을 추가해야 합니다. 기존 Worker 전체를 이 파일로 덮어쓰면 안 됩니다.

## 3. 동작과 안전장치

- `GET /holdings`: 현재 GitHub `data/holdings.json`을 읽어 반환
- `POST /holdings`: `add`, `buy`, `sell_partial`, `sell_all` 작업을 검증하고 GitHub Contents API로 저장
- 종목코드 형식, 종목명, 양의 정수 수량, 양의 매수가 검증
- 중복 신규등록, 미보유 종목 변경, 보유수량 초과 매도 차단
- 추가매수 시 가중평균 매입단가 계산
- GitHub 파일 SHA 충돌 시 최신 파일을 다시 읽어 최대 3회 저장 시도
- 응답은 실제 GitHub 저장 성공 뒤에만 `ok: true` 반환
- 브라우저 CORS 출처는 GitHub Pages origin으로 제한
- 모든 POST 변경 요청은 `HOLDINGS_ACCESS_KEY` 인증 필요
- 매매 주문은 실행하지 않고 보유 기록만 변경

## 4. 검증

저장소 루트에서 다음 명령으로 순수 로직 테스트를 실행합니다.

```bash
node --test tests/holdings-worker.test.mjs
```

## 중요

이 저장소에 Worker 소스가 없었던 상태에서 추가한 신규 라우트 코드입니다. Cloudflare에 반영되기 전까지 운영 중인 Worker는 바뀌지 않으며, 앱의 신규 종목 등록도 아직 개선되지 않습니다. 기존 Worker의 현재 코드와 병합한 뒤 Cloudflare에 배포하고 실제 등록/파일 반영을 확인해야 완료입니다.
