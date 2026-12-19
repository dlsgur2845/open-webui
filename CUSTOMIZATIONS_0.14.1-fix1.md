# Open WebUI 0.14.1 커스터마이징 명세 (브랜치 `0.14.1-fix1` 계열, 현행 `0.14.1-fix1`)

> **문서 목적**: 순정 Open WebUI **0.14.1**(태그 `v0.14.1`, 커밋 `1a60bc562`) 대비 이 저장소에 적용된 **모든 커스텀 사항**과, 그것을 차기 업스트림 버전 위에 다시 얹는 절차를 기술한다.
>
> - **비교 기준**: `v0.14.1` ↔ 브랜치 `0.14.1-fix1` (이 문서 이름은 계열 첫 버전을 따르고, fix1.x 는 여기에 이어 적는다)
> - **이전 기준**: `0.14.0-fix1` (문서 `CUSTOMIZATIONS_0.14.0-fix1.md` — 대체됨, 역사적 기록. 0.14.0 이식의 검증 기록은 그 문서에 있다)
> - **작성일**: 2026-12-18. 모든 내용은 `git diff v0.14.1` 및 실제 트리 기준이다.
> - 코드 인용은 최소화했다. 각 항목의 **파일·함수 이름**으로 찾고, 라인 번호에 의존하지 말 것.

**버전 이력**

| 버전 | 내용 | DB 변경 |
|---|---|---|
| `0.14.1-fix1` | 0.14.0-fix1 의 커스텀 전부를 v0.14.1 로 이식. 새로 만든 기능은 없다. 이식하면서 바뀐 것: ① 계정 비활성 판정이 `auth.active` → `user.archived_at`(SSO·비밀번호 재설정, §2.7·§2.8) ② `restrict_admin` 적용 지점 1곳 추가(아티팩트 페이지, §2.3). **이식 뒤 독립 점검에서 찾아 보강한 것**(0.14.0-fix1 에도 있던 빈틈 포함): ③ 사용자를 DB 에서 다시 읽는 내장 도구·웹소켓 핸들러·방 내보내기에도 `restrict_admin` 적용(§2.3) ④ 응답 도중(HTTP 200 안)에 온 모델 서버 오류의 원문 은닉(§2.1) ⑤ 파일 처리 실패 문구 은닉(§2.2) ⑥ 웹페이지 첨부·화면 캡처 토글이 닿지 않던 입구 막음(§3.2) ⑦ 이용 동의 창이 설정 창에 가려지던 문제, 제목 한글화(§3.1) ⑧ 채팅 개요의 오류 원문 표시, 토스트의 고정 문구 번역(§3.3). 올린 이유: 업스트림 보안 수정, 그리고 **동시 요청이 몰릴 때 DB 연결 풀이 막히던 버그의 수정**(운영에서 보고된 채팅 중 `Model not found`의 원인으로 본다 — 같은 이미지에서 재현, §5) | 업스트림 리비전 5개 + merge 리비전 `d4f6b8c0e2a3` (§1.4). **`auth.active` 열이 삭제되고 `pinned_note` 테이블이 `resource_pin`으로 바뀐다 — 구 이미지로 되돌릴 수 없다** |

---

## 0. 한눈에 보기

| # | 커스텀 | 핵심 파일 | 0.14.1 이식 시 달라진 점 |
|---|---|---|---|
| A1 | JWT 기본 수명 24h | `config.py` | 변화 없음 |
| A2 | JTI 단일 세션 강제 | `utils/auth.py`, `models/auths.py`, `routers/auths.py` | 변화 없음 (검사 위치는 0.14.0 과 같은 `get_token_user`) |
| A3 | `POST /auths/refresh` + `server_timestamp` + `features.jwt_expires_in` | `routers/auths.py`, `models/auths.py`, `main.py` | 변화 없음 |
| A4 | alembic: `auth.token_jti` + merge 리비전 | `migrations/versions/` | merge 리비전 `d4f6b8c0e2a3` 추가 (§1.4) |
| A5 | 토큰 저장소 sessionStorage | `src/` 280개 파일 | 스크립트 재실행. 로그아웃 정리 지점 17곳(0.14.0 과 같다) |
| A6 | 세션 타이머·배지·만료 모달·자동 갱신·탭 동기화·시계차 보정 | `src/routes/(app)/+layout.svelte`, `src/routes/+layout.svelte`, `src/lib/components/layout/SessionTimer.svelte`, `src/lib/utils/sessionTimer.ts`, 업스트림 `chat/Tabs.svelte`·`chat/Navbar.svelte`·`chat/SettingsModal.svelte`(한 곳씩) | 변화 없음. 0.14.1 의 새 화면(라이브러리·캔버스·아티팩트)은 기존 자리로 덮인다 (§1.6) |
| B1 | 외부 LLM 오류 마스킹, 연결검증 400 통일 | `routers/ollama.py`, `routers/openai.py`, `main.py`, **`utils/middleware.py`** | **응답 도중(HTTP 200 안)에 온 오류도 가린다** — 스트림의 error 청크·`finish_reason == 'error'`·접두 없는 JSON 줄, 비스트리밍 본문의 error, Responses API 의 error (§2.1) |
| B2 | 업로드 확장자 메시지 은닉, **파일 처리 실패 문구 은닉** | `routers/files.py`, `routers/retrieval.py`, `constants.py` | **처리 실패의 원문(추출·임베딩 서버 주소나 응답) 대신 고정 문구** `FILE_PROCESSING_FAILED` (§2.2) |
| B3 | `DISABLE_ADMIN` | `env.py`, `utils/auth.py`, `main.py`, `utils/artifacts.py`, `tools/builtin.py`, `socket/main.py`, `routers/artifacts.py`·`canvases.py`·`notes.py`, `src/routes/(app)/admin/+layout.svelte` | `restrict_admin` 적용 지점 추가 — 아티팩트 페이지(`utils/artifacts.py::get_artifact_page`), **내장 도구 8곳(`tools/builtin.py`), 웹소켓 핸들러 6곳(`socket/main.py`), 권한 회수 때 방에서 내보내는 처리 3곳(`routers/artifacts.py`·`canvases.py`·`notes.py`)** (§2.3). `/api/config` 의 `get_token_user` 호출에서 업스트림이 `try/except` 를 없앴다(주석만 다시 얹음) |
| B4 | 백엔드 메시지 한글화 | `constants.py` | 변화 없음 (업스트림의 키 추가·삭제 없음) |
| B5 | 비밀번호 정책 | `utils/auth.py`, `env.py`, 호출부 4곳 | 변화 없음 |
| B6 | 기능 토글 3종 | `config.py`, `main.py`, 프런트 9곳 | `EntryRow.svelte` 는 import 한 줄이 충돌 → 둘 다 import. **토글이 닿지 않던 입구를 막았다** — 웹페이지 첨부: `#`·`@` 명령과 주소창 파라미터, 화면 캡처: 채널 입력창과 통화 화면의 카메라 (§3.2) |
| B7 | 대화 자동 삭제 | `config.py`, `main.py`, `models/chats.py` | 변화 없음 (업스트림의 채팅 삭제 정리 목록이 0.14.0 과 같다) |
| B8 | Tika 로깅·에러 처리 | `retrieval/loaders/main.py` | 변화 없음 |
| B9 | 인사·조직 일일 동기화 | `utils/hr_sync.py`, `main.py` | 변화 없음 |
| B10 | 기동 시 alembic 실행, 구 포크 stamp 교정 | `backend/start.sh`, `migrations/env.py` | 변화 없음 |
| B11 | 비밀번호 재설정(메일 인증코드) | `routers/password_reset.py`, `utils/mailer.py`, `main.py`, `components/auth/PasswordReset.svelte`, `components/common/CodeInput.svelte`, `src/routes/auth/+page.svelte` | **대상 판정의 "비활성 계정" 조건이 `auth.active` → `user.archived_at`** (§2.7). 기본 꺼짐 |
| B12 | 사내 SSO 자동 로그인 (`GET /login`) | `utils/sso_client.py`, `routers/sso.py`, `main.py`, `test/test_sso_client.py`, `src/routes/+layout.svelte` | **"비활성 계정" 조건이 `auth.active` → `user.archived_at`** (§2.8). 기본 꺼짐 |
| C1 | 이용 동의 모달, 변경 내역 자동 팝업 제거 | `AgreementModal.svelte`, `static/agreement.md`, `Modal.svelte`, ko-KR 번역 | **동의 창을 다른 창보다 위에 띄운다**(설정 화면으로 바로 들어오면 가려졌다). 제목 한글화 (§3.1) |
| C2 | 오류 문구 일반화 | `Error.svelte`, `apis/files`, `MessageInput.svelte`, `Account.svelte`, `Overview/Node.svelte`, `Chat.svelte`, ko-KR 번역 | **채팅 개요(Overview)의 오류 원문 표시를 고정 문구로**, 토스트에 나오는 고정 문구를 번역 (§3.3) |
| D1 | 비루트 이미지, 파싱 의존성 | `Dockerfile` | 3지점 그대로. 업스트림이 파이썬 바이트코드를 미리 컴파일하도록 바꿔 이미지가 커졌다 (§4.1) |
| D2 | compose, 운영 스크립트 3종 | `docker-compose.yaml`, `scripts/*.sh` | 변화 없음 (새 스키마에서 그대로 동작) |

규모: `v0.14.1` 대비 문서와 검증 스크립트(`scripts/verify/`)를 뺀 변경 파일 343개(+6,856 / −1,598). 그중 `src/`가 300개이고 259개는 토큰 저장소 치환 단독 변경이다. 치환을 뺀 커스텀 패치는 파일 84개(백엔드·설정·스크립트 43개, `src/` 41개)다.

---

## 공통 주의사항

1. **라인 번호가 아니라 코드 문맥으로 이식한다.**
2. **업스트림이 이미 흡수한 것은 중복 적용하지 않는다.** 0.14.1 기준 흡수·변화 목록은 §5.
3. **설정은 DB `config` 테이블이 env보다 우선한다.** `ENABLE_PERSISTENT_CONFIG`는 기본값(`true`) 그대로 쓴다. `DEFAULT_CONFIG`에 등록된 키는 DB에 행이 없을 때만 env 값이 시드된다. 그래서 **env 없이 한 번이라도 기동하면 기본값이 행으로 굳는다**(리허설에서 `CHAT_DELETE_ENABLED` 없이 먼저 띄운 DB는 이후 env를 줘도 `chat.delete.enable=false`였다). 기존 설치본에서 값을 바꾸려면 DB를 직접 고친다(`value`는 JSON 컬럼).
   ```sql
   UPDATE config SET value = 'false'::json, updated_at = EXTRACT(EPOCH FROM NOW())::bigint
   WHERE key IN ('ui.enable_webpage_attachment', 'ui.enable_user_personal_info');
   ```
4. **alembic: 기존 커스텀 리비전의 `down_revision`을 바꾸지 않는다.** merge 리비전을 추가한다 (§1.4). 이전 문서의 "down_revision을 새 head로 갱신" 지침은 **운영 DB를 깨뜨리므로 폐기**했다.
5. **시간 검증은 서버에서만 한다.** 프런트는 `server_timestamp`로 clockSkew를 보정해 표시·타이머에만 쓴다.
6. **업스트림 라이선스 표시를 건드리지 않는다.** 0.13.x부터 소스 곳곳에 `LICENSE covers this Open WebUI ... identifier. Do not alter, remove, obscure, or replace it` 주석이 붙어 있다. 이 주석이 붙은 문자열·UI는 번역·치환·삭제하지 않는다. 이식 전 `grep -rn "LICENSE covers" backend src`로 접점을 확인할 것.
7. **이 저장소는 공개다.** 사내 식별자(API 주소·헤더·기관 코드 등)는 코드·문서·compose에 넣지 않고 배포 서버 compose에만 둔다.
8. 빌드·배포·테스트 규칙은 `CLAUDE.md`를 따른다.

---

## 차기 버전 업그레이드 절차

0.10.2 → 0.13.5, 0.13.5 → 0.14.0, 0.14.0 → 0.14.1 이식에서 실제로 쓴 방법이다. 커밋을 하나씩 cherry-pick하는 것보다 충돌이 훨씬 적다. 0.14.1 이식에서는 패치 대상 68개 파일 중 63개가 그대로 적용됐고 5개(각 1곳)가 충돌했다 — 같은 두 버전을 `git merge`로 합치면 40개 파일이 충돌한다(대부분 토큰 저장소 치환 줄).

1. **대상 태그 확보·브랜치 생성**
   ```bash
   git ls-remote --tags --refs https://github.com/open-webui/open-webui.git | sort -V | tail   # 최신 태그 확인
   git fetch --no-tags https://github.com/open-webui/open-webui.git refs/tags/vX.Y.Z:refs/tags/vX.Y.Z
   git ls-remote --heads origin 'X.Y*'          # 리모트에 같은 이름 브랜치가 없는지 확인
   git checkout -b X.Y.Z-fix1 vX.Y.Z
   ```
2. **"기계적 치환을 뺀" 커스텀 패치 만들기** — 이전 fix 브랜치를 임시 worktree로 꺼내 토큰 저장소 치환을 되돌린 뒤 이전 업스트림 태그와 diff를 뜬다. 이렇게 해야 수백 개 파일의 한 줄짜리 치환이 충돌을 일으키지 않는다.
   ```bash
   git worktree add --detach /tmp/prev <이전 fix 브랜치>
   cd /tmp/prev
   grep -rl "sessionStorage\.token\|sessionStorage.getItem('token')\|sessionStorage.setItem('token'" src | xargs sed -i '' \
     -e "s/sessionStorage\.token/localStorage.token/g" \
     -e "s/sessionStorage\.getItem('token')/localStorage.getItem('token')/g" \
     -e "s/sessionStorage\.setItem('token'/localStorage.setItem('token'/g"
   git diff <이전 업스트림 태그> -- . ':(exclude,glob)*.md' ':!package.json' > /tmp/custom.patch
   ```
   (GNU sed에서는 `-i ''` 대신 `-i`.) 루트의 문서(`*.md`)는 패치에서 빼고 따로 가져온다(`git checkout <이전 fix 브랜치> -- CLAUDE.md 'CUSTOMIZATIONS_*.md' 'UPGRADE_GUIDE_*.md' MIGRATION_RUNBOOK_to_0.10.2.md`). **`':!*.md'`로 쓰면 `static/agreement.md`까지 빠지므로** 반드시 `glob` 형태로 루트만 제외할 것 — 0.13.5 이식 때 실제로 이 파일이 누락됐다가 검증 단계에서 발견됐다.
3. **3-way 적용 후 충돌 해소** — `git apply -3 --whitespace=nowarn /tmp/custom.patch`. `error: <파일>: does not match index`로 전체가 취소되면(브랜치를 막 만든 직후에 생긴다) `git update-index -q --refresh` 뒤에 다시 실행한다. 충돌 파일을 이 문서의 해당 절을 보며 푼다. **"깨끗이 적용됨"으로 나온 파일도 의미가 맞는지 다시 읽을 것**(주변 구조가 바뀌었을 수 있다).
   - **충돌 표시의 `ours` 쪽만 골라도 업스트림 원본이 복원되지 않을 수 있다.** 0.14.0 이식에서 `chat/Settings/Account.svelte`가 그랬다(두 충돌 구간 사이의 공통 줄이 잘려 성별 선택 항목이 사라졌다). 충돌을 푼 파일은 반드시 `git diff v<새 버전> -- <파일>`로 **의도한 줄만 다른지** 확인하고, 어긋나면 업스트림 원본에서 커스텀을 다시 얹는다.
   - **적용 뒤 파일별 대조**: 이전 버전의 `git diff <이전 태그> -- <파일>`과 새 트리의 `git diff <새 태그> -- <파일>`에서 `+`/`-` 줄만 뽑아 비교하면, 의도하지 않게 달라진 파일이 바로 드러난다(0.14.1 이식에서는 충돌을 푼 파일과 일부러 고친 파일만 달랐다).
   - `static/pyodide/pyodide-lock.json`은 커스텀 대상이 아니다. 충돌하면 업스트림 것을 쓴다(`git checkout v<새 버전> -- static/pyodide/pyodide-lock.json`).
