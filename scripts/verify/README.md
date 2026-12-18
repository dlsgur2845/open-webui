# 커스텀 검증 스크립트

업스트림 버전을 올리거나 커스텀을 고친 뒤, 이 포크의 커스텀이 그대로 동작하는지 확인하는 스크립트 묶음이다.
항목과 판정 기준은 `CUSTOMIZATIONS_<버전>.md`의 "6. 검증"과 짝을 이룬다.

**개발 PC에서 돌린다.** 운영 서버용이 아니다. 계정·사번·주소는 전부 지어낸 값이고(`example.com`, 사번 `1000001`…), 모델 서버·SSO 서버·메일 API는 이 폴더의 가짜 서버가 대신한다. 실제 사내 주소나 식별자를 여기에 넣지 말 것(이 저장소는 공개다).

## 준비

- Docker, `python3`(+ `requests`), `node`
- 저장소에서 `npm ci`를 한 번 돌린 상태(`api_test.py`가 저장소의 `socket.io-client`를 쓴다)
- 화면 검사를 하려면 Playwright: 저장소 밖 아무 폴더에서 `npm i playwright && npx playwright install chromium` 후 그 폴더의 `node_modules` 경로를 `PLAYWRIGHT_NODE_PATH`로 준다
- 검사할 이미지(새 버전)와, 업그레이드·대조 검사에 쓸 **직전 fix 버전 이미지**. 로컬(Apple Silicon)에서는 같은 아키텍처 이미지가 빠르다. `linux/amd64` 이미지는 에뮬레이션으로 돌아가 기동이 느릴 뿐 결과는 같다
- 쓰는 포트: 3993, 3994, 3999, 8201~8208, 18082(가짜 모델 서버), 18090(가짜 메일 API), 18095(가짜 SSO)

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
| `load` | 일반 사용자 40명이 채팅 40건·100건을 한꺼번에 보낸다(DB 풀 기본값). 전부 200, 서버 로그의 `QueuePool limit`·`Model not found` 0줄이어야 한다. 직전 버전 이미지를 주면 같은 시험을 대조로 돌린다 | `load_test.py` |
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
- `load`는 새 버전의 응답이 전부 `status=200`이고 서버 로그의 `QueuePool limit`·`Model not found` 줄 수가 0인지로 판정한다. 직전 버전 대조는 판정하지 않고 분포만 찍는다(0.14.0-fix1 은 30초 대기와 오류가 섞여 나온다). 응답 시간의 최댓값도 같이 볼 것.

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
