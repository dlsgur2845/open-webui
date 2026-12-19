# 커스텀 검증 스크립트

업스트림 버전을 올리거나 커스텀을 고친 뒤, 이 포크의 커스텀이 그대로 동작하는지 확인하는 스크립트 묶음이다.
항목과 판정 기준은 `CUSTOMIZATIONS_<버전>.md`의 "6. 검증"과 짝을 이룬다.

**개발 PC에서 돌린다.** 운영 서버용이 아니다. 계정·사번·주소는 전부 지어낸 값이고(`example.com`, 사번 `1000001`…), 모델 서버·SSO 서버·메일 API는 이 폴더의 가짜 서버가 대신한다. 실제 사내 주소나 식별자를 여기에 넣지 말 것(이 저장소는 공개다).

## 준비

- Docker, `python3`(+ `requests`), `node`
- 저장소에서 `npm ci`를 한 번 돌린 상태(`api_test.py`가 저장소의 `socket.io-client`를 쓴다)
- 화면 검사를 하려면 Playwright: 저장소 밖 아무 폴더에서 `npm i playwright && npx playwright install chromium` 후 그 폴더의 `node_modules` 경로를 `PLAYWRIGHT_NODE_PATH`로 준다
- 검사할 이미지(새 버전)와, 업그레이드·대조 검사에 쓸 **직전 fix 버전 이미지**. 로컬(Apple Silicon)에서는 같은 아키텍처 이미지가 빠르다. `linux/amd64` 이미지는 에뮬레이션으로 돌아가 기동이 느릴 뿐 결과는 같다
- 쓰는 포트: 3993, 3994, 3999, 8201~8208, 8211, 8212, 18082(가짜 모델 서버), 18090(가짜 메일 API), 18095(가짜 SSO)

## 실행

```bash
export PLAYWRIGHT_NODE_PATH=<playwright 를 설치한 폴더>/node_modules
scripts/verify/run.sh all ax/open-webui:<새 버전> ax/open-webui:<직전 fix 버전>
scripts/verify/run.sh load ax/open-webui:<새 버전> ax/open-webui:<직전 fix 버전>   # 한 단계만
```

결과는 `$OWUI_VERIFY_WORK`(기본 `/tmp/owui-verify`)의 `logs/`에 단계별로 남고, 마지막에 요약이 찍힌다. 화면 캡처는 `shots/`.
전체는 로컬 아키텍처 이미지로 40분쯤 걸린다(브라우저 시계 검사가 토큰 수명 3분을 실제로 기다린다).