4. **토큰 저장소 치환 재실행** (§1.5 스크립트) → grep 검증. `localStorage.removeItem('token')`이 늘었으면 새 지점마다 `sessionStorage.removeItem('token');`을 병기한다.
5. **alembic merge 리비전 추가** (§1.4).
6. **신규 접점 전수 조사** — 아래 grep으로 업스트림이 새로 만든 지점을 찾아 같은 원칙을 적용한다.
   ```bash
   grep -rn "create_token(" backend/open_webui            # 클라이언트로 나가는 세션 토큰 발급 지점
   grep -rn "get_token_user\|get_auth_user_session" backend/open_webui   # 토큰·계정으로 사용자를 만들어 내는 지점 (JTI 검사, restrict_admin)
   grep -rn "'typ'" backend/open_webui                    # 새 내부 토큰 종류 (JTI 면제 목록 검토)
   grep -rn "validate_password(" backend/open_webui       # user_data 전달 누락
   grep -n "upstream_error" backend/open_webui/routers/*.py   # 외부 오류 본문을 그대로 내보내는 지점
   grep -rn "localStorage.removeItem('token')" src        # sessionStorage 병기 누락
   grep -rn "LICENSE covers" backend src                  # 건드리면 안 되는 지점
   grep -n "update_user_password_by_id\|disconnect_user_sessions" backend/open_webui/routers/auths.py   # 비밀번호 변경 경로가 바뀌면 routers/password_reset.py 도 맞출 것
   grep -rn "archived_at" backend/open_webui/utils/auth.py backend/open_webui/routers/auths.py   # 로그인 가능 여부를 가르는 조건이 바뀌면 routers/sso.py, routers/password_reset.py 도 맞출 것
   grep -n "Users.get_user_by_id(" backend/open_webui/socket/main.py backend/open_webui/tools/builtin.py   # 실행 사용자를 DB 에서 다시 읽는 곳 — 전부 restrict_admin(...) 으로 감싸져 있어야 한다 (§2.3)
   grep -rn "role != 'admin'\|role == 'admin'" backend/open_webui/routers backend/open_webui/utils --include="*.py" | grep -v "user.role\|restrict_admin"   # 요청 사용자가 아닌 객체의 role 을 보는 곳(방 내보내기 등)
   grep -n "'error'" backend/open_webui/utils/middleware.py   # 응답 도중의 오류를 화면·DB 로 내보내는 곳 — mask_provider_error 를 거치는지 (§2.1)
   grep -rn "uploadWeb\|screenCaptureHandler\|startCamera\|getDisplayMedia\|getUserMedia" src/lib/components --include="*.svelte" -l   # 웹페이지 첨부·화면 캡처의 입구 — 토글에 묶여 있는지 (§3.2)
   ```
   업스트림 마이그레이션이 **열이나 테이블을 지우는지**도 본다(`git diff <이전 태그> <새 태그> -- backend/open_webui/migrations/versions | grep -n "drop_column\|drop_table"`). 지워지는 것을 커스텀 코드가 읽고 있으면 기동은 되고 그 기능만 실행 중에 죽는다 — 0.14.1 의 `auth.active` 삭제가 그랬다.
7. **버전·태그 갱신** — `package.json` version = 브랜치명, compose 이미지 태그.
8. **빌드·검증** (§6, 스크립트는 `scripts/verify/` — `scripts/verify/run.sh all <새 이미지> <직전 이미지>`) → **폐쇄망 적용 가이드 작성**(`UPGRADE_GUIDE_to_0.14.1.md`를 틀로 사용) → **이 문서를 새 버전 기준으로 재작성**하고 구 문서에 대체 배너, `CLAUDE.md` 참조 갱신.
   - **이식이 끝나면 '반대 방향' 점검을 따로 한다.** 패치 대조는 "옛 커스텀이 그대로 옮겨졌는가"만 본다. 업스트림이 새로 만든 코드에 같은 원칙(오류 은닉, 단일 세션, 관리자 낮춤, 기능 토글, 타이머 가림)이 빠진 곳은 따로 찾아야 한다 — 0.14.1 에서는 이 점검에서 새 내장 도구·소켓 핸들러의 관리자 낮춤 누락, 첨부 칩의 오류 원문 표시가 나왔고, 이전 버전부터 있던 빈틈(응답 도중 오류, 토글 우회 입구, 동의 창 가림)도 함께 드러났다.
   - 화면 검사에서는 **타이머가 맨 위에 실제로 보이는지**를 본다. 업스트림이 화면 전체를 덮는 창이나 서랍을 새로 만들면 DOM에는 타이머가 있어도 가려진다(0.14.0의 설정 창·모바일 탭 서랍이 그랬다).

---

# 1. 인증 / 세션 / 토큰

**0.14.1 업스트림 인증 구조 (전제)**
- 모든 사람 로그인(password/ldap/signup/oauth/trusted header/MFA 완료)은 `utils/auth.py::create_signin_response` → `create_session_response`를 거친다. 세션 토큰은 `typ: 'session'`과 `auth_method`·`auth_time`·`session_stamp`·`mfa_verified` 클레임을 갖는다.
- **토큰 검증과 사용자 조회가 `utils/auth.py::get_token_user` 하나로 합쳐졌다**(0.14.0 신규). `Auths.get_auth_user_session`으로 auth·user·세션 행을 한 번에 읽고, 유효하면 사용자를, 아니면 `None`을 돌려준다. HTTP(`get_current_user`), 웹소켓(`get_verified_user_by_token`), `/api/config`가 모두 이 함수를 쓴다. `is_valid_token`은 이 함수의 결과가 `None`인지만 보는 얇은 래퍼로 남았다(`invalidate_token`이 쓴다).
- `auth.session_stamp`: 계정 단위 무효화 스탬프. 비밀번호 변경 등으로 바뀌면 그 계정의 모든 토큰이 무효가 된다.
- `auth_session` 테이블 + `/auths/sessions/*`: **네이티브(데스크톱) 클라이언트용** 지속 세션. 15분 액세스 토큰(`sid` 클레임)과 리프레시 토큰을 쓴다. 브라우저 세션과는 별개다. 0.14.0의 Tether(내 PC 연결)도 이 세션을 요구한다.
- `device_cookie`(0.14.0 신규): 비밀번호 로그인에 성공하면 `/api/v1/auths/signin` 경로에만 붙는 1년짜리 쿠키를 준다. 로그인 시도 횟수 제한을 "아는 기기"와 이메일로 나눠 세는 데만 쓰이고, `typ`이 달라 인증 토큰으로는 통하지 않는다.
- 연결된 머신의 터널 요청(0.14.0 신규): `get_current_user` 맨 앞의 `request.state.tunnel` 분기가 토큰 없이 그 머신 소유자로 인증한다.
- **계정 보관(0.14.1 신규)**: 계정을 막는 표시가 `auth.active`(불리언)에서 `user.archived_at`(시각)·`archived_by`로 바뀌었다. 관리자가 사용자 관리에서 "보관"하면 로그인이 막히고 열려 있던 세션도 끊긴다(`get_token_user`가 `None`). 데이터와 그룹은 남는다. SCIM의 `active=false`도 보관으로 처리된다. `is_verified_user(user)`가 "역할 + 보관 여부"를 함께 보는 공용 판정이다.
- 보기 전용 토큰(0.14.1 신규 `artifact_view`, 기존 `browser_view`): 아티팩트 페이지·머신의 브라우저 화면을 iframe으로 띄울 때 주소에 싣는 토큰이다. `typ`이 달라 일반 API 인증으로는 통하지 않고, `session_stamp`와 접근 권한을 요청마다 다시 본다. **JTI(단일 세션)에는 묶여 있지 않다** — 아래 "알려진 동작".
- 브라우저 세션의 **단일 세션 강제와 토큰 갱신은 업스트림에 없다** → 아래 커스텀이 계속 필요하다.

### 1.1 JWT 기본 수명 24h
- `config.py`: `JWT_EXPIRES_IN = os.getenv('JWT_EXPIRES_IN', '24h')` (업스트림 `'4w'`). 바로 아래 `SESSION_EXPIRES_IN`(네이티브 세션, 90d)은 업스트림 그대로.
- `auth.jwt_expiry`는 `DEFAULT_CONFIG` 키라 기존 DB에는 반영되지 않는다 — compose에 명시하고 DB 값을 확인할 것.

### 1.2 JTI 단일 세션 강제
사용자당 유효한 세션 토큰을 1개로 제한한다. `auth.token_jti`에 "현재 유효한 jti"를 저장하고 매 요청 대조한다.

| 지점 | 위치 | 내용 |
|---|---|---|
| 컬럼·모델 | `models/auths.py` | `Auth.token_jti`, `AuthModel.token_jti`, `update_user_token_jti_by_id` / `get_user_token_jti_by_id` (`update_user_password_by_id` 뒤) |
| 저장 | `utils/auth.py::create_session_response` — `create_token` 직후 | 새 토큰의 jti 저장. **모든 로그인 경로가 여기를 지나므로 이 한 곳이면 된다** |
| 검사 | `utils/auth.py::get_token_user` — `session_stamp`·토큰 종류 검사 바로 뒤 | 토큰 jti ≠ DB jti 이면 `None`. **HTTP(`get_current_user`)·웹소켓 접속(`user-join`)·30초 주기 소켓 재검증·`/api/config`가 모두 이 함수를 거친다.** 함수가 이미 읽어 온 `auth.token_jti`를 쓰므로 추가 조회가 없다 |
| 면제 | `utils/auth.py::JTI_EXEMPT_TOKEN_TYPES` | `automation`, `subagent` — 서버가 자동화·하위 에이전트 실행용으로 만드는 단명 토큰. 브라우저 로그인 세션이 아니다(인증 방식이 `session`인 도구 서버·연결에는 전달된다) |
| 네이티브 세션 차단 | `routers/sessions.py::native_sessions_disabled`(라우터 의존성), `get_token_user`의 `sid` 분기(업스트림의 세션 행 검사를 "항상 거절"로 바꿨다) | 아래 "알려진 동작" |
| 회전 | `routers/auths.py::refresh_session` | §1.3 |
| 해제 | `routers/auths.py::signout` — `invalidate_token` 직후 | **현재 유효한 토큰일 때만** DB jti를 비운다 |

**이식 이력에서 알아둘 것**
- `utils/oauth.py`는 직접 토큰을 발급하지 않는다(`create_signin_response` 사용) → **커스텀 없음, 업스트림과 동일**.
- 면제 조건은 화이트리스트 상수다. 새 내부 토큰 종류가 생기면 "사람의 로그인 세션이 아닌가"를 확인한 뒤에만 추가한다(기본은 검사 대상 = fail-closed). 0.14.0의 `device_cookie`, 0.14.1의 `artifact_view`는 업스트림의 종류 검사에서 걸러지므로(세션 토큰으로 통하지 않는다) 면제 목록에 넣을 필요가 없다.
- 검사는 HTTP 전용 함수가 아니라 **토큰 검증 공통 함수**에 둔다. 소켓 토큰은 30초마다 다시 검증되므로(`periodic_socket_authentication`), HTTP에서만 검사하면 다른 곳에서 재로그인한 뒤에도 이전 토큰으로 웹소켓 접속·수신이 계속된다(0.13.5 이식 때 실제로 재현됨). 0.14.0에서는 그 공통 함수가 `get_token_user`다.
- signout의 jti 해제에는 "현재 토큰일 때만" 조건이 있다. 업스트림 `invalidate_token`의 원칙("무효화된 토큰이 새 세션을 끊을 수 없다")과 맞춘 것이다.

**알려진 동작**
- **네이티브(데스크톱) 클라이언트 세션은 막혀 있다.** `/api/v1/auths/sessions/*` 전체가 403을 돌려주고(라우터 의존성), `sid` 클레임이 있는 토큰은 `get_token_user`에서 무효다. 이 채널은 브라우저 세션과 별개로 최대 90일 갱신되므로 열어 두면 로그아웃·재로그인 뒤에도 살아남는다(JTI 검사만으로는 HTTP만 막히고, 갱신과 웹소켓은 통했다 — 실제로 재현됨). 환경변수 스위치는 일부러 두지 않았다. 데스크톱 앱 연동이 필요해지면 단일 세션 정책에서 이 채널을 어떻게 다룰지부터 정해야 한다. 차기 버전에서 `routers/sessions.py`에 새 엔드포인트가 생겨도 라우터 의존성이라 자동으로 막힌다. **0.14.0의 Tether(내 PC를 머신으로 연결하는 데스크톱 기능, `routers/tether.py`)는 `sid` 세션을 요구하므로 이 포크에서는 쓸 수 없다.**
- 관리자 `POST /auths/add`가 돌려주는 토큰(업스트림 코드)은 jti를 저장하지 않으므로 사용할 수 없다. 새 사용자는 직접 로그인한다.
- WebSocket 인증(`get_verified_user_by_token`, `periodic_socket_authentication`)도 JTI 검사를 받는다. 그래서 **세션을 연장하면 소켓이 들고 있는 토큰도 바꿔 줘야 한다**(§1.6 "소켓 토큰 교체"). 빠뜨리면 연장할 때마다 최대 30초 안에 소켓이 끊겼다 다시 붙는다.
- API 키(`sk-`) 경로는 JTI 검사 대상이 아니다.
- **아티팩트 보기 주소는 로그아웃·재로그인 뒤에도 열린다(0.14.1).** `/api/v1/artifacts/view/<토큰>/…`의 토큰은 만료 시각이 없고 `session_stamp`(비밀번호 변경 시 바뀜)와 그 아티팩트의 읽기 권한·계정 보관 여부만 본다. 이 주소로는 해당 아티팩트의 파일만 읽을 수 있고 다른 API는 부를 수 없다. 단일 세션 정책에 맞추려면 토큰에 세션의 jti를 싣고 대조해야 하는데, 이번 이식에서는 하지 않았다(아티팩트 기능을 끄면 해당 없음 — `ENABLE_ARTIFACTS=false`).

### 1.3 `POST /api/v1/auths/refresh`, `server_timestamp`, `features.jwt_expires_in`
- `routers/auths.py::refresh_session` (`get_session_user` 뒤): `Depends(get_human_user)`로 브라우저 사람 세션만 받는다. 현재 토큰의 증빙 클레임(`sessions.PROOF_KEYS`)을 그대로 이어받은 새 토큰을 발급 → jti 회전 → httpOnly 쿠키 갱신 → `SessionUserResponse` 반환. `sid`가 있는 토큰(네이티브 세션)은 400으로 거절한다(자체 갱신 경로가 있다).
  - **증빙 클레임을 빠뜨리면 안 된다.** `session_stamp`가 없으면 `get_token_user`에서 바로 무효가 되고, `mfa_verified`가 빠지면 MFA 필수 환경에서 갱신 직후 로그아웃된다.
  - `routers/auths.py`의 라우터는 `MfaRoute`를 쓴다. MFA를 켜면 이 라우터의 모든 POST(로그인·로그아웃·refresh 포함)에 IP당 15분 100회 제한이 걸린다. 사용자들이 서버에 같은 IP로 보이는 구성이면 세션 연장까지 함께 막힐 수 있다.
- `server_timestamp`(응답 생성 시점 서버 epoch 초): `utils/auth.py::create_session_response`, `routers/auths.py::get_session_user`, `refresh_session` 응답. 스키마는 `models/auths.py::SessionUserResponse`.
- `main.py::get_app_config`: 조회 키 목록에 `'auth.jwt_expiry'`, 인증 사용자 features에 `'jwt_expires_in'`(초, 문자열).
- 프런트: `src/lib/apis/auths/index.ts::refreshSession` — 다른 헬퍼와 달리 `{ status, detail }`를 throw한다(401과 일시 장애 구분용). `src/lib/stores/index.ts`의 `SessionUser.expires_at/server_timestamp`, `Config.features.jwt_expires_in`.

### 1.4 alembic — merge 리비전 방식 (중요)
- `f1a2b3c4d5e6_add_token_jti_to_auth.py`: `auth.token_jti` 추가(멱등). `down_revision = '42e2978c7933'`(0.10.2 head) **그대로 둔다.**
- `b2d4f6a8c0e1_merge_token_jti_into_0_13_5.py`: `down_revision = ('5e7a2c9d4b13', 'f1a2b3c4d5e6')`. 스키마 변경 없는 merge 리비전. **그대로 둔다.**
- `c3e5a7b9d1f2_merge_token_jti_into_0_14_0.py`: `down_revision = ('3b7e1c9a5f20', 'b2d4f6a8c0e1')`. 스키마 변경 없는 merge 리비전. **그대로 둔다.**
- `d4f6b8c0e2a3_merge_token_jti_into_0_14_1.py`(0.14.1-fix1 신규): `down_revision = ('7d2f4b9c1e60', 'c3e5a7b9d1f2')`. 스키마 변경 없는 merge 리비전. 현재 head.

**왜 이렇게 하는가.** 0.10.2-fix1 계열 운영 DB는 `alembic_version = f1a2b3c4d5e6`으로 stamp돼 있다. 이 리비전의 `down_revision`을 새 업스트림 head로 옮기면 alembic은 그 DB를 "이미 최신"으로 판단해 **0.11~0.13의 마이그레이션 전부를 건너뛴다**(→ 컬럼·테이블 누락으로 기동 실패). 업스트림 체인과 커스텀 리비전은 같은 부모(`42e2978c7933`)에서 갈라진 두 갈래이므로, merge 리비전으로 합쳐야 stamp된 DB가 업스트림 갈래를 순서대로 적용한 뒤 head에 도달한다.

**0.14.0에서 한 일**: 0.13.5-fix1 계열 운영 DB는 `b2d4f6a8c0e1`로 stamp돼 있다. 업스트림 0.14.0은 `5e7a2c9d4b13` 뒤로 리비전 9개(`c4e1a7f9b2d3` → `68fed817af47` → `7a0951ce0fe5` → `59d393357c0c` → `96798982c779` → `b7e4c2a9d1f3` → `d8f2a6c41e7b` → `8c91f49f5dfb` → `3b7e1c9a5f20`)를 이었으므로 다시 두 갈래가 된다. `c3e5a7b9d1f2`로 합쳤고, stamp된 DB는 9개를 순서대로 적용한 뒤 그 리비전에 도달한다.

**0.14.1에서 한 일**: 0.14.0-fix1 운영 DB는 `c3e5a7b9d1f2`로 stamp돼 있다. 업스트림 0.14.1은 `3b7e1c9a5f20` 뒤로 리비전 5개(`b475faffe76a` 계정 보관 → `99c4f364b9c2` 노트 링크·이력 → `c4a9e2f71b36` 캔버스 → `e3b7a1c95d24` 아티팩트 → `7d2f4b9c1e60` 고정 항목)를 이었다. `d4f6b8c0e2a3`으로 합쳤고, stamp된 DB는 5개를 순서대로 적용한 뒤 head에 도달한다(검증함, §6). 이 가운데 `b475faffe76a`는 **`auth.active`가 `true`가 아닌 계정(비어 있는 값 포함)을 전부 보관 처리하고 그 열을 지운다** — 전환 전에 대상 계정을 확인해야 한다(적용 가이드 1장).

**차기 버전에서**: 기존 리비전은 건드리지 않고, `(이전 merge 리비전, 새 업스트림 head)`를 부모로 하는 merge 리비전을 **새로 하나 추가**한다. 새 리비전 ID는 `grep -rn "<id>" backend/open_webui/migrations/versions/`로 충돌이 없는지 확인한다. 추가 후 head가 하나인지 확인:
```bash
cd backend/open_webui/migrations/versions && python3 - <<'EOF'
import re, glob
revs, downs = {}, set()
for f in glob.glob('*.py'):
    s = open(f).read()
    r = re.search(r"^revision(?::[^=]+)?\s*=\s*['\"]([^'\"]+)", s, re.M)
    d = re.search(r"^down_revision(?:[^=]*)=\s*(.+)$", s, re.M)
    if r:
        revs[r.group(1)] = f
        if d: downs.update(re.findall(r"['\"]([0-9a-f]+)['\"]", d.group(1)))
print([revs[r] for r in revs if r not in downs])   # 정확히 1개여야 한다
EOF
```
- `migrations/env.py::_fix_legacy_fork_stamp`: 0.6.43-fix2.1 DB(`a1b2c3d4e5f6` stamp + `skill` 테이블 없음)를 `c440947495f3`으로 되돌려 재생시키는 안전장치. 0.6.43에서 직접 올라오는 DB가 더 없다면 차기 이식에서 생략 가능하나, 조건이 매우 특정적이라 유지해도 무해하다.
- `backend/start.sh`: uvicorn 기동 직전 `(cd open_webui && WEBUI_SECRET_KEY="${WEBUI_SECRET_KEY:-}" alembic upgrade head)`. `alembic.ini`의 `script_location`이 CWD 기준이라 반드시 `cd` 방식으로 실행한다.

### 1.5 토큰 저장소: localStorage → sessionStorage
탭·브라우저를 닫으면 토큰이 사라지게 한다. 새 탭은 다시 로그인해야 한다(의도된 동작).
```bash
grep -rl "localStorage\.token\|localStorage\.getItem('token')\|localStorage\.setItem('token'" src | xargs sed -i '' \
  -e "s/localStorage\.token/sessionStorage.token/g" \
  -e "s/localStorage\.getItem('token')/sessionStorage.getItem('token')/g" \
  -e "s/localStorage\.setItem('token'/sessionStorage.setItem('token'/g"
```
- `localStorage.removeItem('token')`은 치환하지 않는다(구버전이 남긴 토큰 청소용). 대신 바로 다음 줄에 `sessionStorage.removeItem('token');`을 **병기**한다. 0.14.1 기준 17곳.
- 검증:
  ```bash
  grep -rn "localStorage\.token" src | wc -l                    # 0
  grep -rn "localStorage.getItem('token')" src | wc -l          # 0
  grep -rn "localStorage.removeItem('token')" src | wc -l       # = 아래 값과 같아야 함
  grep -rn "sessionStorage.removeItem('token')" src | wc -l
  ```
- 업스트림 `userSignOut()`(`apis/auths`)은 저장소에서 토큰을 읽어 Authorization 헤더로 보내고 성공하면 `sessionStorage.clear()`를 호출한다. 0.14.0부터는 요청을 보내기 **전에** `localStorage.removeItem('token')`으로 토큰을 먼저 지운다(로그아웃 도중의 401이 "세션 만료" 안내를 띄우지 않게 하려는 것) → 여기에도 `sessionStorage.removeItem('token')`을 병기했다.
- **업스트림의 "탭 간 로그아웃"(0.14.0)은 이 포크에서 동작하지 않는다.** 루트 레이아웃의 `storageEventHandler`는 다른 탭이 `localStorage`의 `token`을 지우면 `/auth`로 보내는데, 우리 토큰은 탭별 `sessionStorage`에 있어 그 이벤트가 생기지 않는다. 대신 로그아웃하면 서버의 JTI가 비워지므로, 같은 토큰을 쓰던 다른 탭은 다음 요청이나 15초 주기 점검에서 401을 받고 로그인 화면으로 간다(0.13.5-fix1 과 같은 동작). 핸들러는 건드리지 않고 그대로 뒀다.
- `agreedToTerms`, `redirectPath`, `locale`, `theme` 등 토큰이 아닌 키는 localStorage에 그대로 둔다.
- **새 탭으로 열리는 흐름은 로그인되지 않은 채 열린다(의도된 동작의 결과).** 0.14.1 은 탭 구조의 채팅에서 OAuth 도구 서버에 로그인할 때 인증 화면을 새 브라우저 탭으로 연다. 토큰이 탭별이라 그 탭이 앱으로 돌아오면 로그인 화면이 나온다. OAuth 도구 서버를 쓰게 되면 이 흐름을 따로 손봐야 한다.

### 1.6 세션 UI — 타이머·배지·만료 모달·자동 갱신·탭 동기화·시계차 보정
전부 `src/routes/(app)/+layout.svelte`에 있다. 업스트림 파일에 아래 블록을 얹는 방식이다(0.14.0 이식에서는 import 두 곳과 모달 한 줄만 충돌했다).

| 블록 | 위치 | 역할 |
|---|---|---|
| 상태 선언 | `const i18n` 앞 | `clockSkew`, `tokenDuration`, `timerInterval`, `sessionChannel` 등 |
| `onUserActivity` / `calculateClockSkew` / `adoptRefreshedToken` / `refreshSessionHelper` | `gotoAuth` 뒤 | 활동 감지, skew 계산, 토큰 채택, 갱신 요청 합류(coalescing) |
| skew·수명 초기화 + `startSessionWatch()` 호출 | 메인 `onMount`의 역할 가드 직후 | 로그인/세션 응답의 `server_timestamp`로 즉시 보정 |
| `startSessionWatch` / `onDestroy` / `logoutHandler` / `attemptAutoRefresh` / `onManualRefresh` | `checkForVersionUpdates` 앞 | BroadcastChannel, 리스너 4종, 1초 타이머, 정리 |
| `sessionTimer` 스토어 갱신 + `SessionTimeoutModal` | 스크립트·마크업 | 남은 시간을 스토어에 넣는다(표시는 아래 "남은 시간 표시"), 만료 임박 모달 |

동작 요약
- **1초 타이머**: 남은 시간 = `expires_at − (브라우저 시각 − clockSkew)`. 60초 이하(수명 ≤ 60초면 10초)에서 모달, 0 이하에서 `logoutHandler`.
- **자동 갱신(이벤트 구동)**: `keydown` / `click` / `touchstart` / `scroll(capture)`이 발생한 순간 남은 시간이 수명의 절반 이하이면 갱신. `mousemove`는 쓰지 않는다. 시도 간격 최소 10초.
- **탭 동기화**: 갱신 성공 시 `BroadcastChannel('session-token')`으로 새 토큰을 방송하고 다른 탭이 채택한다. JTI가 사용자당 1개라 이것이 없으면 한 탭의 갱신이 다른 탭을 로그아웃시킨다 — **자동 갱신과 반드시 세트**. 방송에는 `user_id`를 싣고, 받는 탭은 자기 `$user.id`와 같을 때만 채택한다(토큰 저장소가 탭별 sessionStorage라 한 브라우저에 다른 계정 탭이 있을 수 있고, 검사가 없으면 그 탭이 남의 토큰으로 바뀐다).
- **소켓 토큰 교체**: `adoptRefreshedToken`이 새 토큰으로 `user-join`을 다시 보낸다(직접 갱신한 탭과 방송을 받은 탭 모두). 서버의 `user_join`은 같은 사용자면 소켓 세션의 토큰만 바꾼다. 소켓이 서버에서 끊기더라도 루트 레이아웃이 재접속하면서 현재 토큰으로 `user-join`을 보내므로 복구된다.
- **수명 기준값**: `tokenDuration`은 `features.jwt_expires_in`(설정값)을 우선한다. 세션 응답의 `expires_at − server_timestamp`는 새로고침으로 들어온 경우 "남은 시간"이라 수명으로 쓰면 갱신 임계가 어긋난다.
- **등록 시점**: `startSessionWatch()`를 설정·모델 로딩 전에 호출한다. 업스트림 `onMount`는 사용자 설정 로딩에 실패하면 조기 `return`하므로, 뒤에 두면 그 경우 세션 타이머가 걸리지 않는다.
- **정리**: `onMount`가 async라 반환 cleanup이 무시된다 → `onDestroy`에서 해제. 리스너를 바꾸면 등록·해제 시그니처(특히 scroll의 `true`)를 맞출 것.
- `logoutHandler`: `userSignOut()` → 양쪽 저장소 정리 → `getLogoutRedirectUrl()`로 **전체 리로드** 이동(`/auth?state=logout`). `state=logout`은 업스트림이 로그아웃 직후 SSO 자동 재로그인을 막는 데 쓴다.

남은 시간 표시
- **모양**: `시계 아이콘 + 남은 시간 + [연장]`. 상단 바의 한 칸으로 들어가 옆 요소를 밀어내며, 숫자만 바뀐다. (0.13.5-fix1.3까지는 화면 위에 떠 있는 알약 `로그아웃 N분 N초 남음`이었다.)
- **구성**: (app) 레이아웃의 1초 타이머가 `sessionTimer` 스토어(`remaining` / `expiringSoon` / `busy`)를 채우고, `components/layout/SessionTimer.svelte`가 그리기만 한다. 연장 버튼은 `sessionExtend` 스토어에 든 `onManualRefresh`를 부른다(10초 쿨다운 동안 `busy`).
- **놓이는 자리 5곳** — 화면 맨 위에 보이는 것은 항상 하나다.
  | 화면 | 자리 | 코드 |
  |---|---|---|
  | 큰 화면(탭 줄이 있는 화면 전부) | 오른쪽 위 탭 줄의 끝, 분할 버튼 왼쪽 | `chat/Tabs.svelte`의 `tabBar` 스니펫, `tabBarActions` 뒤. 조건은 같은 줄의 `pe-10`과 같다(오른쪽 위 그룹 하나) |
  | 작은 화면: 채팅 | 채팅 상단 바의 아이콘들 왼쪽 | `chat/Navbar.svelte`, `{#if !tabbed}` |
  | 작은 화면: 탭 서랍(워크스페이스·노트 등 페이지 탭) | 서랍의 탭 줄, 닫기 버튼 왼쪽 | 위 `tabBar` 스니펫의 같은 자리. 조건의 `!fullWidth` 쪽 **(0.14.0 추가)** |
  | 설정 창(개인 설정·관리 설정) | 머리줄(`설정 > 항목`)의 오른쪽 끝 | `chat/SettingsModal.svelte`의 Breadcrumb `nav` 끝 **(0.14.0 추가)** |
  | 위 어느 것도 없는 화면 | 화면 오른쪽 위 고정 | (app) 레이아웃, `$sessionTimerHosts === 0`일 때만 |
  상단 바에 들어간 타이머는 `inline`으로 표시해 `sessionTimerHosts`를 올리고, 레이아웃은 이 값이 0일 때만 직접 띄운다.
- **0.14.0에서 자리 2곳을 더한 이유**: 설정 화면이 화면 전체를 덮는 창(`Modal size="full"`, 여백 없음)이 됐고 `/admin`도 이 창으로 열린다. 작은 화면에서는 워크스페이스·노트 같은 페이지가 화면 전체 폭의 탭 서랍으로 열려 채팅 상단 바를 덮는다. 두 경우 모두 아래에 깔린 타이머가 DOM에는 있지만 보이지 않았다(관리자용 웹은 대부분의 시간을 설정 창에서 보낸다). 그래서 덮는 쪽에도 타이머를 넣었다. 아래에 깔린 것은 그대로 두므로 DOM에는 타이머가 둘 있을 수 있고, **테스트는 "맨 위에 보이는 것"만 센다**(`elementFromPoint`).
- **0.14.1의 새 화면**(라이브러리 `/library`, 캔버스·아티팩트 목록)은 탭으로 열리는 일반 페이지라 위 자리(큰 화면: 탭 줄, 작은 화면: 탭 서랍)가 그대로 덮는다. 자리를 더하지 않았다(검증함, §6).
- **타이머가 가려지는 곳(알려진 동작)**: 이미지 보기·편집 창(`common/ImagePreview.svelte`, 화면 전체)은 열려 있는 동안 타이머를 덮는다. 만료 1분 전 경고 창은 나중에 붙으므로 그 위에 뜬다(설정 창에서 확인한 것과 같은 구조). 아티팩트가 전체 화면으로 전환하면 타이머와 경고 창 모두 보이지 않는다.
- **아티팩트·미리보기 iframe 안의 조작은 '활동'으로 세지 않는다.** 샌드박스 iframe 안의 클릭·키 입력은 바깥 창에 전달되지 않아 자동 연장이 일어나지 않는다. 아티팩트 안에서만 오래 작업하면 경고 창이 뜨고, 연장하지 않으면 로그아웃된다(0.14.0 의 채팅 미리보기도 같았다).
- **업스트림 파일을 건드린 곳은 `Tabs.svelte`·`Navbar.svelte`·`SettingsModal.svelte`의 import 한 줄 + 삽입 한 곳씩이다.** 버전을 올릴 때 이 곳들이 사라지면 타이머가 그 화면에서 보이지 않거나 오른쪽 위 고정 자리로 나온다(기능은 유지) — 다시 넣을 것.
- **표기** (`utils/sessionTimer.ts`, 단위 테스트 `sessionTimer.test.ts`): 1시간 미만 `mm:ss`, 1시간 이상 `h:mm:ss`, 하루 이상 `N일 N시간`. 토큰 수명 설정(`JWT_EXPIRES_IN`)이 바뀌어도 그대로 쓴다. 분은 두 자리로 채워 자릿수가 흔들리지 않게 한다.
- **강조**: 경고 창이 뜨는 구간(60초 이하, 수명 ≤ 60초면 10초 이하)과 같은 조건에서 빨강으로 바뀐다. 깜빡임은 없다.
- 화면 낭독기에는 `aria-label`로 "자동 로그아웃까지 N분 N초 남음"을 준다(매초 읽지 않도록 live 영역은 쓰지 않는다).
- 테스트는 `.session-timer`의 `data-remaining`(남은 초)으로 값을 읽는다.