| 단계 | 내용 | 스크립트 |
|---|---|---|
| `upgrade` | 직전 버전으로 만든 PostgreSQL DB(계정·대화·API 키·자동화·설정·고정 노트·비활성 계정)를 새 이미지로 올린 뒤 스키마·데이터·로그인 확인. 이어서 같은 DB로 관리자 화면 비교(사용자용 웹 ↔ 관리자용 웹), 대화 자동 삭제, 운영 스크립트 3종 | `seed_old.py`, `upgrade_check.py`, `admin_parity.py`, `pw/admin_hidden.cjs`, `chat_delete_test.py`, `../cleanup_chats.sh` 등 |
| `api` | 단일 세션(JTI), 세션 연장, 로그아웃, 네이티브 세션 차단, 비밀번호 정책, `/api/config`, API 키, 업로드 확장자 문구. `DISABLE_ADMIN` 서버에서 한 번 더 | `api_test.py` |
| `restrict` | 같은 DB를 보는 관리자용 웹과 사용자용 웹(`DISABLE_ADMIN`)에서, 관리자 계정이 남의 캔버스·아티팩트·노트에 HTTP·웹소켓·내장 도구로 접근해 본다. 관리자용 웹에서는 되고 사용자용 웹에서는 전부 거절이어야 한다 | `restrict_test.py` |
| `load` | 일반 사용자 계정으로 채팅 40건·100건을 두 번씩 한꺼번에 보낸다(DB 풀 기본값). 전부 정상, 서버 로그의 `QueuePool limit`·`Model not found` 0줄이어야 한다. 직전 버전 이미지를 주면 같은 시험을 대조로 돌린다 | `../load_test.py` |
| `mask` | 외부 모델 서버 오류 원문이 나가지 않는지 — HTTP 오류 응답(`mask_test.py`), **응답 도중(HTTP 200 안)의 오류**를 실제 채팅 화면으로 보내 화면·토스트·웹소켓 프레임·저장된 대화까지(`pw/stream_error.cjs`). 파일 처리 실패 문구(`file_error_test.py`). 옛 방식(`def`) Filter 자동 변환(`filter_test.py`) | 왼쪽 + `fake_llm.py` |
| `mail` | 비밀번호 재설정(메일 API·사원번호 방식) | `mailapi/` |
| `sso` | SSO 단위 테스트(이미지 안)와 통합 검사 | `sso/`, `backend/open_webui/test/test_sso_client.py` |
| `archive` | 보관된 계정이 SSO 로그인·비밀번호 재설정에서 막히고 복원하면 풀리는지 | `archive_test.py` |
| `ui` | 타이머 자리(화면·폭별로 맨 위에 하나), 타이머 동작, 설정 창·모바일 탭 서랍, 브라우저 시계 ±180초 세션, 토큰 수명 표기, SSO 화면, 아이디·비밀번호 찾기 화면 | `pw/*.cjs` |
| `uimisc` | 이용 동의 모달(닫히지 않는지, **설정·관리 화면으로 바로 들어와도 맨 위에 뜨는지**), 기능 토글의 모든 입구 — 웹페이지 첨부(입력 메뉴, `#`·`@` 명령, 주소창 `?load-url=`), 화면 캡처(채널 입력창, 통화 화면의 카메라), 개인정보 입력 | `pw/ui_misc.cjs` |
| `offline` | `--network none` 컨테이너에서 기동·가입·업로드·임베딩 | `offline_check.py` |

`upgrade`의 운영 스크립트 검사는 postgres 컨테이너에 `bash`를 설치하므로 인터넷이 필요하다.

## 결과를 읽는 법

- 각 스크립트는 `PASS`/`FAIL` 줄과 마지막 `RESULT pass=N fail=M`을 찍는다. 요약의 각 줄이 `ok`이고 마지막에 **`전체: 통과`**(종료 코드 0)가 나와야 한다. 결과 줄이 없는 단계(스크립트가 실행되지 못한 경우)와 건너뛴 화면 검사도 실패로 센다.
- **실패가 나오면 직전 버전 이미지에 같은 단계를 돌려 본다**(`run.sh <단계> <직전 이미지>`). 거기서도 똑같이 실패하면 제품이 아니라 스크립트나 준비 과정의 문제다. 0.14.1 이식 때 이렇게 가려낸 실패가 여럿 있었다.
- `load`는 새 버전의 네 단계가 전부 정상(`RESULT: ALL OK`)이고 서버 로그의 `QueuePool limit`·`Model not found` 줄 수가 0인지로 판정한다. 직전 버전 대조는 판정하지 않고 분포만 찍는다(0.14.0-fix1 은 30초 대기와 오류가 섞여 나온다). 응답 시간의 최댓값도 같이 볼 것. 이 단계만 가짜 모델 서버를 같은 Docker 네트워크 안의 컨테이너로 띄운다 — PC 에 띄우고 `host.docker.internal`로 부르면 Docker Desktop(Mac)에서 동시 100건 가운데 몇 건이 35~70초 늦게 닿는 일이 있었다(응답은 200, 서버 로그에 오류 없음. 50회에 5회꼴이었고, 네트워크 안에 두자 50회 5,000건에서 한 번도 나오지 않았다).

## 부하 테스트 (`../load_test.py`)

동시 요청을 보내는 스크립트는 `scripts/load_test.py` 하나다. `run.sh load`가 시험용 서버에 이것을 돌리고, 운영 서버에도 같은 파일을 쓴다.