루트 레이아웃(`src/routes/+layout.svelte`) — 업스트림 로직 위에 정책만 얹는다.
- `TOKEN_EXPIRY_BUFFER = 0` (업스트림 60). 만료 60초 전 선제 로그아웃 대신 (app) 레이아웃의 모달·자동 갱신이 담당.
- `unwrappedFetch`: 401 인터셉터로 감싸기 전의 원본 fetch를 보관.
- `checkTokenExpiry`: 브라우저 시계로 만료가 의심되면 **로그아웃 전에 `isCurrentSessionUnauthorized(unwrappedFetch)`로 서버 401을 확인**한다. 서버 시계가 브라우저보다 느릴 때 로그인 직후 로그아웃되던 문제의 수정이다.
- `clearExpiredSession`(업스트림 함수): `sessionStorage` 정리와, `/auth`가 아닌 화면이면 전체 리로드로 `/auth?redirect=…` 이동을 추가.
- 업스트림이 이미 갖고 있는 것: 401 fetch 인터셉터, 15초 주기 `checkTokenExpiry`, 만료 세션 정리(`clearExpiredSession`), `/auth`의 `$user` 조건(`if ($user && !logout)`), `localStorage` 기준 탭 간 로그아웃(`storageEventHandler`, 0.14.0 — 이 포크에서는 발동하지 않는다, §1.5). **새로 넣지 말 것.**

**원칙과 구현의 차이 (알아둘 것)**: (app) 레이아웃의 1초 타이머는 clockSkew로 보정한 값이 0 이하가 되면 서버 확인 없이 로그아웃한다. skew는 로그인·갱신 시점에만 계산되므로, 세션 도중 브라우저 시계가 크게 바뀌면 오판할 수 있다. 서버 401 확인이 있는 곳은 루트 레이아웃 두 경로뿐이다.

---

# 2. 백엔드

### 2.1 외부 LLM 오류 마스킹, 연결검증 400 통일 — 라이선스 식별자 예외
외부 서버의 원문 오류(내부 URL, 모델명, 키 힌트)가 클라이언트로 나가지 않게 한다. 원문은 `log.error`로 남기고 클라이언트에는 `'An error occurred. Please contact the administrator.'`만 보낸다.

- `routers/ollama.py::send_request`: `'error' in res` 분기와 함수 말미 `except Exception`. `verify_connection`: 실패를 400으로 통일, `except HTTPException: raise` 추가.
- `routers/openai.py`: `speech`(외부 detail 추출 블록 삭제), `verify_connection`(상태코드만 400 고정, 본문은 유지 — 관리자용 연결 테스트 편의. 0.14.0에서 업스트림이 이 함수를 공용 세션(`get_session()`)으로 다시 짜서, 함수 전체를 업스트림 것으로 놓고 400 고정만 다시 얹었다), `generate_chat_completion` / `embeddings` / `responses` / `proxy`의 오류 본문 반환 지점, `count_anthropic_tokens`. `embeddings` / `responses` / `proxy`는 오류 상태(≥400)가 SSE로 와도 스트림으로 흘려보내지 않고 같은 문구의 JSON으로 바꾼다. `Retry-After` 헤더(`retry_headers`)는 업스트림대로 유지한다.
- `main.py::passthrough_anthropic_messages`(Anthropic 호환 `/api/v1/messages`): 오류 본문·오류 SSE 모두 같은 방식. 0.10.2 이후 생긴 경로라 **차기 버전에서도 "새로 생긴 외부 호출 경로"를 `detail=response_data` / `content=response_data` / `status_code=r.status`로 grep 해서 확인할 것.**

- **응답 도중에 온 오류 (`utils/middleware.py`, 0.14.1-fix1 에서 추가).** 위의 마스킹은 HTTP 오류 상태(≥400)만 다룬다. 모델 서버(게이트웨이)가 **200 으로 응답을 시작한 뒤 본문 안에서** 오류를 주면 그 원문이 `chat:completion` / `chat:message:error` / `response:completion` 이벤트로 브라우저에 가고(토스트로 그대로 표시됐다) 대화 기록에도 저장됐다. 그래서 `PROVIDER_ERROR_MESSAGE`(같은 고정 문구)와 `mask_provider_error()`를 두고 아래 지점에서 **업스트림의 `log.error('Provider returned error …')` 바로 뒤에** 값을 바꾼다. 원문은 그 로그에만 남는다.
  | 경우 | 위치 (`process_chat_response` 안) |
  |---|---|
  | 비스트리밍 본문의 `error`, `choices[0].finish_reason == 'error'` | "Provider returned error (non-streaming)" 로그 뒤. `response_data` 를 통째로 이벤트에 싣는 경우가 있어 그 안의 `error`·`choices[0].error` 도 바꾼다 |
  | 스트림의 `error` 청크, `finish_reason == 'error'` 청크(0.14.1 부터 오류로 처리) | "Provider returned error (streaming)" 로그 뒤. 이 청크는 뒤에서 통째로 전달되므로 `data['error']`·`choices[0]['error']` 도 바꾼다 — 빠뜨리면 웹소켓으로 원문이 나간다(검사에서 실제로 잡혔다) |
  | 스트림에 `data:` 접두 없이 온 JSON 오류 줄 | `raw_error` 를 얻은 직후. 업스트림은 여기에 로그가 없어 `log.error('Provider returned error (streaming, raw line)')` 를 더했다 |
  | Responses API 스트림의 `error` | 같은 로그 뒤(`response_metadata['error']`), 그리고 원본 이벤트를 화면용으로 줄이는 `get_response_completion_event_data()` — `response.error` 와 `type == 'error'` 이벤트의 `message` |
  - 화면 쪽: 토스트(`Chat.svelte::handleOpenAIError`)는 받은 문자열을 그대로 띄우므로, 고정 문구일 때만 번역해서 보여 준다(§3.3).
  - **남는 경로(알고 둘 것)**: ① 웹소켓 없이 API 로 직접 부르는 호출자(API 키 연동)에게는 200 스트림이 그대로 전달된다 — 스트림을 다시 쓰지 않는다 ② 관리자 전용 기능의 오류(Ollama 모델 내려받기·올리기, 0.14.1 의 런타임 설치)는 원문이 나간다. 사용자용 웹에서는 403 이라 닿지 않는다 ③ Responses API 경로는 코드만 고쳤고 가짜 서버로 재현해 보지는 않았다(검사는 Chat Completions 5가지 경우).
  - 차기 버전에서: `grep -n "'error'" backend/open_webui/utils/middleware.py` 로 오류를 이벤트·DB 로 내보내는 지점을 이전 버전과 대조한다.

**반드시 지킬 것 (0.13.x부터)**
업스트림이 `'Open WebUI: Server Connection Error'`(= `ERROR_MESSAGES.SERVER_CONNECTION_ERROR`)에 라이선스 보호 주석을 붙였다. 그래서
- `constants.py`의 `SERVER_CONNECTION_ERROR`는 **번역하지 않고 업스트림 원문**을 둔다.
- 업스트림이 이 식별자를 내보내던 지점(각 함수 말미의 `except`, `speech`의 폴백)은 **식별자를 그대로 내보낸다.** 일반 문구로 바꾸지 않는다. 이 문자열은 고정값이라 내부 정보를 노출하지 않는다.
- 마스킹은 "외부 서버가 준 원문을 그대로 내보내는 지점"에만 적용한다.

### 2.2 업로드 확장자 메시지 은닉
`routers/files.py::upload_file_handler`: 허용 외 확장자면 `ERROR_MESSAGES.FILE_NOT_SUPPORTED`(한글 고정 문구).

**파일 처리 실패 문구 (0.14.1-fix1 에서 추가).** 올린 파일의 추출·임베딩이 실패하면 예외 문자열이 그대로 파일 상태(`file.data.error`)에 저장되고 화면에 경고 토스트로 떴다. 0.14.1 은 첨부 칩의 툴팁에도 이 문자열을 보여 준다. 예외 문자열에는 문서 추출 서버의 주소(`HTTPConnectionPool(host=…)`)나 응답 본문이 들어갈 수 있다(§2.5 의 Tika 로더가 원인 파악용으로 자세한 예외를 낸다).
- `routers/retrieval.py::index_file` 의 `except`: `log.exception(e)` 뒤에서 문자열을 `ERROR_MESSAGES.FILE_PROCESSING_FAILED`("파일을 처리하지 못했습니다. 관리자에게 문의하세요.")로 바꾼다. 파일 상태, HTTP 400 응답, `file:status` 소켓 이벤트가 모두 이 값을 쓴다.
- `routers/files.py` 의 처리 핸들러: 같은 규칙(이 핸들러에서 직접 나는 예외도 덮는다). 원문은 `File processing error detail: <id>: …` 로 남긴다.
- **그대로 알려 주는 두 가지**: `EMPTY_CONTENT`(내용이 비어 있음 — 스캔 PDF 등)와 `DUPLICATE_CONTENT`(중복). 사용자가 스스로 고칠 수 있고 내부 정보가 없다.
- 실패 이벤트(`RETRIEVAL_CONTENT_PROCESS_FAILED`, 관리자가 건 웹훅·알림으로 간다)의 메시지는 원문 그대로다.

### 2.3 `DISABLE_ADMIN`, 비밀번호 정책, 메시지 한글화
- `env.py`: `DISABLE_ADMIN`(기본 False), `PASSWORD_BLACKLIST`(콤마 구분).
- **`DISABLE_ADMIN=true` 배포(사용자용 웹)에서는 관리자 계정도 일반 사용자로 다룬다** — `utils/auth.py::restrict_admin`. 관리 기능은 관리자용 웹(`DISABLE_ADMIN=false`, 같은 DB)에서만 쓴다는 운영 방식에 맞춘 것이다.
  - 왜 필요한가: `get_admin_user`를 403으로 막고 `/admin` 화면을 돌려보내는 것만으로는 부족했다. 프런트는 `$user.role === 'admin'`만 보고 관리 버튼·메뉴·설정 탭을 띄우는데 그런 지점이 296곳(파일 101개)이고, 백엔드에도 role을 직접 비교하는 곳이 331곳 있다. 0.13.x에서 사용자 화면 안의 관리 요소(설정 창의 관리 탭 11개, 사용자 메뉴의 관리자 패널·플레이그라운드 등)가 크게 늘어 눈에 띄게 됐다.
  - 방법: 로그인한 사용자를 만들어 내는 지점에서 role을 `'user'`로 바꾼 **사본**을 돌려준다(DB의 role은 그대로). 0.14.1 기준 적용 지점: ① **`get_token_user`** — 토큰으로 들어오는 모든 경로의 출구라, HTTP의 `get_current_user`·웹소켓의 `get_verified_user_by_token`·`main.py`의 `/api/config`가 한 번에 덮인다(0.13.5에서는 이 셋에 따로 붙였다) ② `get_current_user`의 터널(연결된 머신) 분기 ③ `get_current_user_by_api_key` ④ `get_verified_user_by_id` ⑤ `create_session_response`의 응답 `role` ⑥ **`utils/artifacts.py::get_artifact_page`(0.14.1 추가)** — 아티팩트 보기 토큰으로 사용자를 직접 읽어 `role == 'admin'`이면 접근 검사를 건너뛰는 곳이다 ⑦ **`tools/builtin.py` 의 8곳(0.14.1-fix1 추가)** — 내장 도구가 실행 사용자를 `Users.get_user_by_id(__user__['id'])` 로 다시 읽는 곳 전부(코드 실행 결과 이미지, 노트 생성·수정, `manage_canvas`, `manage_artifact`, `manage_automation`, 자동화 목록, 폴더 해석). `__user__` 의 role 은 이미 낮춰져 있지만 다시 읽으면 DB 의 role 이 돌아온다 ⑧ **`socket/main.py` 의 6곳(0.14.1-fix1 추가)** — 채팅 방 접근 재검사·입장·이벤트 전달, `artifact:join`, 노트 문서 저장 두 곳. 소켓 세션의 role 은 낮춰져 있지만 이 핸들러들은 DB 에서 다시 읽는다 ⑨ **권한 회수 때 방에서 내보내는 처리 3곳(0.14.1-fix1 추가)** — `routers/artifacts.py`·`canvases.py`·`notes.py` 의 `restrict_admin(other).role != 'admin'`(요청 사용자가 아니라 권한을 잃은 사람의 role 을 보는 곳). 그래서 화면의 role 검사와 백엔드의 인라인 role 검사가 모두 이 계정을 일반 사용자로 본다. `get_admin_user`의 403은 그대로 둔다.
  - 결과: 사용자용 웹에서 관리자 계정은 일반 사용자와 **같은 화면, 같은 권한**이다. 모델·지식·도구도 일반 사용자에게 열려 있는 것만 보인다(관리자 우회 없음). 관리자에게만 보이던 모델을 사용자용 웹에서 쓰려면 일반 사용자처럼 접근 권한을 줘야 한다.
  - **차기 버전에서 확인할 것**: 업스트림이 로그인 사용자를 만드는 새 진입점을 추가하면 `restrict_admin`을 붙인다. `grep -rn "get_token_user\|get_auth_user_session\|Users.get_user_by_api_key" backend/open_webui/utils/auth.py backend/open_webui/main.py`와 `grep -rn "decode_token(\|create_token(" backend/open_webui`를 이전 버전과 비교해 확인(0.14.0에서 새로 생긴 것은 터널 분기와 `device_cookie`, 0.14.1에서는 `utils/artifacts.py`의 `artifact_view` 토큰과 `utils/browser.py::browser_access`가 `get_auth_user_session`을 직접 부르게 된 것이다. `browser_access`는 그 뒤에 role을 비교하지 않아 손대지 않았다). `socket/main.py`와 `tools/builtin.py`가 `Users.get_user_by_id`를 직접 부르는 곳은 0.14.0-fix1 까지 손대지 않았는데, 0.14.1 이 같은 방식의 새 진입점(`manage_canvas`·`manage_artifact` 도구, `artifact:join`)을 더하면서 관리자 계정이 사용자용 웹에서 남의 캔버스·아티팩트를 읽고 지울 수 있게 됐다. 0.14.1-fix1 에서 두 파일의 지점 전부에 붙였다 — **이 두 파일에서 `Users.get_user_by_id(` 는 전부 `restrict_admin(...)` 안에 있어야 한다**(절차 6의 grep). 남겨 둔 곳: 서버가 스스로 돌리는 실행(자동화 `utils/automations.py`, 하위 에이전트 `utils/subagents.py`)은 소유자의 DB role 로 돈다. 관리자가 관리자용 웹에서 관리자 전용 모델로 만든 자동화가 사용자용 웹의 작업자에서 실패하지 않게 하려는 것이고, 대신 그 실행 안에서 부르는 내장 도구는 ⑦ 때문에 일반 사용자 권한으로 동작한다. 프런트는 고칠 것이 없다(role이 내려오지 않으므로).
- `utils/auth.py::get_admin_user` 최상단에서 403. `main.py::get_app_config`의 **비인증 공통 features**에 `'disable_admin'`. 프런트는 `src/routes/(app)/admin/+layout.svelte`에서 `/`로 보낸다.
- `utils/auth.py::validate_password(password, user_data=None)`: `ENABLE_PASSWORD_VALIDATION`이 켜져 있으면 ① 8자 이상 ② 영문·숫자·특수문자 ③ 4자 연속 금지 ④ 4자 반복 금지 ⑤ 블랙리스트 ⑥ 이메일 아이디·이름 포함 금지. 호출부 4곳 모두 대상 사용자의 `email`/`name`을 넘긴다: `routers/auths.py`의 `update_password` / `signup` / `add_user`, `routers/users.py::update_user_by_id`.
- `constants.py`: 사용자 노출 메시지를 한글로 바꾸고 **원문 영어를 바로 위 주석으로 보존**한다. 0.14.1에서는 업스트림의 키 추가·삭제가 없었다. 커스텀 추가 키는 `PASSWORD_*` 8종(`PASSWORD_RESET_*` 2종 포함), `SSO_*` 2종, `FILE_PROCESSING_FAILED`(§2.2).
  - 이식 후 키 집합을 업스트림과 대조할 것: 누락 0, 잉여는 위 커스텀 키 11개여야 한다.

### 2.4 기능 토글 3종, 대화 자동 삭제
- `config.py`: `ENABLE_IMAGE_CAPTURE` / `ENABLE_WEBPAGE_ATTACHMENT` / `ENABLE_USER_PERSONAL_INFO`(기본 True) → `DEFAULT_CONFIG`의 `ui.enable_*`. `CHAT_DELETE_ENABLED`(False) / `CHAT_DELETE_DAYS`(365) → `chat.delete.enable` / `chat.delete.days`.
- `main.py::get_app_config`: 조회 키 목록 + **인증 사용자 features**에 `enable_image_capture` 등 3개.
- `main.py::lifespan`: `periodic_chat_deletion()` — 1시간마다 `chat.delete.enable` 확인 후 `Chats.delete_chats_older_than(days)`. 태스크 핸들은 업스트림 관례대로 `app.state`에 두고 종료 시 `cancel()`한다.
- `models/chats.py::ChatTable.delete_chats_older_than`: `updated_at` 기준. 정리 대상은 `delete_chats_by_user_id_and_folder_id`와 같다 — `AutomationRun.chat_id` NULL, 댓글·알림(`delete_resource_comments`), `ChatMessage`, 태그 링크(`delete_resource_tags`), `SharedChat`, `ChatViewState`, 마지막에 `Chat`. **업스트림이 채팅 연관 테이블을 추가하면 여기에도 반영한다.** 첨부 파일은 지우지 않는다.
  - **0.14.0: 내부 하위 채팅을 부모와 함께 지운다.** 하위 에이전트 실행 기록 등은 `meta.internal = true`, `meta.parent_chat_id = <부모>`인 별도 채팅으로 저장되고 목록에 보이지 않는다. 업스트림의 폴더 삭제가 쓰는 조건을 그대로 가져와, 기간이 지난 채팅과 **그 채팅을 부모로 둔 내부 채팅**을 한 번에 정리한다(부모만 지우면 보이지 않는 채팅이 남는다). 반대로 "부모는 최근, 하위만 오래됨"인 경우는 예전처럼 하위 채팅이 자기 `updated_at` 기준으로 지워진다.
- 토글 3종은 UI 숨김 전용이고 쓰기 API가 없다. 값 변경은 공통 주의사항 3의 UPDATE로 한다.

### 2.5 Tika 로더
`retrieval/loaders/main.py::TikaLoader.load`: 로깅·연결 실패 구분·상세 예외만 추가한다. **엔드포인트 선택은 업스트림 로직 그대로**(Tika 3: `tika/text`, 서버 버전 설정이 `4`면 `tika/json/md`). `mime_type`도 넘기지 않는다. `rmeta/text` 전환과 MIME 전달은 HWP/HWPX 본문 유실을 일으킨 전력이 있으므로 다시 시도하지 말 것. 검증은 HWP 업로드 실테스트로 한다(Tika가 200을 주므로 로그만으로는 실패가 보이지 않는다).

### 2.6 인사·조직 일일 동기화 (`HR_SYNC_*`)
`utils/hr_sync.py`(파일 그대로 복사) + `main.py::lifespan`에서 `scheduler_worker_loop` 등록 직후 `app.state.hr_sync_loop = asyncio.create_task(hr_sync_loop())`. 설정은 전부 환경변수이고 기본 비활성이다. 항목 설명은 파일 상단 docstring 참조.

알려진 문제(0.10.2-fix1.2에서 그대로 가져옴, 미수정)
- 롤오버 시각 전에 기동했는데 전날 라벨 파일이 없으면, 기동 보충 실행이 "오늘 실행 완료"로 표시해 그날 정시 실행이 생략된다.
- `HR_SYNC_TIME` 형식 오류 시 로그는 08:00이라고 하지만 실제 기본값은 08:10이다.
- `useYn`은 `Y`와 빈 값만 유지한다(주석의 "명시적 N만 제외"와 다르다).

### 2.7 비밀번호 재설정 — 메일 인증코드 (`PASSWORD_RESET_*`, `MAIL_API_*`, `SMTP_*`)
업스트림에는 비밀번호를 잊었을 때 쓸 기능이 없다(관리자 수정, 현재 비밀번호를 아는 본인 변경뿐). 사내 메일로 6자리 임시 비밀번호(인증코드)를 보내 본인 확인 후 새 비밀번호를 정하게 한다. **기본 꺼짐.**

**사원번호 방식(메일 API를 쓸 때의 기본)**: 로그인 아이디(이메일)까지 잊은 사람을 위해 입력을 사원번호로 받는다. 사원번호 → 직원 스냅샷의 이메일 → 그 이메일의 계정 순으로 찾아 임시 비밀번호를 보내고, 확인이 끝나면 **응답으로 로그인 아이디를 알려 준다**(`{status, email}`). 사원번호에 맞는 이메일이나 계정이 없어도 화면과 응답은 "보냈습니다"로 똑같다. 아이디는 임시 비밀번호가 맞았을 때만 나간다(틀린 번호·정책 오류 응답에는 없음). `PASSWORD_RESET_IDENTIFIER`(`auto` | `employee_no` | `email`)로 고정할 수 있고, `auto`는 메일 API 방식이면 사원번호, SMTP면 이메일이다. `/api/config`의 `features.password_reset_identifier`로 화면에 알린다.

안내 문구의 메일 이름은 `PASSWORD_RESET_MAIL_NAME`으로 정한다(`features.password_reset_mail_name`으로 화면에 전달, 비우면 번역 키 `work email` = '사내 메일'). 사내 메일 시스템의 이름을 화면에 쓰되 저장소에는 남기지 않기 위한 것이다. 뒤에 붙는 조사(로/으로)는 화면이 받침을 보고 붙인다.

용어: 화면·메일에서는 이 6자리 코드를 사용자 요청대로 **'임시 비밀번호'**라고 부른다. 로그인에는 쓸 수 없고 재설정 확인에만 쓰이며, 메일 본문에 그렇게 적는다. 코드·주석의 '인증코드'와 같은 것이다.

| 구분 | 위치 | 내용 |
|---|---|---|
| 발송부 | `utils/mailer.py` (신규) | `send_mail(계정 이메일, 제목, 본문, html=, redact=)` 하나. `MAIL_API_URL`이 있으면 **사내 메일 API**(HTTP POST, `requests`), 없고 `SMTP_HOST`가 있으면 SMTP(표준 `smtplib`). 새 의존성 없음 |
| API | `routers/password_reset.py` (신규) | `POST /api/v1/auths/password/reset/request` → `.../verify` → `.../confirm`. 설정·코드 보관·대상 판정이 모두 이 파일에 있다 |
| 등록 | `main.py` — `auths.router` 등록 바로 아래 | `include_router(..., prefix='/api/v1/auths/password')` + import 한 줄 |
| 노출 | `main.py` — `/api/config` features의 `disable_admin` 아래 | `enable_password_reset` (로그인 화면이 쓰므로 **인증 전** 구역) |
| 메시지 | `constants.py` | `PASSWORD_RESET_DISABLED`, `PASSWORD_RESET_INVALID_CODE` |
| 화면 | `src/lib/components/auth/PasswordReset.svelte` (신규), `src/lib/components/common/CodeInput.svelte` (신규), `src/routes/auth/+page.svelte` | 로그인 화면의 비밀번호 칸 아래 링크(로그인 모드 + 기능 켜짐일 때만). 누르면 **로그인 폼 자리에** 단계별 화면이 나온다 — `+page.svelte`의 `{#if mfaChallenge} … {:else if pendingApproval}` 사슬에 `{:else if showPasswordReset}` 한 갈래를 끼웠다. 모양(제목·안내·라벨·알약 버튼·아래 링크 줄)은 업스트림 `MfaChallenge.svelte`의 클래스를 그대로 쓴다 — 차기 버전에서 그 화면이 바뀌면 같이 맞출 것 |
| API 함수·번역 | `src/lib/apis/auths/index.ts`, ko-KR `translation.json` | `requestPasswordReset` / `confirmPasswordReset`, 번역 키 24개 |

동작과 그렇게 정한 이유
- **임시 비밀번호가 아니라 인증코드**: 임시 비밀번호는 요청 즉시 기존 비밀번호를 바꾸므로 남의 이메일만 넣어도 그 사람 로그인을 막을 수 있고, 메일에 비밀번호가 평문으로 남는다. 코드는 확인 전까지 계정을 건드리지 않는다.
- **계정 유무를 알려 주지 않는다**(사원번호 방식이면 사원번호·이메일·계정 유무 모두): 요청 응답은 항상 같고(`{status, expires_in, resend_after}`), 메일은 응답과 분리해 백그라운드로 보낸다. 확인 단계도 비밀번호 정책을 **계정을 찾기 전에** 입력값만으로 먼저 본다(계정을 찾은 뒤에 보면 "정책 오류 = 있는 계정"으로 드러난다). 이름이 들어간 비밀번호 같은 계정 정보 기반 규칙은 코드가 맞은 뒤에 한 번 더 본다.
- **코드**: 6자리, `WEBUI_SECRET_KEY`로 HMAC한 해시만 보관, 유효 10분, 5회 틀리면 폐기, 1회용. 실패 횟수는 비교보다 먼저 올린다(동시 요청으로 한도를 넘지 못하게).
- **한도**: 주소당 요청 15분 3회·확인 15분 10회, IP당 15분 100회, 같은 계정 재발송 간격 60초(간격 안의 요청은 응답만 같고 새 코드를 만들지 않는다). 한도는 없는 주소에도 똑같이 적용된다. **변경에 성공하면 그 주소의 요청·확인 횟수를 0으로 되돌린다**(IP 기준은 그대로). 업스트림 `RateLimiter`에 초기화 기능이 없어 `_clear_limit`이 내부 구조(`_memory_store`, `_bucket_key`)를 직접 다룬다 — 업스트림이 이 클래스를 바꾸면 여기도 확인할 것.
- **변경은 업스트림 경로 그대로**: `Auths.update_user_password_by_id` → `session_stamp`가 바뀌어 그 계정의 기존 토큰이 HTTP·웹소켓 모두 무효. 이어서 `token_jti`를 비우고 소켓을 끊고 `AUTH_PASSWORD_CHANGED` 이벤트를 낸다. 자동 로그인은 하지 않는다.
- **대상**: 로컬 비밀번호 계정만. 보관된 계정(`user.archived_at`이 있음 — 0.14.0까지는 `auth.active`가 꺼진 계정)은 제외한다(응답은 다른 경우와 같다). OAuth 연동 계정(`user.oauth`가 있음)과 LDAP 계정(비밀번호 칸이 해시가 아님)은 제외한다 — 재설정하면 외부 인증을 우회하는 로컬 비밀번호가 생긴다. 관리자는 기본 포함, `PASSWORD_RESET_ALLOW_ADMIN=false`로 제외.
- **코드 보관은 Redis 또는 프로세스 메모리**(업스트림 `RateLimiter`와 같은 방식). **DB 테이블·마이그레이션이 없다.** 재기동하면 발급된 코드가 사라지고(다시 요청), 워커·복제본이 여럿이면 Redis가 필요하다.
- **설정은 환경변수 전용**(`HR_SYNC_*`와 같은 방식, DB `config`를 거치지 않음): 메일 서버 주소·계정을 저장소가 아니라 배포 compose에만 두기 위해서다. 그래서 compose 값을 고치고 재기동하면 바로 반영된다. 항목은 두 파일 상단 docstring 참조. `PASSWORD_RESET_ENABLED=true`여도 메일 발송 설정(`MAIL_API_URL`, 또는 `SMTP_HOST`와 발신 주소)이 없으면 꺼진 것으로 본다(경고 로그).
- **메일 API 방식(운영에서 쓰는 방식)**: `POST <MAIL_API_URL>`, UTF-8, 파라미터 `from`(보내는 사람 사원번호) · `to`(받는 사람 사원번호) · `subject` · `body`(HTML). 기본은 `application/x-www-form-urlencoded; charset=UTF-8`이고, 받는 쪽 구현에 맞춰 `MAIL_API_FORMAT`으로 `json` / `query`를 고를 수 있다. 문자셋을 헤더에 명시하지 않으면 받는 쪽이 한글을 다른 인코딩으로 풀 수 있다.
  - **사원번호는 인사 스냅샷에서 찾는다**: `utils/hr_sync.py`가 매일 만드는 `emp.json`을 계정 이메일(대소문자 무시)로 조회한다(`hr_sync._records_of` 재사용 → `useYn≠Y` 제외). 파일 수정 시각이 바뀔 때만 다시 읽는다. 그래서 **메일 API 방식은 인사 동기화가 켜져 있어야 하고**, 스냅샷에 없는 계정에는 메일이 가지 않는다(로그에 원인). 경로·필드 이름은 `MAIL_API_EMP_FILE` / `MAIL_API_EMP_EMAIL_FIELD` / `MAIL_API_EMP_NO_FIELD`로 바꿀 수 있다.
  - **보내는 사람**: `MAIL_API_FROM`이 있으면 그 사원번호, 없으면 받는 사람 본인(본인이 본인에게 보낸 메일).
  - **리다이렉트는 따라가지 않는다**: 따라가면 같은 요청이 두 번 나가고(307/308), 301/302는 POST가 GET으로 바뀌어 파라미터가 사라진다. 3xx는 실패로 처리하고 넘겨받은 주소(`Location`)를 로그에 남긴다.
  - **성공 판정**: HTTP 2xx. "200인데 본문에 실패"를 주는 API면 `MAIL_API_SUCCESS_TEXT`로 성공 표시 문자열을 정한다. 호출할 때 `Mail API request: from=… to=…`로 사원번호를, 응답 앞부분은 `Mail API accepted … body=`로 로그에 남긴다 — 폐쇄망에서 처음 연동할 때 응답 형식을 로그만으로 확인할 수 있게 하려는 것이다. 응답·예외 문구가 요청 본문을 되돌려 줄 수 있어 `redact`로 받은 값(인증코드)은 가린다.
  - API 규격(응답 형식, 인증)은 문서 없이 구두로 받은 것이라 **형식 차이를 환경변수로 흡수**하게 만들었다. 실제 API로는 확인하지 못했다.
- **SMTP 방식**: 계정 이메일 주소로 직접 보낸다(스냅샷 불필요). 발신자는 `SMTP_FROM`, 또는 `SMTP_FROM_SELF=true`면 받는 사람 본인 주소(이때 `SMTP_FROM`이 있으면 봉투 발신자로만 쓴다). 사내 주소 사칭을 거르는 메일 서버에서는 본인 발신이 거절·격리될 수 있다.
- **로그**: `Password reset code issued / mail sent / mail failed / wrong code / completed` 등. 코드는 어디에도 남기지 않고 주소는 가려서 남긴다. 발송 실패는 원인(접속 거부, HTTP 오류, 사원번호 없음, 릴레이 거부, 인증 실패, 인증서 오류)을 한 줄로 남긴다 — 사용자 응답은 성공과 같으므로 **메일이 안 온다는 문의는 로그로만 확인된다.**
- **세 단계**: ① 사원번호(또는 이메일) → ② 임시 비밀번호 6자리 → ③ 로그인 아이디 표시 + 새 비밀번호. ②에서 6자리가 차면 버튼을 누르지 않아도 `/reset/verify`로 확인하고, 맞을 때만 ③으로 넘어가 아이디(응답의 `email`)를 보여 준다. `/reset/verify`는 코드를 소모하지 않고(`/reset/confirm`이 같은 코드를 다시 확인한 뒤 지운다) 맞히면 실패 횟수를 0으로 되돌린다 — 그러지 않으면 확인·변경 두 번의 검사가 5회 한도를 깎는다. 아이디만 잊은 사람은 ③에서 "로그인으로 돌아가기"를 누르면 비밀번호를 바꾸지 않고 아이디만 채워서 돌아간다. 오류는 토스트가 아니라 화면 안(`role="alert"`)에 표시한다.
- **인증코드 입력(`CodeInput.svelte`)**: 한 칸에 숫자 하나, 가로 전체를 6등분. 입력하면 다음 칸으로 넘어가고, 붙여넣기·자동 채움으로 여러 자리가 한 번에 들어오면 칸에 나눠 담는다(전체 코드면 어느 칸에서든 첫 칸부터). 빈 칸에서 지우면 앞 칸으로, 방향키로 이동, 다 차면 새 비밀번호 칸으로 포커스를 넘긴다.
- **남은 시간 표시**: 인증코드 유효 시간과 재발송 대기를 화면에 센다. 브라우저 시계(`Date`)가 아니라 `performance.now()`(페이지가 열린 뒤 흐른 시간)로 계산하므로 시계가 어긋나 있거나 도중에 바뀌어도 맞고, 탭이 뒤로 가 타이머가 느려져도 밀리지 않는다. 0이 되면 만료 안내만 바꾸고 제출은 막지 않는다 — 만료·한도 판정은 전부 서버가 한다. 재발송 간격 안에 같은 주소로 다시 요청한 경우에는 서버가 새 코드를 만들지 않으므로 화면도 시간을 되돌리지 않는다(서버가 실제 남은 시간을 알려 주면 계정 유무가 드러나므로 화면에서 맞춘다).