```bash
docker cp scripts/load_test.py <웹 컨테이너>:/tmp/load_test.py
docker exec -it -e LOADTEST_PASSWORD='<시험 계정 비밀번호>' <웹 컨테이너> \
    python3 /tmp/load_test.py --base http://localhost:8080 --email <시험 계정> --model <모델 id>
```

- **ASCII(영문)로만 쓴 파일이다.** 폐쇄망 서버로 손으로 옮기는 파일인데, 옮기는 경로가 인코딩을 바꾸면(UTF-8 → CP949) 한글이 든 파이썬 파일은 `'utf-8' codec can't decode byte …`로 실행되지 않는다(실제로 났다). 고칠 때도 ASCII를 지킬 것: `python3 -c "open('scripts/load_test.py', encoding='ascii').read()"`
- 파이썬 표준 라이브러리만 쓴다. 이미지에 들어 있지 않으므로 파일을 복사해 넣거나, 서버에 닿는 PC에서 `--base <서버 주소>`로 돌린다. 옵션은 `--help`, 운영에서 쓸 때의 주의는 `UPGRADE_GUIDE_to_0.14.1.md` 9장.
- 시나리오: `chat`(기본), `models`, `session`, `chats`, `open`(화면 열기). `--scenarios chat,open`처럼 고른다.
- 동시 건수를 `5,10,20,30,40`으로 올려 가며 보내고, **실패가 나오면 서버가 다시 정상이 되는 것을 확인한 뒤 멈춘다**(`--keep-going`이면 끝까지). 마지막 줄과 종료 코드: `RESULT: ALL OK` 0, `RESULT: FAILURES` 1, `RESULT: SERVER DID NOT RECOVER` 3(실패 뒤 혼자 보낸 요청이 정상으로 돌아오지 않았다), 시작하지 못하면 2.
- 시험이 토큰 수명보다 길어지면 스스로 다시 로그인한다(`--email`로 로그인한 경우).
- **만들거나 지우는 것이 없다.** 조회와, 대화로 저장되지 않는 채팅 요청(`chat_id` 없이 보내는 `/api/chat/completions`)만 보낸다. 0.14.0-fix1·0.14.1-fix1 시험용 서버에서 돌리기 전후로 모든 테이블(59개·64개)의 행 수가 같았다. 바뀌는 것은 시험 계정의 로그인 세션뿐이고, 끝날 때 스스로 로그아웃한다.
- `chat`은 실제 모델 서버를 부른다(질문 `hi`, `max_tokens` 8).

### 채팅의 `Model not found`를 재현해 알아낸 것 (0.14.0-fix1)

운영에서 보고된 `Error processing chat metadata: Model not found`를 같은 이미지로 재현했다. 모델과 권한은 그대로 둔 채 동시 채팅만 늘렸다.

| 설정 | 결과 |
|---|---|
| 0.14.0-fix1, DB 풀 기본값(5+10, 대기 30초) | 20건까지 정상, 30~40건에서 실패 시작(실행마다 다르다) |
| 0.14.0-fix1, `DATABASE_POOL_SIZE=2`·`DATABASE_POOL_TIMEOUT=5` | 혼자는 정상, **동시 2건부터** 실패 — 문턱이 풀 크기를 따라 움직인다. 몇 건만으로 빨리 재현할 때 쓴다 |
| 0.14.0-fix1, `DATABASE_ENABLE_SESSION_SHARING=true` | 60건까지 정상 |
| 0.14.0-fix1, `DATABASE_POOL_SIZE=30`·`DATABASE_POOL_MAX_OVERFLOW=30` | 60건까지 정상. 문턱이 올라갈 뿐이다 — 60건에서 DB 연결이 상한 60개까지 찼다 |
| 0.14.1-fix1, DB 풀 기본값 | 60건까지 정상 |