알려진 한계
- 남의 주소로 요청을 반복하면 그 주소는 15분 동안 재설정 요청이 막힌다(로그인에는 영향 없음). 메일은 15분에 최대 3통.
- 메일 API 방식에서는 계정 이메일이 인사 정보의 이메일과 같아야 한다. 다르거나 스냅샷에 없으면 이 기능으로 복구할 수 없다(관리자가 사용자 관리에서 바꿔 준다).

### 2.8 사내 SSO 자동 로그인 — `GET /login?empno=…&k=…` (`SSO_*`)
외부 시스템(사내 포털)이 사용자를 이 주소로 보내면, 서버가 SSO 서버에 확인한 뒤 그 사람의 계정으로 로그인시킨다. **기본 꺼짐.** 상대 시스템의 규격(암호화 방식, 응답 형식)에 맞춘 것이라 **규격을 임의로 고치면 안 되는** 부분이 많다.

| 구분 | 위치 | 내용 |
|---|---|---|
| 암호화·호출·판정 | `utils/sso_client.py` (신규) | 날짜 키 → instCode, `encrypt` / `decrypt`(받은 참조 구현 그대로), SSO 호출, XML 파싱, `judge_return`. open_webui 의 다른 모듈을 import 하지 않는다 |
| 진입점 | `routers/sso.py` (신규) | `GET /login` — 파라미터 검사, PC IP 추출, SSO 확인, 사번 → 계정, 세션 발급, 리다이렉트. 접근 로그의 `k` 가리기 |
| 등록 | `main.py` — `password_reset.router` 등록 바로 아래 | `sso_client.require_config()` 후 `SSO_ENABLED`일 때만 `include_router(sso.router)` (접두사 없음 = `/login`) |
| 메시지 | `constants.py` | `SSO_LOGIN_FAILED`, `SSO_ACCOUNT_NOT_FOUND` |
| 단위 테스트 | `test/test_sso_client.py` (신규) | 31개. `python3 backend/open_webui/test/test_sso_client.py` (이미지 안에서도 같은 경로) |
| 화면 | `src/routes/+layout.svelte` — 세션 사용자를 읽기 직전 | `/auth`로 들어왔을 때 탭에 남은 토큰보다 `token` 쿠키의 토큰을 먼저 쓴다 (아래 "화면 쪽 수정") |

흐름
1. `empno`, `k`가 없으면 400. ASCII가 아니거나 너무 길어도 400(암호화가 한 글자 = 한 바이트를 전제로 한다).
2. 사용자 PC의 IP: `X-Forwarded-For`의 첫 값, 없으면 접속 주소. 주소 형식이 아니면 SSO를 부르지 않고 실패한다.
3. `instCode`를 **한 번** 만들어 `empno` · `k` · `empip`를 암호화하고 `GET {SSO_URL}?isencrypt=Y&empno=…&k=…&empip=…`.
4. 응답 XML의 `<return>`을 **같은 `instCode`** 로 복호화해 정확히 `"True"`일 때만 성공. `<msg>`는 로그 참고용.
5. 성공하면 사번 → 직원 스냅샷의 이메일(`mailer.employee_email`, 비밀번호 찾기와 같은 조회) → 그 이메일의 계정. 보관된 계정(`user.archived_at`이 있음 — 0.14.0까지는 `auth.active`가 꺼진 계정)이면 아래 7의 실패로 처리한다(로그 `account is not active`). 스냅샷에 사번이 없거나 계정이 없으면 **만들지 않고** `/auth?error=등록된 계정이 없습니다. 회원가입 후 이용해 주세요.`로 보낸다 — 로그인 화면이 그대로 나오므로 거기서 가입하면 된다. SSO 가 본인임을 확인한 뒤에만 이 문구가 나가므로(확인에 실패하면 아래 7의 문구) 남의 사번으로 계정 유무를 알아낼 수는 없다.
6. 세션은 `create_signin_response(source='sso')`로 발급한다 — 업스트림 경로 그대로라 단일 세션(JTI)·MFA·로그인 이벤트가 똑같이 적용된다. 화면에 넘기는 방식도 OAuth 콜백(`utils/oauth.py::handle_callback`)과 같다: `token` 쿠키(스크립트가 읽을 수 있게 HttpOnly 아님)를 심고 `/auth`로 보내면 로그인 화면이 받아서 메인으로 간다.
7. 그 밖의 실패는 전부 `/auth?error=SSO 인증에 실패했습니다.`로 보낸다(업스트림 OAuth 실패와 같은 방식 — 로그인 화면이 토스트로 안내). 원인은 서버 로그에만 남긴다. 안내를 읽을 수 있게 `?error=` 토스트는 10초 동안 띄운다(`src/routes/auth/+page.svelte`, 업스트림 기본은 4초).

반드시 지킬 것
- **암호화는 참조 구현이 단일 기준이다.** `encrypt` / `decrypt` / `make_inst_code`를 표준 암호로 바꾸거나 식을 정리하지 말 것. `test_sso_client.py`의 `_ref_*`는 참조 구현 사본이고, 모듈 결과가 그것과 전부 같아야 한다(차등 테스트). 연동 문서 초안에 적혀 있던 검증 벡터 3개(`encrypt("1234567")` / `"True"` / `"False"`)는 참조 구현의 출력과 달랐고(초안 값은 시작 키가 5040이 아니라 240일 때의 값이다), 문서의 규칙대로 참조 구현의 출력을 기준으로 삼았다. **실서버에서 정상 응답이 `unexpected decrypt result`로 떨어지면 이 불일치부터 의심할 것.**
- **날짜 키는 한국 날짜(KST)** 다. 서버가 UTC여도 `Asia/Seoul`로 계산한다.
- **`instCode`는 요청과 응답 판정에 같은 것을 쓴다.** 응답을 받을 때 다시 만들면 자정을 넘기는 순간 정상 응답이 풀리지 않는다.
- **판정은 fail-closed 다.** 비어 있음 / 평문(`"True"`라도) / 숫자가 아니거나 3의 배수 길이가 아님 / 복호화 결과가 `"True"`가 아님 / 예외 → 전부 실패. HTTP 200이 아니거나 리다이렉트(따라가지 않는다), XML이 아니거나 64KB를 넘어도 실패.
- **응답 XML은 앞뒤 공백을 걷어 내고 파싱한다.** 상대 서버가 선언부 앞에 빈 줄을 내보낸다. 인코딩은 utf-8을 먼저 보고 아니면 cp949(euc-kr).
- **`k`와 암호화한 값은 로그에 남기지 않는다.** 판정 결과·사번·IP는 남긴다. uvicorn 접근 로그에 찍히는 `/login?…&k=…`도 `k=***`로 가린다(`_RedactLoginQuery` — `uvicorn.access` 로거에 필터를 단다). `requests` 예외 문구에는 쿼리스트링이 들어가므로 예외 종류만 남긴다. SSO 응답값(`return`)은 세션·토큰 어디에도 넣지 않는다.
- **주소는 코드·문서·compose 어디에도 적지 않는다.** `SSO_URL` 환경변수로만 받고(단위 테스트가 소스에 주소가 없는지 확인한다), `SSO_ENABLED=true`인데 비어 있으면 **기동하지 않는다**(`require_config`).

설정(환경변수 전용, DB `config`를 거치지 않음): `SSO_ENABLED`(기본 false), `SSO_URL`, `SSO_TIMEOUT`(기본 10). 사번으로 계정을 찾으므로 직원 스냅샷이 필요하다(`MAIL_API_EMP_FILE` — 비밀번호 찾기와 같은 파일). TLS 검증은 `REQUESTS_VERIFY`. 요청 한도는 IP당 1분 30회.

화면 쪽 수정 (`src/routes/+layout.svelte`)
- 이미 로그인된 탭에서 SSO 주소로 다시 들어오면, 새 세션이 발급되면서 탭에 남은 예전 토큰은 무효가 된다(단일 세션). 그런데 화면은 예전 토큰부터 검사하고, 실패하면 `clearExpiredSession`이 로그아웃 호출과 함께 **`token` 쿠키까지 지워** 방금 받은 새 세션이 사라졌다(로그인 화면에 로그아웃된 채 남음 — 실제로 재현됨). 그래서 `/auth`로 들어왔을 때는 쿠키의 토큰을 먼저 쓰도록 했다. 스크립트가 읽을 수 있는 `token` 쿠키는 서버가 리다이렉트로 로그인시킨 경우(SSO·OAuth)에만 생기고, 일반 로그인·연장의 쿠키는 HttpOnly라 여기에 걸리지 않는다.
- 세션 관련 화면 수정이므로 브라우저 시계 ±180초 테스트를 다시 돌렸다(§6).

알려진 한계
- **`X-Forwarded-For`의 첫 값을 믿는다.** 사용자와 맞닿은 프록시가 이 헤더를 **덮어쓰지 않고 이어 붙이면** 사용자가 보낸 값이 첫 자리에 남아 PC IP를 속일 수 있다(유효한 `k`가 함께 있어야 로그인되기는 한다). 바깥쪽 프록시는 `X-Forwarded-For $remote_addr`로 덮어쓸 것. 프록시가 헤더를 넘기지 않으면 프록시 자신의 주소가 SSO 서버로 가서 거절된다.
- `k`는 주소(쿼리스트링)에 실려 온다. 앱의 접근 로그에서는 가리지만 앞단 프록시의 접근 로그에는 그대로 남는다.
- 개발 환경에서는 가짜 SSO 서버(참조 구현으로 요청을 풀고 응답을 암호화)로 검증했다. **실제 SSO 서버와의 연동은 0.13.5-fix1.3 을 올린 운영 서버에서 확인됐다**(2026-12, 암호화와 `X-Forwarded-For` 전달 모두 정상. 처음에는 `SSO_URL`의 경로가 틀려 `http status 404`로 실패했고, 주소를 바로잡은 뒤 로그인됐다).

---

# 3. 프런트엔드

### 3.1 이용 동의 모달, 변경 내역 자동 팝업 제거
- `src/lib/components/AgreementModal.svelte` + `static/agreement.md`: 최초 접속 시 고지문을 띄우고 "동의하기"를 눌러야 닫힌다. 동의 여부는 `localStorage.agreedToTerms`(브라우저 단위). 문구 수정은 `agreement.md`만 바꾸면 된다.
  - 0.13.5에서 화면을 업스트림 디자인(base 팔레트, 작은 본문 글자, 머리글·본문·바닥 3단)에 맞춰 다시 만들었다. 문구는 그대로다.
  - 고지문은 마크다운을 그대로 렌더링하고, 모양은 래퍼의 Tailwind 임의 변형(`[&>p:first-child]:…` 등)으로 입힌다. 규칙: **첫 문단 = 제목**, **번호 목록 = 항목(굵게)**, **하위 목록 = 세부 내용(흐리게, 불릿 없음)**, **마지막 문단 = 안내 상자**. `agreement.md`를 고칠 때 이 구조를 유지하면 모양이 그대로 따라온다.
  - 하위 목록은 번호 항목 아래 **3칸 들여쓰기**로 써야 번호 항목 안에 중첩된다(2칸이면 별도 목록으로 떨어진다). 강조 표시(`**…**`)가 어긋나면 `*`가 화면에 그대로 보이니 주의.
  - **다른 창보다 위에 띄운다(0.14.1-fix1).** 창들은 모두 `z-9999` 이고 나중에 붙은 쪽이 위로 온다. 0.14.x 의 설정 화면은 화면 전체를 덮는 창이라, 동의 기록이 없는 브라우저로 `/settings/…` 나 `/admin`(관리자용 웹의 첫 화면)에 바로 들어오면 **설정 창이 동의 창을 가렸다**(동의하지 않고 설정을 쓸 수 있었다 — 0.14.0-fix1 에도 있던 문제). `AgreementModal.svelte` 가 `containerClassName="p-3 z-99999!"` 를 넘겨 한 단계 높인다. 업스트림이 창의 z-index 체계를 바꾸면 이 값을 맞춘다.
  - 창 제목 `Agreement` 의 한글 번역(`이용 동의`)을 ko-KR 에 넣었다(전에는 영어로 나왔다).
- `src/lib/components/common/Modal.svelte`: `export let dismissible = true`. 0.13.5에서는 닫기 경로(Escape·닫기 단축키·배경 클릭)가 `requestClose` 하나로 모였으므로 **그 함수에서 막는다.**
- `(app)/+layout.svelte`: `onMount`의 `showChangelog.set(...)` 트리거를 제거해 로그인 시 변경 내역 모달이 자동으로 뜨지 않게 한다. **`<ChangelogModal>` 컴포넌트는 그대로 둔다** — 그 안에 라이선스 표시가 붙은 릴리스 식별자가 있고, 설정 > 정보의 "새로운 기능 보기" 버튼이 이 컴포넌트를 쓴다. (0.10.2-fix1에서는 컴포넌트까지 주석 처리했었다.)

### 3.2 기능 토글 UI
| 토글 | 위치 | 방법 |
|---|---|---|
| 화면/카메라 캡처 | `chat/MessageInput/InputMenu.svelte` | `showImageCapture` 조건에 `($config?.features?.enable_image_capture ?? true)` |
| 웹페이지 첨부 | `chat/MessageInput/InputMenu.svelte` | `showAttachWebpage` 파생값을 만들어 버튼과 `showAddContext`에 사용 |
| 웹페이지 첨부(지식) | `workspace/Knowledge/KnowledgeBase/AddContentMenu.svelte`, `EntryRow.svelte` | "Add webpage" 버튼을 `{#if}`로 감쌈 |
| 개인정보(성별·생년월일) | `chat/Settings/Account.svelte` | 두 `UserSettingField`를 `{#if}`로 감쌈. 0.14.0 이식 때 3-way 병합 결과가 깨져 **업스트림 원본에서 다시 만들었다** |
| 웹페이지 첨부 — 나머지 입구 **(0.14.1-fix1)** | `chat/Chat.svelte::uploadWeb`, `chat/MessageInput/Commands/Knowledge.svelte`·`AtCommands.svelte` | 모든 경로가 모이는 `uploadWeb` 맨 앞에서 막고(권한 없음 토스트), `#주소`·`@주소` 명령의 웹·유튜브 항목(`webUploadEnabled`)을 내지 않으며, 주소창의 `?load-url=`·`?youtube=` 는 확인 창도 띄우지 않는다 |
| 화면/카메라 캡처 — 나머지 입구 **(0.14.1-fix1)** | `channel/MessageInput/InputMenu.svelte`, `chat/MessageInput/CallOverlay.svelte` | 채널 입력창 메뉴의 "캡처" 버튼, 음성 통화 화면의 카메라(화면 공유) 버튼을 토글로 감쌈 |

- 키가 없으면(미인증 등) `?? true`로 노출된다. 끄려면 `false`가 내려와야 한다.
- **토글은 입구가 여러 곳이다.** 0.14.0-fix1 까지는 입력 메뉴의 버튼만 숨겨서, 웹페이지 첨부를 꺼도 입력창에 `#https://…` 를 치거나 주소에 `?load-url=` 을 붙이면 첨부가 됐고, 캡처를 꺼도 채널 입력창과 통화 화면에서는 됐다. 업스트림이 입구를 더하면 같은 토글에 묶는다(절차 6의 grep). 서버 API 는 막지 않는다(화면 숨김 전용이라는 성격은 그대로다).
- 토글이 다루지 않는 것(일부러 둔 것): 서버가 모델에게 보여 주려고 캔버스를 그림으로 뜨는 `canvas:screenshot`(화면·카메라 캡처가 아니다), 프롬프트 변수 `{{USER_GENDER}}`·`{{USER_BIRTH_DATE}}` 의 치환(입력 화면을 숨기는 것이지 저장된 값을 지우는 것이 아니다).
- 업스트림에 **`ui.visibility`(`UI_VISIBILITY` env, 관리자 설정 > 인터페이스 > 표시)** 가 새로 생겨 `chat.capture`, `chat.attach_webpage`를 포함한 컨트롤을 숨길 수 있다. 다만 관리자에게는 항상 보이고, 지식 베이스의 "Add webpage"와 개인정보 입력은 대상이 아니라서 커스텀 토글을 유지했다. 차기 버전에서 범위가 넓어지면 캡처·웹 첨부 토글은 업스트림 기능으로 대체를 검토할 것.

### 3.3 오류 문구 일반화
- `chat/Messages/Error.svelte`: 원문 대신 `$i18n.t('An error occurred. Please contact the administrator.')`만 표시한다. 업스트림의 새 마크업(Markdown 렌더링)을 대체했다.
  - 코드에는 `console.error('Chat Error:', content)`가 있지만 **프로덕션 빌드에서는 남지 않는다.** `vite.config.ts`가 `console.log`/`console.debug`/`console.error` 호출을 제거하기 때문이다(0.10.2도 동일). 원문은 서버 로그와 브라우저 네트워크 응답에서 확인한다. `Clock skew:` 로그도 같은 이유로 개발 빌드에서만 보인다.
- `apis/files/index.ts::uploadFile`: 비-JSON 오류 응답(프록시의 HTML 오류 화면 등)이면 고정 문구를 보여 준다. 0.14.0에서 업스트림이 같은 자리에 HTTP 상태 코드를 알려 주는 폴백을 넣었으므로, 고정 문구 뒤에 상태 코드를 붙였다(`서버 오류가 발생했습니다. 관리자에게 문의하세요. (413)` — 413이면 프록시의 업로드 크기 제한).
- `chat/Overview/Node.svelte`(채팅 개요 그래프, 0.14.1-fix1): 오류가 난 메시지의 칸과 툴팁이 `message.error.content` 를 그대로 보여 주던 것을 같은 고정 문구로 바꿨다(3곳).
- `chat/Chat.svelte`(0.14.1-fix1): 서버가 고정 문구(영문)를 돌려줄 때 토스트가 영어로 뜨던 것을 `localizeFixedError` 로 번역한다 — `handleOpenAIError` 와 요청 실패 `catch` 두 곳. **다른 오류 문구는 그대로 띄운다**(권한·한도 같은 앱 자체의 안내는 `constants.py` 에서 한글로 준다).
- `chat/MessageInput.svelte`: 업로드 실패 토스트를 `$i18n.t(...)`로.
- `chat/Settings/Account.svelte`: 프로필·세션 조회 실패 토스트를 고정 문구로.
- `i18n/locales/ko-KR/translation.json`: 키 3개 추가(`An error occurred. Please contact the administrator.`, `Something went wrong. Please contact administrator.`, `Agreement`), `Something went wrong :/` 번역 수정.

---

# 4. 배포 / 운영

### 4.1 Dockerfile, compose
- `Dockerfile` 3지점: ① `ARG UID=1000` / `GID=1000` ② `ENV HOME=/home/appusr` + `appgrp`/`appusr` 생성 + 권한 강화 블록의 `/root` → `$HOME` ③ 의존성 설치 직후 `pip3 install msoffcrypto-tool chardet nltk pyhwp` + nltk 데이터. `USE_CUDA`는 업스트림 기본(false) 그대로.
  - **0.14.1: 이미지가 커졌다.** 업스트림이 기동 시간을 줄이려고 파이썬 바이트코드를 빌드 때 미리 만들어 넣는다(`UV_COMPILE_BYTECODE=1`, `compileall`). 커스텀과 무관하다.
  - 0.13.5까지 있던 프런트 스테이지의 `ENV NODE_OPTIONS="--max-old-space-size=4096"`은 뺐다. 업스트림이 이 줄을 빌드 인자(`ARG NODE_OPTIONS`)로 바꿨고, 힙 크기는 `package.json`의 `build` 스크립트가 직접 준다(아래 "빌드 메모리").
  - 해시 고정 lock 파일로 설치한다. `msoffcrypto-tool`·`chardet`는 이미 lock에 있고, `nltk`·`pyhwp`만 추가 설치된다. **0.14.0에서 업스트림이 `unstructured`와 `pypandoc`(및 이미지의 `pandoc`)을 뺐으므로 앱 코드가 `nltk`를 쓰는 곳은 이제 없다.** 워크스페이스 도구·함수가 쓰고 있을 가능성 때문에 설치는 유지했다 — 쓰는 곳이 없다고 확인되면 차기에 이 줄을 빼도 된다.
  - **빌드 메모리**: `npm run build`는 `node --max-old-space-size=12288`로 돈다. Docker VM 메모리가 8GB면 프런트 스테이지가 `cannot allocate memory`로 실패한다. 빌드 전에 Docker 메모리를 14GB 이상으로 올리거나, 호스트에서 프런트를 먼저 빌드해 `./build`를 그대로 넣는 Dockerfile 변형(프런트 스테이지의 `npm ci`·`npm run build`만 뺀 것)으로 이미지를 만든다. 0.13.5-fix1 계열, 0.14.0-fix1, 0.14.1-fix1의 배포 이미지는 뒤의 방법으로 만들었다.
  - 호스트 빌드는 `static/pyodide/pyodide-lock.json`을 고치고 새 휠을 내려받는 일이 있다. 빌드 뒤 `git checkout -- static/pyodide/pyodide-lock.json`으로 되돌리고, `build/pyodide/`의 lock과 휠이 저장소의 것과 같은지 확인한 다음 이미지를 만든다.
- `docker-compose.yaml`: 우리 파일을 유지한다(단일 서비스, 커스텀 env 집약). 이미지 태그만 버전에 맞춘다.
- `package.json` version = 브랜치명. `.gitignore`에서 `CLAUDE.md` 제외 해제.
- CI 워크플로우는 업스트림과 동일(커스텀 없음). 이미지는 로컬에서 빌드한다.

### 4.2 운영 스크립트 (`scripts/*.sh`, PostgreSQL 직결)
- `cleanup_chats.sh`: N일 지난 chat 삭제(기본 dry-run). **FK가 없는 연관 테이블 정리**(`automation_run.chat_id` NULL, `chat_view_state`, `resource_tag`)를 본 삭제 앞에 한다. `chat_message`/`shared_chat`/`chat_file`은 FK CASCADE로 지워진다. 댓글·알림은 앱 스케줄러만 정리한다. 내부 하위 채팅(§2.4)은 부모와 묶지 않고 각자의 날짜로 판단한다 — 부모가 먼저 지워지면 하위 채팅은 자기 날짜가 될 때까지 남는다.
- `chat_audit_report.sh`: `--detail`의 본문은 **`chat_message` 테이블**에서 읽는다(0.13.x부터 메시지는 chat JSON에 없다). 내부 하위 채팅도 한 건의 대화로 집계된다.
- 세 스크립트 모두 0.14.1 스키마에서 수정 없이 동작한다(검증함, §6). 0.14.1이 바꾼 `auth.active`·`pinned_note`는 스크립트가 쓰지 않는다.
- `daily_active_users.sh`: 변경 없음(chat의 `created_at`/`updated_at`만 사용).

---

# 5. 업스트림이 흡수했거나 바뀐 것 (중복 적용 금지)

| 항목 | 0.14.1 상태 |
|---|---|
| OAuth 로그인의 JTI 저장 (`utils/oauth.py`) | 불필요 — 공통 로그인 경로 사용 |
| 토큰 검증 + 사용자 조회 | **`get_token_user`로 통합** — JTI 검사·`restrict_admin`을 이 함수에 둔다 (§1.2, §2.3) |
| 401 인터셉터, 15초 만료 점검, 만료 세션 정리 | 업스트림 보유 (`clearExpiredSession`) |
| 로그아웃 시 저장소·뷰 상태 정리 | 업스트림 `userSignOut()`이 수행. 0.14.0부터 요청 전에 토큰을 먼저 지운다 (§1.5) |
| 탭 간 로그아웃 | 업스트림이 `localStorage` 이벤트로 구현 — 이 포크에서는 발동하지 않는다 (§1.5) |
| 변경 내역 모달 표시 여부 | 사용자 설정(`showChangelog`)으로도 끌 수 있음 |
| 컨트롤 숨김 | `ui.visibility` (§3.2) |
| 계정 단위 토큰 무효화 | `auth.session_stamp` |
| 채팅 메시지 저장 위치 | `chat_message` 테이블 |
| Tika 4 지원 | `rag.tika_server_version` 분기 |
| `SERVER_CONNECTION_ERROR` 등 식별자 | 라이선스 보호 주석 — 변경 금지 |
| 설정 화면 | **화면 전체를 덮는 창**이 됐고 `/admin`도 이 창으로 열린다 → 타이머 자리 추가 (§1.6) |
| 문서 추출 의존성 | `unstructured`·`pandoc` 제거, EPUB·ODT·MSG 내장 리더 추가. **내장 리더는 `.doc`·`.ppt`(구형 이진 형식)를 더 이상 읽지 않는다** — Tika 같은 외부 추출기를 쓰는 설정이면 영향 없음 |
| API 키 저장 | SHA-256 해시로 저장(`3b7e1c9a5f20`, 되돌릴 수 없음). 기존 키는 계속 동작하고, 발급 뒤에는 끝 4자리 힌트만 보여 준다 |
| 환경변수 이름 | 문서 검색 관련 `RAG_*` → 접두 없는 이름(`EMBEDDING_MODEL` 등), `TASK_MODEL*` → `SYSTEM_MODEL*`. 옛 이름도 계속 읽는다. Dockerfile의 `RAG_EMBEDDING_MODEL` 기본값은 업스트림이 일부러 옛 이름으로 둔 것이다 |
| 워크스페이스 도구·함수 | 메서드가 `async def`여야 한다. 호환되는 옛 코드는 로드할 때 자동 변환, 안 되면 로드 오류에 메서드 이름이 나온다 |
| 계정 비활성 | **`auth.active` 삭제 → `user.archived_at`(보관)** (0.14.1). 커스텀 코드가 `auth.active`를 읽던 2곳을 고쳤다 (§2.7, §2.8) |
| 고정 항목 | `pinned_note` 테이블 → `resource_pin`(노트·폴더·캔버스·아티팩트 공용, 0.14.1). 채팅 고정은 `chat.pinned` 그대로 |
| DB 연결 풀 | **0.14.1이 "연결을 쥔 채 두 번째 연결을 기다리는" 문제를 고쳤다**(`internal/db.py::get_async_db_context` — 트랜잭션 중인 세션이 넘어오면 재사용). 0.14.0에서는 동시 요청이 풀 크기(기본 15)를 넘으면 30초 뒤 실패하고, 모델 조회(`Models.get_model_by_id`)가 그 오류를 삼켜 채팅에 `Model not found`가 뜬다(운영에서 이 문구가 보고됐고 같은 이미지로 재현했다. 운영 로그의 `QueuePool limit` 동반 여부는 확인하지 못했다). 0.14.0에서 임시로 넣었던 `DATABASE_ENABLE_SESSION_SHARING=true`는 0.14.1에서 빼도 된다(검증함, §6). **오류를 삼키는 코드 자체는 0.14.1에도 그대로다** — 다른 DB 오류가 나면 같은 문구가 다시 나올 수 있으니, `Model not found`가 보이면 같은 시각의 `QueuePool limit`·DB 오류 로그부터 본다 |
| JSON 처리 | `orjson` → `jiter`. `ENABLE_ORJSON`은 무시되고 `ENABLE_JITER`(기본 켜짐)로 바뀌었다 |
| 새 기능의 기본값 | 캔버스·아티팩트·Tether가 **기본 켜짐**, 런타임(Ollama·llama.cpp 설치)은 `OFFLINE_MODE`가 아니면 켜짐 — 적용 가이드 7장 |

---

# 6. 검증

차기 버전에서도 최소 아래 항목을 다시 확인한다. 0.14.1 이식 때의 결과는 아래 "검증 기록"에 있다(0.14.0 이식의 기록은 `CUSTOMIZATIONS_0.14.0-fix1.md`, 0.13.5 계열은 `CUSTOMIZATIONS_0.13.5-fix1.md`).

1. 빌드 통과(프런트 전체 빌드 포함), 컨테이너 기동, `/health` 200.
2. **이전 버전 상태 DB의 업그레이드**: 직전 fix 이미지로 만든 PostgreSQL DB(계정·대화·API 키·자동화·설정 행 포함)를 새 이미지로 기동 → head가 merge 리비전 하나, 신규 테이블·컬럼 생성, 기존 계정 로그인·대화 본문·설정값·API 키 유지.
3. API(`run.sh api`): 재로그인 시 이전 토큰 401, refresh 후 이전 토큰 401·새 토큰 200, signout 후 401, 무효 토큰 signout이 현재 세션을 끊지 않음, 비밀번호 정책 거부, `/api/config` features.
4. **브라우저 시계 시프트(Playwright, `JWT_EXPIRES_IN=3m`)**: `Date`를 +180초/−180초 옮긴 브라우저로 로그인 → 세션 유지, 유휴 시 서버 시간 기준 만료 시점에 로그아웃, 수명 절반 경과 후 클릭 시 자동 갱신.
5. 화면: 타이머가 화면별로 **맨 위에 하나만 보이는지**(큰 화면·좁은 창·모바일 × 채팅·워크스페이스·노트·설정 창·그 버전의 새 화면), SSO·비밀번호 재설정 화면.
7. **동시 요청**(`run.sh load`): 일반 사용자 계정으로 채팅 40건·100건을 한꺼번에 보내 전부 응답이 오는지(기본 DB 풀 설정). 0.14.0에서는 40건에서 `Model not found`와 `QueuePool limit`이 났다. 풀 설정별 대조는 `scripts/verify/load_test_local.sh`, 이미 돌고 있는 서버에 거는 부하 테스트는 `scripts/load_test.py`(`scripts/verify/README.md` "부하 테스트").
8. **관리자 낮춤의 HTTP 밖 경로**(`run.sh restrict`): 같은 DB 의 관리자용 웹·사용자용 웹에서 관리자 계정으로 남의 캔버스·아티팩트에 내장 도구와 웹소켓으로 접근 — 관리자용 웹에서는 되고 사용자용 웹에서는 전부 거절.
9. **응답 도중 오류·파일 처리 실패**(`run.sh mask`): 실제 화면으로 대화를 보내 화면·토스트·웹소켓 프레임·저장된 대화에 원문이 없는지, 파일 상태에 고정 문구가 남는지.
10. **토글의 모든 입구와 동의 창**(`run.sh uimisc`): 끈 서버에서 `#`·`@` 명령, 주소창 파라미터, 채널 캡처, 통화 카메라가 모두 막히는지. 설정 화면으로 바로 들어와도 동의 창이 맨 위에 뜨는지.

검증 스크립트는 `scripts/verify/`에 있다(`README.md` 참조). 실패가 나오면 직전 버전 이미지에 같은 단계를 돌려 스크립트 문제인지 제품 문제인지부터 가린다.
6. 수동: 이용 동의 모달, 토글된 메뉴 숨김, HWP 업로드, 관리자 설정 저장 후 재기동 유지.

### 검증 기록 (2026-12-18, 0.14.1 이식)

두 가지 이미지에서 확인했다. 브라우저 검사는 Playwright, 토큰 수명 3분.

- **검증용 arm64 이미지** — 0.14.0-fix1 arm64 이미지 위에 0.14.1-fix1의 백엔드 전체, 호스트에서 빌드한 프런트, lock 파일이 달라진 파이썬 패키지(추가·버전 변경은 설치, 0.14.1에서 빠진 39개는 삭제)를 얹은 것이다. 작업 당시 패키지 저장소 내려받기가 매우 느려(약 70~180KB/s, 파이썬 패키지 단계만 68분) 전체 빌드를 기다리는 동안 기능 검증과 수정을 이 이미지로 먼저 했다. 표의 각 항목은 이 이미지에서 통과한 뒤 최종 이미지에서 다시 통과했다.
- **최종 `linux/amd64` 이미지** — 정식 Dockerfile 빌드. 표 맨 아래 두 줄.

스크립트는 `scripts/verify/`에 있고(`run.sh all <새 이미지> <직전 이미지>`), 아래 표의 항목은 그 실행기의 단계와 같다.