- **`Model not found`는 DB 연결 부족이 드러나는 여러 모습 가운데 하나다.** 같은 상황에서 `QueuePool limit …`가 그대로 담긴 400, 500도 섞여 나온다.
- 실패가 나는 단계에서는 **성공한 요청까지 풀 대기 시간(30초)만큼 늦게 끝난다.** `Model not found`는 그 두 배(60초) 뒤에 나온다 — 모델 조회가 두 번이고 각각 대기 시간을 다 쓴다(대기 5초로 줄이면 정확히 10초).
- 실패하는 순간 DB 연결(`pg_stat_activity`)은 풀 상한 15개에 닿고 **전부 `idle in transaction`**이다. 연결 하나를 쥔 요청들이 서로 두 번째 연결을 기다리는 상태다.
- `Model not found`가 나도 `QueuePool limit` 로그는 한 줄도 안 남을 수 있다. 모델 조회가 DB 오류를 로그 없이 삼키기 때문이다.
- **실패하는 것은 채팅뿐이다.** `models`·`session`·`chats`·`open`은 0.14.0-fix1에서도 동시 60건까지 정상이었다.

## 버전을 올릴 때 손볼 곳

- 기대하는 버전과 alembic head는 저장소에서 읽는다(`_expect.py`: `package.json`의 `version`, 마이그레이션 파일의 head). 고칠 필요 없다.
- **`seed_old.py`와 `upgrade_check.py`의 "버전 고유" 표시 부분**은 그 버전의 마이그레이션이 바꾸는 데이터를 만들고 확인한다(현재: 0.14.0 → 0.14.1의 `auth.active` → `user.archived_at`, `pinned_note` → `resource_pin`, 신규 테이블). 다음 이식에서는 새 버전의 마이그레이션(`git diff <이전 태그> <새 태그> -- backend/open_webui/migrations/versions`)에 맞춰 바꾼다. `seed_old.py`가 부르는 API(대화·자동화·노트 생성)의 본문 형식도 직전 버전 기준이라 버전이 바뀌면 맞춰야 할 수 있다.
- 업스트림이 새 화면(화면 전체를 덮는 창, 새 경로)을 만들면 `pw/timer_shots.cjs`의 화면 목록과 `pw/canvas_probe.cjs`에 더한다. 타이머는 DOM에 있는지가 아니라 **맨 위에 실제로 보이는지**(`elementFromPoint`)로 센다.
- `pw/admin_hidden.cjs`는 "관리자 계정에만 보이는 버튼·링크"를 찾는다. 계정마다 다른 개인 자료가 섞이면 오탐이 나므로 `admin_parity.py`가 두 계정의 자료를 맞춘다. `seed_old.py`를 바꾸면 이쪽도 같이 본다.
- 화면 문구·역할 이름이 바뀌면 `pw/*.cjs`의 선택자(한글 문구)를 맞춘다.

## 화면 검사 스크립트를 고칠 때

- `pw/` 의 스크립트는 확장자가 **`.cjs`** 다. 저장소의 `package.json` 이 `"type": "module"` 이라 `.js` 로 두면 `require` 가 동작하지 않는다.
- 입력창은 쓰던 글을 기억한다. 명령(`#`, `@`)을 치기 전에 비울 것. 탭 구조 때문에 같은 `id` 의 버튼이 뒤에 깔린 화면에도 있을 수 있으니 보이는 것을 고른다(`:visible`).
- 통화 화면은 가짜 마이크로 연다(`--use-fake-device-for-media-stream`).

## 이 묶음이 보지 않는 것

Responses API 경로의 응답 도중 오류(가짜 서버가 그 경로를 흉내 내지 않는다), 실제 사내 SSO·메일 API·인사 API 연동, 벡터 DB의 기존 컬렉션, Tika/HWP 업로드, LDAP·OAuth 로그인, 업무 연동 Filter, 운영 DB 규모의 마이그레이션 시간. 이것들은 적용 가이드의 리허설 단계에서 확인한다.

## 관련 도구

- `../prebuilt_dockerfile.py` — 호스트에서 빌드한 프런트를 그대로 넣는 Dockerfile 변형을 만든다(Docker VM 메모리가 프런트 빌드에 모자랄 때. 배포 이미지는 이 방법으로 만든다).