| 항목 | 방법 | 결과 |
|---|---|---|
| 프런트 전체 빌드 | 호스트에서 `npm run build` | 통과 |
| **0.14.0-fix1 상태 DB 업그레이드** | PostgreSQL 18에 0.14.0-fix1 이미지로 계정 4개(그중 1개는 `auth.active=false`)·대화 3건(메시지 6건)·API 키·자동화·고정한 노트·config 행을 만든 뒤 새 이미지 기동 (18항목) | 업스트림 리비전 5개 + merge 리비전 적용(마이그레이션 구간 1초 미만). head는 `d4f6b8c0e2a3` 하나, 신규 테이블(`canvas`, `artifact`, `artifact_history`, `note_link`, `note_history`, `resource_pin`) 생성, `auth.active` 삭제·`user.archived_at` 추가, **비활성이던 계정만 보관으로 넘어가 로그인이 403**, 건수·config 행 보존(`auth.jwt_expiry`, 꺼 둔 토글 포함), 기존 계정 로그인, 대화 목록·본문 표시, 이전에 발급한 API 키 동작, 자동화 조회, 고정한 노트가 `resource_pin`으로 이전되고 `pinned_note` 테이블은 삭제 |
| **동시 채팅** | PostgreSQL, 일반 사용자 40명, DB 풀 기본값(`DATABASE_ENABLE_SESSION_SHARING`·`DATABASE_POOL_SIZE` 없음). 사용자 토큰으로 채팅을 한꺼번에 전송 | **0.14.1-fix1: 40건×2회, 100건×2회 전부 200**(0.4~1.7초), 서버 로그에 `QueuePool limit`·`Model not found` 0줄. (검증용 이미지로 세 번 돌린 가운데 한 번, 100건 중 요청 하나가 69.5초 걸렸다 — 응답은 200 이고 서버 로그에 오류가 없었다. 같은 PC 에서 이미지 빌드가 돌던 때였다. 뒤에 다시 나와(37초·70초) 따져 보니 **시험 환경의 네트워크 경로**에서 생기는 지연이었다 — 요청이 가짜 모델 서버에 닿기 전에 멈췄고, 가짜 모델 서버를 PC 가 아니라 같은 Docker 네트워크 안에 두자 동시 100건×50회(5,000건)에서 한 번도 나오지 않았다(최대 2.9초). PC 에 둔 채로는 50회에 5회 나왔다. Docker Desktop(Mac)의 `host.docker.internal` 구간으로 보이며 그 안의 정확한 원인까지는 보지 않았다.) **대조 — 같은 시험을 0.14.0-fix1에: 40건 중 35건이 30초 뒤에 응답, 5건은 500**, 로그에 `QueuePool limit`·`Model not found` 19줄(응답이 느린 모델 서버를 붙인 다른 시험에서는 40건 중 19건이 60초 뒤 `{"detail":"Model not found"}`) |
| API 44항목 | 새 DB 컨테이너, curl·소켓 클라이언트 | 전부 통과 — 로그인 응답의 `server_timestamp`·`expires_at`, 재로그인 시 이전 토큰 HTTP 401·웹소켓 `user-join` 거절, refresh 후 이전 토큰 401·새 토큰 200·HttpOnly 쿠키, 무효 토큰의 signout이 현재 세션을 끊지 않음, signout 후 401, 네이티브 세션 4개 경로 403, 비밀번호 정책 6종 거부, `/api/config` features, API 키(JTI 대상 아님·세션 조회 불가·발급 뒤 원문 미노출), 업로드 확장자 고정 문구 |
| `DISABLE_ADMIN` | API 12항목(전용 컨테이너). 화면 11항목 — PostgreSQL 하나를 같이 보는 사용자용 웹과 관리자용 웹에서 버튼·메뉴·설정 탭을 수집해 비교 | API: 로그인·세션·refresh 응답 role=user, 관리 API 403. 화면: 사용자용 웹에서 관리자 계정의 사용자 메뉴·첫 화면·설정 창·워크스페이스가 일반 계정과 같고, `/admin`으로 직접 가도 들어가지 못하며, 막힌 API 호출 0건. 같은 계정이 관리자용 웹에서는 관리 메뉴 3개와 설정 탭 18개가 보임 |
| **보관 계정 11항목** (0.14.1 추가) | SSO·비밀번호 재설정을 켠 서버에서 관리자가 계정을 보관 → 복원 | 보관 전에는 SSO 로그인·재설정 메일 발송 정상. 보관 즉시 그 계정의 기존 세션 401, SSO 로그인은 실패 안내(쿠키 없음, 로그 `account is not active`), 비밀번호 로그인 403, 재설정 요청은 응답이 같고 메일은 나가지 않음(로그 `unknown or ineligible`). 복원하면 SSO 로그인이 다시 된다 |
| 오류 원문 은닉 13항목 | 내부 정보를 담은 오류를 내는 가짜 모델 서버 | `/api/chat/completions`·`/openai/chat/completions`의 JSON 500·HTML 502·SSE 400·스트림 요청, `/openai/responses` 모두 고정 문구만 응답. 서버 로그에 원문 기록 |
| **응답 도중 오류 26항목** (0.14.1-fix1 추가) | 실제 채팅 화면으로 대화를 보냄(Playwright). 가짜 모델 서버가 200 응답 안에서 오류를 주는 5가지: 스트림 도중 error 청크, 스트림의 `finish_reason == 'error'`, 접두 없는 JSON 줄, 비스트리밍 본문의 error, 비스트리밍 `finish_reason == 'error'` | 다섯 경우 모두 화면에 고정 문구, 토스트는 번역된 고정 문구, **웹소켓 프레임과 저장된 대화에 원문 없음**, 서버 로그에는 원문(`Provider returned error …`) |
| **파일 처리 실패 문구 6항목** (0.14.1-fix1 추가) | 임베딩 요청이 실패하는 서버에 파일 업로드 | 파일 상태·업로드 응답·파일 조회 응답에 고정 문구만 있고 원인 문자열 없음, 빈 파일은 "내용이 비어 있음"을 그대로 알림, 서버 로그에 원인 기록 |
| **관리자 낮춤의 HTTP 밖 경로 19항목** (0.14.1-fix1 추가) | PostgreSQL 하나를 같이 보는 관리자용 웹과 사용자용 웹. 일반 사용자가 만든 캔버스·아티팩트·노트에 관리자 계정으로 접근 | 관리자용 웹: HTTP·웹소켓(`artifact:join`)·내장 도구(`manage_canvas`, `manage_artifact`) 모두 허용. **사용자용 웹: 전부 거절**(HTTP 403, 소켓 입장 거절, 도구 `Access denied`, 삭제 시도 실패), 주인은 정상 입장 |
| 대화 자동 삭제 | PostgreSQL, 400일 전으로 돌린 대화 + 그 대화의 내부 하위 채팅 + 최근 대화의 내부 하위 채팅 | 오래된 대화와 그 하위 채팅 삭제(2건), 최근 대화의 하위 채팅은 유지, 주인 없는 메시지 0건 |
| 운영 스크립트 3종 | 업그레이드한 PostgreSQL DB | `daily_active_users`, `chat_audit_report --detail`(제목·본문 표시), `cleanup_chats`(dry-run·실행) 정상, 실행 후 주인 없는 메시지·보기 상태 0건 |
| 비밀번호 재설정(메일 API 방식) 44항목 | 가짜 메일 API 서버 + 직원 스냅샷 | 전부 통과 |
| 사내 SSO | 단위 테스트 31개(이미지 안), 통합 34항목(가짜 SSO 서버) | 전부 통과 |
| 옛 방식 Filter | `def inlet`/`def outlet`로 쓴 Filter를 등록해 전역 적용 | 저장 시 `async def`로 자동 변환, 정상 응답, `inlet`의 차단이 동작 (5항목) |
| 타이머 자리 33항목 | 큰 화면·어두운 테마·좁은 창(820)·모바일(390) × 새 채팅·대화·워크스페이스·노트·관리 설정·플레이그라운드, **0.14.1의 새 화면(라이브러리·캔버스 목록·아티팩트 목록, 캔버스 편집·노트 편집)**. 맨 위에 실제로 보이는 타이머만 센다 | 화면마다 하나, 화면 안, 다른 버튼·탭과 겹치지 않음 |
| 타이머 동작 16항목 | 운영 빌드 | `mm:ss` 표기와 1초 감소, 연장 버튼(갱신 200·토큰 교체·10초 잠금), 화면 분할·창 크기 전환, 60초 이하 강조와 경고 창, 경고 창에서 연장 |
| 설정 창·모바일 탭 서랍 13항목 | 운영 빌드 | 관리 설정 창 머리줄에 타이머 하나, 항목을 바꿔도 유지, 창 안의 연장 버튼 동작, 설정 창을 연 채 1분 이하가 되면 경고 창이 설정 창 위에 뜨고 거기서 연장하면 설정 창이 그대로 유지, 창을 닫으면 탭 줄의 타이머. 모바일: 채팅 상단 바 → 워크스페이스 탭 서랍의 탭 줄 → 서랍 닫은 뒤 → 설정 창에서 각각 하나 |
| 토큰 수명 8시간·60분·3일 표기 6항목 | 관리자 설정으로 수명을 바꿔 가며 | 통과 |
| 브라우저 시계 ±180초 세션 11항목 | `Date`를 옮긴 브라우저, 비밀번호·SSO 로그인 | 로그인 유지, 남은 시간은 서버 기준, 가만히 두면 서버 만료 시점(181초)에 로그아웃, 수명 절반 뒤 클릭 시 자동 연장 |
| SSO 화면 27항목 | 운영 빌드 | 포털 진입 후 로그인된 채 도착(6), 이미 로그인된 탭에서 재진입(11), 계정 없는 사번의 안내와 가입 링크(10) |
| 아이디·비밀번호 찾기 화면 31항목 | 운영 빌드, 사원번호 방식 | 통과 |
| 이용 동의·기능 토글 25항목 | 기본값 서버와 토글을 끈 서버(둘 다 채널 켬) | 동의 기록이 없으면 모달, Escape·바깥 클릭으로 닫히지 않음, 변경 내역 모달 자동 표시 없음. **설정 화면(`/settings/…`, `/admin`)으로 바로 들어와도 동의 창이 맨 위에 보이고, 동의하면 설정 화면이 그대로 남음**, 제목은 "이용 동의". 끈 서버에서는 "웹페이지 첨부"와 성별·생년월일 입력이 없고, **`#주소`·`@주소` 명령의 웹 첨부 항목, 주소창 `?load-url=` 의 확인 창, 채널 입력창의 "캡처", 통화 화면의 카메라 버튼이 모두 없음**. 기본값 서버에는 전부 있음 |
| 세션 타이머 표기 단위 테스트 | `npx vitest run src/lib/utils/sessionTimer.test.ts` | 5개 통과 |
| **최종 `linux/amd64` 이미지** | 정식 Dockerfile 빌드(커밋 `c8cd75792`), 에뮬레이션으로 실행. **위 표의 모든 항목을 같은 실행기(`scripts/verify/run.sh all`)로 다시 수행** | 31개 단계 전부 통과("전체: 통과") — 업그레이드 18, 관리자 화면 비교 11, 대화 자동 삭제 6, 운영 스크립트, API 44 + 12, 관리자 낮춤 19, 동시 채팅(40건·100건 전부 200, 0.7~2.9초, 로그 0줄), 오류 은닉 13, 응답 도중 오류 26, 파일 처리 실패 6, 옛 방식 Filter 5, 비밀번호 재설정 44, SSO 단위 31·통합 34, 보관 계정 11, 타이머 자리 29·편집 화면 4·동작 16·설정 창 13·수명 표기 6, 브라우저 시계 11, SSO 화면 27, 재설정 화면 31, 이용 동의·토글 25. 이미지: 버전 `0.14.1-fix1`, 빌드 해시 일치, uid 1000, `x86_64`, 파싱 의존성 import |
| 네트워크 차단 기동 | 최종 이미지, `--network none` 컨테이너 | 기동, 가입·로그인, 파일 업로드·처리 완료, 지식 베이스 추가(임베딩)와 검색 정상(기본 임베딩 모델) |

검사 도중 찾아 고친 것
- 업스트림 마이그레이션이 `auth.active` 열을 지우는데 SSO 로그인과 비밀번호 재설정이 그 열을 읽고 있었다(기동은 되고 그 두 기능만 실행 중에 죽는 형태). 이식 단계의 코드 대조에서 찾아 `user.archived_at`으로 바꿨고, 위 "보관 계정" 검사로 확인했다.
- **이식 뒤 "새로 생긴 코드에 원칙이 빠진 곳" 점검**(백엔드·프런트를 따로, 이식한 사람과 다른 눈으로)에서 나온 것. 앞의 둘은 0.14.1 이 만든 빈틈이고 나머지는 0.14.0-fix1 에도 있던 것이다.
  - 사용자용 웹에서 관리자 계정이 새 내장 도구(`manage_canvas`, `manage_artifact`)와 새 소켓 핸들러(`artifact:join`)로 남의 캔버스·아티팩트를 읽고 지울 수 있었다 → 같은 방식의 기존 지점까지 전부 `restrict_admin` (§2.3).
  - 첨부 칩 툴팁(0.14.1 신규)과 경고 토스트가 파일 처리 실패의 원문을 보여 줬다 → 서버에서 고정 문구로 (§2.2).
  - 응답 도중에 온 모델 서버 오류의 원문이 토스트·웹소켓·대화 기록에 그대로 나갔다 → `utils/middleware.py` 에서 가림 (§2.1). 첫 검사에서 `finish_reason == 'error'` 청크가 웹소켓으로 원문을 내보내는 것이 잡혀 한 번 더 고쳤다.
  - 웹페이지 첨부를 꺼도 `#주소`·`@주소`·주소창 파라미터로는 첨부가 됐고, 화면 캡처를 꺼도 채널 입력창과 통화 화면에서는 됐다 → 입구 전부를 토글에 묶음 (§3.2).
  - 설정 화면으로 바로 들어오면 설정 창이 이용 동의 창을 가렸다(0.14.0-fix1 이미지에서도 재현) → 동의 창을 위로 (§3.1).
- 검증 스크립트를 저장소로 옮긴 뒤 처음 돌렸을 때 화면 검사가 전부 실행되지 않았다(저장소의 `package.json` 이 `"type": "module"` 이라 `.js` 가 ES 모듈로 읽힌다) → `.cjs` 로 바꾸고, 실행기가 "결과 줄이 없는 단계"를 실패로 세게 했다.

검증 스크립트에 대해
- 0.14.0 이식 때 쓴 검증 스크립트는 임시 폴더와 함께 사라져 작업 기록에서 복원했다. 복원본이 마지막 판보다 옛 판인 것이 있어 처음 돌렸을 때 실패가 나온 항목(SSO 통합, 비밀번호 재설정 3항목, API 키 3항목, 관리자 화면 비교)은 **같은 스크립트를 0.14.0-fix1 이미지에 돌려 결과가 같은지** 먼저 본 뒤 스크립트를 고쳤다. 제품 쪽 차이로 확인된 실패는 없었다. 다음 이식부터는 스크립트를 저장소에 두는 것을 검토할 것.

확인하지 못한 것
- **Responses API 경로의 응답 도중 오류.** 코드는 같은 방식으로 고쳤지만 가짜 서버로 재현한 것은 Chat Completions 5가지 경우뿐이다. Responses API 로 붙는 연결을 쓰게 되면 `scripts/verify/fake_llm.py` 에 그 경로를 더해 확인할 것.
- 웹소켓 없이 API 키로 직접 부르는 호출자에게 가는 200 스트림 안의 오류(가리지 않는다, §2.1).
- 이미지 보기·편집 창이 열린 상태에서 만료 경고 창이 그 위에 뜨는지(같은 구조인 설정 창으로만 확인).
- 실제 운영 DB 규모의 마이그레이션 시간. `0.13.5-fix1.x`·`0.10.2-fix1.x`에서 0.14.1로 바로 올리는 경로.
- **0.14.1의 새 기능 자체**(캔버스, 아티팩트 저장·보기, 홈 위젯, 런타임 설치, SAML 로그인, 사용자 활동·권한 미리보기)의 동작. 새 화면에서 타이머가 보이는지와 계정 보관만 확인했다.
- **업무 연동 Filter(`mcp-server` 저장소)의 실제 동작.** 옛 방식 Filter의 자동 변환과 실행만 위 표대로 확인했다. 0.14.1도 내장 도구 이름 일부를 바꿨으므로(`create_tool` → `manage_tool`, `view_note` → `manage_note` 등) 도구 이름에 의존하는 로직이 있으면 리허설에서 확인한다.
- 벡터 DB의 기존 컬렉션 검색, Tika/HWP 업로드, LDAP·OAuth 로그인, 인사 동기화의 실제 API 연동, 실제 사내 메일 API 발송.
- 사내 SSO의 실제 서버 연동. 0.14.1-fix1의 SSO 코드는 계정 비활성 조건 한 줄을 빼면 0.14.0-fix1과 같다.

**업스트림 동작 변화 (커스텀과 무관, 운영에 영향)** — 적용 가이드(`UPGRADE_GUIDE_to_0.14.1.md`) 7장에 정리했다. 요약: 계정 비활성이 "보관"으로 바뀜, 캔버스·아티팩트·Tether·런타임이 기본 켜짐, 사이드바에 라이브러리, 공유 폴더의 폴더 메모리가 구성원 공용으로 바뀜, 일부 내장 도구·API 경로 이름 변경, 이미지 크기 증가.
