# Open WebUI 0.14.0-fix1 폐쇄망 운영 적용 가이드

> ⚠️ **[2026-12-18] 이 문서는 대체되었다.** 현재 적용 가이드는 **`UPGRADE_GUIDE_to_0.14.1.md`**(0.14.0-fix1 → 0.14.1-fix1)이다. 본 문서는 0.13.5-fix1.x → 0.14.0-fix1 전환의 기록으로 보존한다. 7장의 비밀번호 재설정·사내 SSO 설정 방법은 0.14.1-fix1에서도 그대로 쓴다.

폐쇄망 운영 서버를 `0.13.5-fix1` ~ `0.13.5-fix1.3`에서 `0.14.0-fix1`로 올리는 절차다. 이미지 빌드와 반입 준비는 다루지 않는다 — 이미지 파일이 서버에 들어와 있는 상태에서 시작한다.

> **`0.13.5-fix1.4`는 서버에 올리지 않고 건너뛴다.** 그 버전의 변경(로그아웃 타이머 모양·자리)은 이 버전에 들어 있다.
>
> 이번에 달라지는 것 (자세한 내용은 7장)
> - 업스트림 0.14.0 으로 올라간다. **보안 수정이 포함돼 있다**(업스트림이 내용은 CVE 발급 뒤 공개한다고 밝혔다). 성능 개선과 새 기능(팀 공유, 폴더 작업 보드, 자동화 확장, 캘린더 연동 등)이 함께 들어온다.
> - 화면 위에 떠 있던 `로그아웃 N분 N초 남음` 대신 상단 바 오른쪽에 `59:59 [연장]` 형태로 나온다(1시간 이상이면 `1:00:00`). 설정 화면에서는 머리줄 오른쪽에 나온다. 자동 로그아웃·자동 연장·만료 경고 창의 동작과 설정은 그대로다.
> - 사내 커스텀(단일 세션, SSO, 비밀번호 재설정, `DISABLE_ADMIN`, 대화 자동 삭제, 인사 동기화, 오류 문구 은닉 등)은 동작과 환경변수가 그대로다.

**전제**
- 현재 `0.13.5-fix1` ~ `0.13.5-fix1.3`으로 운영 중이다(DB 구조가 모두 같다. `alembic_version = b2d4f6a8c0e1`).
- 구성: PostgreSQL(메인 DB) + 벡터 DB + 데이터 볼륨(`/app/backend/data`). 사용자용 웹(`DISABLE_ADMIN=true`)과 관리자용 웹이 **같은 DB**를 본다.
- 컨테이너는 기동할 때 DB 마이그레이션을 스스로 실행한다. 수동 명령은 없다.
- 전환 중 서버에서 인터넷 접속이 필요한 단계는 없다.

> **되돌릴 수 없는 전환이다.** 새 버전은 API 키를 해시로 바꿔 저장하고(원래 값으로 되돌릴 수 없다), 자동화 데이터의 형식과 일부 열 이름을 바꾼다. 전환에 성공한 DB에 구 이미지를 다시 물리면 안 된다. 내려가는 방법은 **백업 복원**뿐이다.
>
> **두 웹을 같이 올린다.** DB 구조가 바뀌므로 사용자용 웹과 관리자용 웹을 한 번에 전환한다. 한쪽만 새 버전이면 구 버전 쪽이 오류를 낸다.

`0.10.2-fix1.x`에서 바로 올리는 경로는 확인하지 않았다. 마이그레이션은 이어서 적용되도록 돼 있지만, 그 경우에는 `UPGRADE_GUIDE_to_0.13.5.md`의 1장(사전 조사: 이메일 중복 등)과 6장(메시지 이전 도중 실패)을 함께 보고 **반드시 리허설부터** 한다.

## 반입물
- 이미지 파일: `ax-open-webui-0.14.0-fix1-linux-amd64` (확장자 없음. 내용은 gzip으로 압축한 `docker save` 결과)
  - 플랫폼 `linux/amd64`, 이미지 이름 `ax/open-webui:0.14.0-fix1`
  - 빌드 기준 커밋 `35ce78fc2` — 로드 후 `docker run --rm --entrypoint sh ax/open-webui:0.14.0-fix1 -c 'echo $WEBUI_BUILD_HASH'`로 확인할 수 있다
  - 반입 후 손상 여부 확인: `sha256sum ax-open-webui-0.14.0-fix1-linux-amd64`
    → `6b66fea9b453ce7ee4660653ee3d3ed5a693ea825d19e56b3e0cd88980ca6820`
- 운영 스크립트 3종: `scripts/cleanup_chats.sh`, `chat_audit_report.sh`, `daily_active_users.sh` (0.13.5-fix1 계열과 내용이 같다. 이미 그 버전을 쓰고 있으면 교체하지 않아도 된다)
- 이 문서

---

## 1. 사전 조사와 공지 (전환 전)

운영 DB에서 실행하고 결과를 적어 둔다.

- [ ] **① 마이그레이션 상태**
  ```sql
  SELECT version_num FROM alembic_version;
  ```
  | 결과 | 판정 |
  |---|---|
  | `b2d4f6a8c0e1` 1행 | 정상. 진행 |
  | 2행 이상 / 그 외 값 | **중단.** 상태를 분석한 뒤 진행 |

- [ ] **② 설정 스냅샷** (전환 후 그대로인지 대조)
  ```sql
  SELECT key, value FROM config
  WHERE key IN ('auth.jwt_expiry', 'chat.delete.enable', 'chat.delete.days',
                'ui.enable_image_capture', 'ui.enable_webpage_attachment', 'ui.enable_user_personal_info')
  ORDER BY key;
  ```

- [ ] **③ 건수와 크기** (전환 후 대조)
  ```sql
  SELECT 'user' t, count(*) FROM "user"
  UNION ALL SELECT 'auth', count(*) FROM auth
  UNION ALL SELECT 'chat', count(*) FROM chat
  UNION ALL SELECT 'chat_message', count(*) FROM chat_message
  UNION ALL SELECT 'file', count(*) FROM file
  UNION ALL SELECT 'knowledge', count(*) FROM knowledge
  UNION ALL SELECT 'api_key', count(*) FROM api_key
  UNION ALL SELECT 'automation', count(*) FROM automation;
  SELECT pg_size_pretty(pg_database_size(current_database()));
  ```

- [ ] **④ API 키를 쓰는 사람에게 미리 알린다.** 전환 뒤에는 설정 화면에서 자기 키의 원래 값을 다시 볼 수 없다(끝 4자리만 보인다). **기존 키는 그대로 동작한다.** 값을 따로 적어 두지 않은 사람은 전환 전에 복사해 두거나, 전환 뒤 새로 발급해야 한다. ③의 `api_key` 건수가 0이면 해당 없다.

- [ ] **⑤ 구형 오피스 파일(`.doc`, `.ppt`)** — 새 버전의 **내장** 문서 리더는 이 두 형식을 읽지 않는다(`.docx`, `.pptx`, HWP는 그대로). 문서 추출을 Tika 같은 외부 추출기로 하고 있으면 영향이 없다. 아래 값이 `tika` 등 외부 추출기면 넘어간다. 비어 있거나 기본값이면 구형 파일의 내용을 읽지 못하게 되므로 사용자에게 `.docx`/`.pptx`로 저장해 올리라고 안내한다.
  ```sql
  SELECT key, value FROM config WHERE key IN ('rag.content_extraction_engine', 'rag.tika_server_url');
  ```

- [ ] **⑥ 워크스페이스 도구·함수(Filter 포함)** — 새 버전은 진입 메서드가 `async def`여야 한다. 예전 방식(`def`)으로 쓴 것은 로드할 때 자동으로 바뀌고, 자동으로 못 바꾸는 것만 로드 오류에 메서드 이름이 나온다. **업무 연동 Filter가 리허설에서 정상 동작하는지 꼭 확인한다**(3장).

- [ ] **⑦ 바깥에서 API로 부르는 연동이 있으면** 아래 이름이 바뀌었는지 대조한다. 없으면 넘어간다.
  - 제목·태그·후속 질문 생성: `/api/v1/tasks/...` → `/api/v1/system_model/...`
  - 실행 중인 응답 목록·취소: `/api/tasks` → `/api/v1/runs`, `/api/v1/chats/{id}/runs`
  - 웹훅 이벤트 이름: `auth.login` → `auth.logged_in`, `chat.finished` → `chat.response_completed` 등(등록해 둔 구독은 자동으로 옮겨진다)
  - 자동화 생성·수정 API의 본문 형식(`data.action`, `data.triggers`)
  - 파일 목록 API(`content=false`)에서 처리 상태가 빠짐 → `/api/v1/files/{id}/process/status`

- [ ] **⑧ compose 환경변수 점검**
  - 새 기능 중 끌 것을 정해 **첫 기동 전에** 넣는다 → 7장. 사용자용 웹과 관리자용 웹 **양쪽 compose에 같은 값**을 넣는다(먼저 기동한 쪽의 값이 DB에 굳는다).
  - 문서 검색 관련 변수는 이름에서 `RAG_`가 빠졌고(`RAG_EMBEDDING_MODEL` → `EMBEDDING_MODEL` 등), `TASK_MODEL*`은 `SYSTEM_MODEL*`이 됐다. **옛 이름도 계속 읽으므로 고치지 않아도 된다.**
  - `PASSWORD_BLACKLIST`는 운영 compose의 현재 값을 그대로 둔다. 저장소의 compose에는 기관명 같은 금지어가 들어 있지 않으므로, 저장소 파일로 덮어쓰면 그 단어가 빠진다.
  - `WEBUI_SECRET_KEY`, `DATABASE_URL`, 벡터 DB 관련 값, 데이터 볼륨, `SSO_*`, `MAIL_API_*`, `PASSWORD_RESET_*`, `HR_SYNC_*`는 **그대로 둔다.**

## 2. 이미지 로드

운영 중에 미리 해 둘 수 있다(구 컨테이너에 영향 없음).

```bash
docker load -i ax-open-webui-0.14.0-fix1-linux-amd64     # 확장자가 없어도 docker 가 압축 형식을 알아서 인식한다
docker images | grep ax/open-webui
```
파일을 나눠서 반입했다면 먼저 합친다: `cat <분할 파일들> | docker load`
- [ ] `ax/open-webui:0.14.0-fix1`가 목록에 보인다.
- [ ] 비루트 계정, 문서 파싱 모듈, SSO 단위 테스트 확인
  ```bash
  docker run --rm --entrypoint sh ax/open-webui:0.14.0-fix1 -c 'id; python3 -c "import hwp5, nltk, msoffcrypto, chardet; print(\"deps ok\")"; cd /app/backend && python3 open_webui/test/test_sso_client.py 2>&1 | tail -1'
  # uid=1000(appusr) gid=1000(appgrp) ... / deps ok / OK
  ```

## 3. 리허설 (강력 권장)

운영 DB를 복제해 미리 돌려 보면 소요 시간과 실패 여부를 전환 전에 알 수 있다. 이번 전환은 되돌릴 수 없으므로 건너뛰지 않는 것이 좋다.

1. 운영 DB를 덤프해 별도 DB로 복원한다.
   ```bash
   pg_dump -Fc -f owui-rehearsal.dump <운영 DB명>
   createdb <복제 DB명> && pg_restore -d <복제 DB명> owui-rehearsal.dump
   ```
2. 운영과 같은 환경변수로 새 이미지를 **다른 컨테이너 이름·포트**로 띄우되 `DATABASE_URL`만 복제 DB로 바꾼다. 데이터 볼륨과 벡터 DB는 운영 것을 쓰지 말고 복사본을 쓰거나 생략한다. **`SSO_ENABLED`, `PASSWORD_RESET_ENABLED`, `HR_SYNC_*`는 빼고 띄운다**(리허설 컨테이너가 실제 메일을 보내거나 인사 API를 부르지 않게).
3. 소요 시간을 잰다.
   ```bash
   docker logs -t <리허설 컨테이너> 2>&1 | grep -E "Running upgrade" | sed -n '1p;$p'
   ```
4. 5장의 확인 항목을 리허설 환경에서 먼저 수행한다.

- [ ] 로그가 `-> c3e5a7b9d1f2`까지 도달했다.
- [ ] 소요 시간: ______ (개발 환경의 작은 DB에서는 기동까지 16초였다. 이번 마이그레이션은 채팅 본문을 옮기지 않으므로 0.13.5 전환 때보다 훨씬 짧다)
- [ ] 개발 단계에서 확인하지 못한 항목을 봤다: **업무 연동 Filter의 실제 동작**, 벡터 DB의 기존 컬렉션 검색, HWP 업로드(Tika), 사용 중인 워크스페이스 도구·함수의 로드, 인사 동기화의 실제 API 연동.

## 4. 전환

- [ ] **① 사용자 공지** — 작업 시간, 작업 후 새로고침·재로그인 필요, API 키 안내(1장 ④).
- [ ] **② 구 컨테이너 정지 — 사용자용 웹과 관리자용 웹 모두**
  ```bash
  docker compose stop <사용자용 서비스명> <관리자용 서비스명>
  ```
- [ ] **③ 백업 3종** (정지한 뒤에 받아야 마지막 대화까지 들어간다)
  ```bash
  pg_dump -Fc -f owui-$(date +%Y%m%d-%H%M).dump <운영 DB명>
  ```
  - 데이터 볼륨(`/app/backend/data`) 복사 또는 스냅샷
  - 벡터 DB 스냅샷
  - 현재 compose 파일과 이미지 태그(롤백용)
- [ ] **④ compose 수정** — 두 서비스의 `image:`를 `ax/open-webui:0.14.0-fix1`로 바꾸고, 1장 ⑧에서 정한 새 환경변수를 양쪽에 넣는다.
- [ ] **⑤ 한 대를 먼저 기동하고 로그를 따라간다** (두 대를 동시에 올리면 마이그레이션이 겹친다)
  ```bash
  docker compose up -d <사용자용 서비스명>
  docker logs -f <컨테이너> 2>&1 | grep -E "Running upgrade|Traceback|ERROR"
  ```
  정상 흐름 (10줄):
  ```
  Running upgrade 5e7a2c9d4b13 -> c4e1a7f9b2d3, Add folder_id to memory.
  Running upgrade c4e1a7f9b2d3 -> 68fed817af47, automation triggers and actions
  Running upgrade 68fed817af47 -> 7a0951ce0fe5, add automation expires_at
  Running upgrade 7a0951ce0fe5 -> 59d393357c0c, rename notification events
  Running upgrade 59d393357c0c -> 96798982c779, add team tables
  Running upgrade 96798982c779 -> b7e4c2a9d1f3, rename chat tasks to todos
  Running upgrade b7e4c2a9d1f3 -> d8f2a6c41e7b, add tasks
  Running upgrade d8f2a6c41e7b -> 8c91f49f5dfb, add calendar_event alert_at
  Running upgrade 8c91f49f5dfb -> 3b7e1c9a5f20, hash api keys
  Running upgrade 3b7e1c9a5f20, b2d4f6a8c0e1 -> c3e5a7b9d1f2, merge custom token_jti branch into the 0.14.0 chain
  ```
- [ ] **⑥ 상태 확인 뒤 나머지 한 대를 기동**
  ```bash
  curl -s http://localhost:<포트>/health      # {"status":true}
  docker compose up -d <관리자용 서비스명>
  ```

## 5. 확인

**DB**
```sql
SELECT version_num FROM alembic_version;                 -- c3e5a7b9d1f2 1행
SELECT to_regclass('public.team') IS NOT NULL, to_regclass('public.task') IS NOT NULL;   -- t | t
SELECT count(*) FROM information_schema.columns
WHERE table_name = 'auth' AND column_name IN ('token_jti', 'session_stamp', 'mfa');   -- 3
SELECT count(*) FROM api_key WHERE key LIKE 'sk-%';      -- 0 (모두 해시로 바뀜)
```
- [ ] 위 결과가 맞다.
- [ ] 1장 ③의 건수와 같다.
- [ ] 1장 ②의 설정값이 그대로다.

**기능 — 사용자용 웹**
- [ ] 로그인 / 로그아웃
- [ ] 기존 대화를 열었을 때 본문이 보인다
- [ ] 새 대화에 응답이 온다
- [ ] 파일 업로드(HWP 포함)와 지식 베이스 검색
- [ ] 이용 동의 모달(동의 기록이 없는 브라우저에서)
- [ ] 상단 바 오른쪽의 남은 시간(`59:59` 형태)과 `연장` 버튼. 설정을 열면 설정 화면 머리줄 오른쪽에 보인다
- [ ] 다른 브라우저에서 같은 계정으로 로그인하면 먼저 로그인한 쪽이 로그아웃된다
- [ ] 연장 버튼을 누른 뒤에도 응답이 끊기지 않고 끝까지 나온다(연장 직후 긴 질문 하나)
- [ ] 꺼 둔 기능(웹페이지 첨부, 개인정보 입력 등)이 화면에 보이지 않는다
- [ ] 관리자 계정으로 들어가도 일반 사용자와 같은 화면이다(설정에 관리 항목이 없다)
- [ ] 업무 연동 Filter: 질문 → 출처 칩·AI 고지 표시, 미등록 계정 차단
- [ ] (SSO를 켰다면) 포털에서 들어오면 메인 화면에 로그인된 채 도착한다. 로그에 `SSO login succeeded … ip_source=xff`이고 `ip=`가 내 PC 주소다
- [ ] (비밀번호 재설정을 켰다면) 로그인 화면의 "아이디·비밀번호를 잊으셨나요?" → 내 사원번호 입력 → 메일로 임시 비밀번호 수신 → 6자리 입력 → 화면에 내 아이디 표시 → 새 비밀번호로 변경 → 로그인
- [ ] (API 키를 쓰는 연동이 있다면) 기존 키로 호출이 된다

**기능 — 관리자용 웹**
- [ ] 관리자 계정으로 로그인하면 설정에 관리 항목(사용자, 연결, 모델 등)이 보인다
- [ ] 관리자 설정을 하나 바꾸고 재기동해도 값이 유지된다
- [ ] 관리 설정 화면에서도 머리줄 오른쪽에 남은 시간이 보인다
- [ ] 7장에서 끄기로 한 새 기능이 꺼져 있다(설정 > 기능 관리)

**마무리**
- [ ] 며칠간 로그의 `ERROR` 추이를 본다 → 8장
- [ ] 문제가 없으면 구 이미지와 리허설 환경을 정리한다. 백업은 보존 기간을 정해 남긴다.

## 6. 롤백

실패 원인은 로그의 첫 `Traceback` 바로 위 `Running upgrade A -> B` 줄로 어느 단계인지 확인한다.

| 상황 | 조치 |
|---|---|
| 컨테이너가 DB에 붙기 전에 죽음 | compose를 구 태그로 되돌려 재기동 |
| 마이그레이션 도중 실패 | 이번 마이그레이션은 전부 한 트랜잭션으로 실행되므로 PostgreSQL에서는 도중에 실패하면 그때까지의 변경이 모두 취소된다. `SELECT version_num FROM alembic_version;`이 여전히 `b2d4f6a8c0e1`인지 확인하고, 맞으면 구 이미지로 재기동하거나 원인을 고쳐 새 이미지를 다시 기동한다. 다른 값이면 **구 이미지로 재기동하지 말고** 백업을 복원한다 |
| 전환 성공 후 문제 발견 | 두 컨테이너 정지 → 백업 3종 복원 → 구 이미지 기동. 전환 이후 쌓인 대화는 사라진다 |

전환에 성공한 DB는 구 이미지로 되돌릴 수 없다(API 키가 해시로 바뀌었고, 구 버전은 새 리비전을 모른다).

## 7. 설정과 달라지는 동작

**설정은 DB가 환경변수보다 우선한다.** 관리자 설정 항목은 DB `config` 테이블에 행이 없을 때만 환경변수 값이 들어간다.
- 기존 항목(1장 ②)은 환경변수를 바꿔도 **바뀌지 않는다.** DB를 직접 고친다.
  ```sql
  UPDATE config SET value = 'false'::json, updated_at = EXTRACT(EPOCH FROM NOW())::bigint
  WHERE key = 'ui.enable_webpage_attachment';
  ```
- 새 버전에서 생긴 항목은 **첫 기동 때의 환경변수 값으로 굳는다.** 끄고 싶은 기능은 첫 기동 전에 compose에 넣는다. 놓쳤다면 관리자 화면(설정 > 기능 관리)이나 위와 같은 UPDATE로 바꾼다.

**0.14.0에서 새로 생긴 기능과 기본값**
| 환경변수 | 기본값 | 기능 | 폐쇄망에서의 권장 |
|---|---|---|---|
| `ENABLE_CALENDAR_PUBLISHING` | **켜짐** | 내 캘린더를 **링크만 알면 로그인 없이 읽을 수 있는 주소**로 공개 | 쓰지 않으면 `false` |
| `ENABLE_CALENDAR_SUBSCRIPTIONS` | **켜짐** | 바깥 iCal 주소 구독(서버가 주기적으로 그 주소를 읽는다) | 바깥 접속이 없으면 `false` |
| `ENABLE_CALENDAR_CALDAV` | **켜짐** | iCloud 등 CalDAV 계정과 양방향 동기화 | 바깥 접속이 없으면 `false` |
| `ENABLE_TEAMS` | 꺼짐 | 팀을 만들어 폴더·모델·지식을 팀 단위로 공유 | 필요하면 켠다 |
| `ENABLE_TASKS` | 꺼짐 | 폴더 작업 보드, 내 작업 | 필요하면 켠다 |
| `ENABLE_TOOL_SANDBOX` | 꺼짐 | 워크스페이스 도구를 분리된 프로세스에서 실행 | 그대로 |
| `ENABLE_PROGRAMMATIC_TOOL_CALLING` | 꺼짐 | 모델이 파이썬 코드로 도구 여러 개를 호출 | 그대로 |
| `TOOL_OUTPUT_MAX_CHARS` | `100000` | 도구 결과 한 건의 최대 길이. 넘으면 잘린다(`0`이면 제한 없음) | 그대로 |

캘린더 자체(`ENABLE_CALENDAR`)와 자동화(`ENABLE_AUTOMATIONS`)는 0.13.5에도 있던 기능이라 지금 DB에 들어 있는 값이 유지된다. 0.13.5 전환 때 정한 항목(`ENABLE_NOTIFICATIONS`, `ENABLE_AUTOMATION_WEBHOOKS`, `ENABLE_MFA` 등)도 그대로다.

기존 커스텀 환경변수(`JWT_EXPIRES_IN`, `DISABLE_ADMIN`, `CHAT_DELETE_*`, `ENABLE_PASSWORD_VALIDATION`, `PASSWORD_BLACKLIST`, `ENABLE_IMAGE_CAPTURE`, `ENABLE_WEBPAGE_ATTACHMENT`, `ENABLE_USER_PERSONAL_INFO`, `HR_SYNC_*`, `PASSWORD_RESET_*`, `MAIL_API_*`, `SMTP_*`, `SSO_*`)는 이름과 의미가 그대로다.

**비밀번호 재설정 (기본 꺼짐, 0.13.5-fix1 계열과 같다)**

로그인 화면의 "아이디·비밀번호를 잊으셨나요?"에서 **사원번호**를 입력하면 사내 메일로 6자리 임시 비밀번호를 보내고, 그것을 입력하면 로그인 아이디(이메일)를 보여 주면서 새 비밀번호를 정하게 하는 기능이다. 아이디만 잊은 사람은 아이디를 확인하고 비밀번호를 바꾸지 않은 채 돌아갈 수 있다. 사원번호에 맞는 계정이 없어도 화면 안내는 같다. 메일은 **사내 메일 API**로 보낸다(SMTP 서버가 있으면 SMTP도 쓸 수 있다). 켜려면 compose에 아래를 넣고 재기동한다. 이 값들은 DB에 저장되지 않으므로 compose를 고치고 재기동하면 바로 바뀐다.

```yaml
- 'PASSWORD_RESET_ENABLED=true'
- 'MAIL_API_URL=<메일 API 주소>'
# - 'MAIL_API_FORMAT=form'        # 파라미터를 싣는 방식: form(기본) | json | query
# - 'MAIL_API_FROM=<사원번호>'      # 보내는 사람. 비우면 받는 사람 본인 = 본인이 본인에게 보낸 메일
# - 'MAIL_API_SUCCESS_TEXT=<문자열>' # 응답 본문에 이 문자열이 있어야 성공으로 본다 (비우면 HTTP 2xx 면 성공)
# - 'PASSWORD_RESET_MAIL_NAME=<메일 이름>' # 화면 안내에 쓰는 메일 이름. 비우면 "사내 메일로 임시 비밀번호를 보냈습니다"
```

- **인사 동기화가 켜져 있어야 한다.** 메일 API는 받는 사람을 사원번호로 지정하므로, 계정 이메일로 직원 스냅샷(`emp.json`)에서 사원번호를 찾는다. 스냅샷은 인사 동기화(`HR_SYNC_*`)가 매일 만든다. 파일이 다른 곳에 있으면 `MAIL_API_EMP_FILE`로 경로를 준다.
  ```bash
  docker exec <컨테이너> sh -c 'ls -l ${HR_SYNC_DIR:-/app/backend/data/hr}/emp.json'
  ```
- 켜기 전에 컨테이너 안에서 한 통 보내 본다. 아무 출력 없이 끝나면 성공이고, 실패하면 원인이 예외로 찍힌다. **메일함에 실제로 들어왔는지, 한글이 깨지지 않았는지**까지 본다.
  ```bash
  docker exec <컨테이너> python3 -c "import asyncio; from open_webui.utils import mailer; asyncio.run(mailer.send_mail('<내 계정 이메일>', '발송 시험', '본문 한글'))"
  docker logs --since 1m <컨테이너> 2>&1 | grep "Mail API"     # 보낸 사원번호(from/to)와 메일 API 가 돌려준 응답 앞부분이 찍힌다
  ```
  - 출력 없이 끝났는데 메일이 안 오면: 로그의 `Mail API accepted … body=…`에 찍힌 응답을 본다. 응답이 "200인데 본문에 실패"를 담는 형식이면 성공 때만 나오는 문자열을 `MAIL_API_SUCCESS_TEXT`에 넣어 실패를 잡아내게 한다.
  - `HTTP 4xx/5xx`나 파라미터 오류가 나오면 `MAIL_API_FORMAT`을 `json` 또는 `query`로 바꿔 본다(파라미터 이름은 `from` / `to` / `subject` / `body` 고정, 인코딩은 UTF-8).
  - `사원번호를 찾지 못했다`가 나오면 그 계정의 이메일이 인사 정보의 이메일과 다르거나 스냅샷에 아직 없는 것이다.
  - `다른 주소로 넘겼다 (HTTP 3xx, Location=…)`가 나오면 `MAIL_API_URL`을 로그에 찍힌 주소로 바꾼다(리다이렉트는 따라가지 않는다 — 따라가면 요청이 두 번 나간다).
- `MAIL_API_URL`이 없으면 `PASSWORD_RESET_ENABLED=true`여도 꺼진다(로그인 화면에 링크가 안 보인다).
- 대상은 이메일·비밀번호로 로그인하는 계정 중 **직원 스냅샷에 이메일이 있는 사람**이다. LDAP·OAuth 계정은 제외된다. 관리자 계정도 포함되며 `PASSWORD_RESET_ALLOW_ADMIN=false`로 뺄 수 있다.
- 코드는 10분간 유효하고(화면에 남은 시간이 표시된다) 5회 틀리면 폐기된다. 같은 주소는 15분에 3번까지 요청할 수 있고, 변경에 성공하면 이 횟수는 처음으로 돌아간다. 비밀번호가 바뀌면 그 계정의 기존 로그인은 모두 끊긴다.
- 화면은 계정이 있든 없든, 메일이 나갔든 실패했든 **같은 안내**를 보여 준다. "메일이 안 온다"는 문의는 로그로 확인한다 → 8장.
- 컨테이너를 재기동하면 발급돼 있던 코드는 사라진다(사용자가 다시 요청하면 된다).
- SMTP 서버를 쓸 수 있는 환경이면 `MAIL_API_URL` 대신 `SMTP_HOST` / `SMTP_PORT` / `SMTP_SECURITY` / `SMTP_FROM`(또는 `SMTP_FROM_SELF=true`)을 넣는다. 이때는 계정 이메일 주소로 바로 보내므로 직원 스냅샷이 필요 없다. 둘 다 넣으면 메일 API를 쓴다. 항목은 `backend/open_webui/utils/mailer.py` 상단 참조.

**사내 SSO 자동 로그인 (기본 꺼짐, 0.13.5-fix1.3 과 같다)**

사내 포털이 사용자를 `/login?empno=<사번>&k=<값>`으로 보내면, 서버가 SSO 서버에 확인한 뒤 그 사번의 계정으로 로그인시켜 메인 화면으로 보낸다. 켜려면 compose에 아래를 넣고 재기동한다.

```yaml
- 'SSO_ENABLED=true'
- 'SSO_URL=<SSO 호출 주소>'        # scheme://host:port/경로 까지. 쿼리스트링은 빼고 넣는다
- 'SSO_TIMEOUT=10'
- 'MAIL_API_EMP_FILE=<직원 스냅샷 경로>'   # 사번으로 계정을 찾는 데 쓴다 (비밀번호 찾기와 같은 파일)
```

- **`SSO_ENABLED=true`인데 `SSO_URL`이 비어 있으면 컨테이너가 기동하지 않는다.** 로그 마지막에 `SSO_ENABLED=true 이지만 SSO_URL 이 비어 있다`가 찍힌다. 꺼 두면(`false` 또는 미설정) `/login` 주소 자체가 없다.
- **사용자 PC의 IP가 SSO 서버로 가야 한다.** 앞단에 nginx 같은 프록시가 있으면 `X-Forwarded-For`를 넘겨야 한다. 사용자와 맞닿은 프록시에서는 사용자가 보낸 헤더를 믿지 않도록 **덮어쓴다.**
  ```nginx
  location / {
      proxy_set_header Host              $host;
      proxy_set_header X-Forwarded-For   $remote_addr;   # 이어 붙이지($proxy_add_x_forwarded_for) 말고 덮어쓴다
      proxy_set_header X-Forwarded-Proto $scheme;
      proxy_pass http://<앱 주소>;
  }
  ```
  프록시가 두 단 이상이면 맨 바깥에서만 덮어쓰고 안쪽은 그대로 넘긴다. 헤더가 안 넘어오면 프록시의 주소가 SSO 서버로 가서 거절된다 — 로그의 `ip_source=remote`가 그 표시다.
- **앞단 프록시의 접근 로그에는 `k`가 그대로 남는다.** 앱의 로그에서는 `k=***`로 가리지만 프록시는 따로 설정해야 한다(예: `/login`만 쿼리스트링을 빼고 기록).
- 계정이 없는 사번은 로그인되지 않는다(자동으로 만들지 않는다). 사번은 직원 스냅샷에서 이메일로 바꾼 뒤 그 이메일의 계정을 찾는다. SSO 확인은 통과했는데 계정이 없으면 로그인 화면으로 가고 "등록된 계정이 없습니다. 회원가입 후 이용해 주세요."가 뜬다 — 그 화면의 "가입" 링크로 가입하면 된다. 이 링크는 관리자 설정(인증)의 "신규 가입"이 켜져 있을 때만 보인다.
- 그 밖의 실패는 로그인 화면으로 가고 "SSO 인증에 실패했습니다."가 뜬다. 이메일·비밀번호 로그인은 그대로 쓸 수 있다. 원인은 로그로 본다 → 8장.
- 사용자당 세션 1개 정책이 그대로 적용된다. SSO로 다시 들어오면 그 계정의 다른 브라우저 로그인은 끊긴다.
- 켠 뒤 확인:
  ```bash
  curl -s -o /dev/null -w '%{http_code}\n' 'http://localhost:<포트>/login'          # 400 이면 등록된 것 (꺼져 있으면 200 = 화면)
  docker exec <컨테이너> python3 /app/backend/open_webui/test/test_sso_client.py 2>&1 | tail -3   # 암호화·판정 단위 테스트
  docker logs --since 5m <컨테이너> 2>&1 | grep "SSO login"
  ```

**전환 후 달라지는 동작**
- **설정 화면**: 설정이 화면 전체를 덮는 창으로 열리고, 관리 설정(`/admin`)도 같은 창의 항목으로 들어갔다. 주소가 `/settings/…`, `/settings/admin/…` 형태가 되어 특정 설정 화면을 주소로 바로 열 수 있다.
- **남은 시간 표시**: 큰 화면에서는 오른쪽 위 탭 줄 끝, 모바일에서는 상단 바, 설정 화면에서는 머리줄 오른쪽에 나온다. 만료 1분 전 경고 창은 설정 화면이 열려 있어도 그 위에 뜬다.
- **새 채팅 화면의 활동 목록**: 추천 질문이 없는 모델이면 새 채팅 화면에 최근 활동(답변, 자동화 실행 등)이 나온다.
- **API 키**: 발급할 때 한 번만 전체 값을 보여 준다. 이후에는 끝 4자리만 보인다. 기존 키는 계속 동작한다.
- **구형 오피스 파일**: 내장 리더는 `.doc`, `.ppt`를 읽지 않는다(1장 ⑤). EPUB, ODT, Outlook `.msg`는 새로 읽는다.
- **워크스페이스 도구·함수**: 진입 메서드가 `async def`여야 한다(1장 ⑥).
- **도구 결과 길이 제한**: 도구가 돌려준 결과가 100,000자를 넘으면 잘린다. 긴 문서를 통째로 돌려주는 도구가 있으면 `TOOL_OUTPUT_MAX_CHARS`를 조정한다.
- **내장 도구 이름**: 모델에 넘기는 내장 도구 일부가 합쳐지고 이름이 바뀌었다(예: `create_automation`·`update_automation` → `manage_automation`, `write_note` → `manage_note`). 도구 이름으로 동작을 가르는 Filter나 연동이 있으면 확인한다.
- **날짜 정렬**: 목록에서 날짜 열을 누르면 최신 항목이 먼저 나온다.
- **Her 테마 삭제**: 이 테마를 쓰던 브라우저는 시스템 설정을 따르게 된다.
- **로그 양**: 로그인·검색 같은 일상 동작의 로그가 기본 수준에서 줄었다. 8장의 검색어(오류 원문, SSO, 비밀번호 재설정)는 그대로 나온다. 더 자세히 보려면 `GLOBAL_LOG_LEVEL=DEBUG`.
- **로그인 시도 제한**: 같은 이메일로 로그인 시도가 3분에 15번을 넘으면 그 이메일의 로그인이 잠시 막힌다(429). 0.14.0부터는 그 계정으로 비밀번호 로그인에 성공한 적이 있는 브라우저를 따로 세므로, 다른 곳에서 틀린 비밀번호를 반복해도 본인 브라우저는 막히지 않는다.
- **첨부 문서**, **업무 연동 Filter**의 동작은 0.13.5-fix1 계열과 같다(첨부 본문은 모델이 파일 조회 도구로 읽는다. 모델 고급 매개변수 `function_calling`을 `legacy`로 두면 본문이 입력에 들어간다).
- **`DISABLE_ADMIN=true`인 서버(사용자용 웹)**: 관리자 계정으로 들어와도 일반 사용자와 같은 화면·같은 권한이다. 관리 작업은 `DISABLE_ADMIN=false`인 관리자용 웹에서 한다.
- **데스크톱 앱 로그인과 "내 PC 연결"(Tether)**: 막혀 있다(의도된 차단). 사용자당 세션 1개 정책을 우회하는 별도 로그인 채널이라 발급 주소(`/api/v1/auths/sessions`)가 403을 돌려준다.
- **다른 곳에서 다시 로그인하면** 이전 브라우저는 화면 요청뿐 아니라 실시간 연결(웹소켓)도 30초 안에 끊긴다.
- **`ENABLE_MFA`를 켤 경우**: 로그인·로그아웃·세션 연장 요청에 IP당 15분 100회 제한이 걸린다. 사용자들이 프록시 한 대 뒤에 있어 서버에 같은 IP로 보이면 함께 막히므로, 프록시의 클라이언트 IP 전달 설정을 먼저 확인한다.

## 8. 로그 보는 법

화면에는 오류 원문 대신 고정 문구만 보인다. 원인은 서버 로그에서 찾는다.

| 찾을 것 | 검색어 |
|---|---|
| 모델 서버가 돌려준 오류 원문 | `Upstream`, `OpenAI Error`, `Ollama Error`, `Anthropic Messages Error`, `Anthropic count_tokens Error`, `Provider returned HTTP` |
| 응답 도중 발생한 오류 | `Provider returned error` |
| 모델 서버 연결 실패 | `Server disconnected`, `Client error`, 스택 트레이스 |
| 문서 추출 실패 | `Error calling Tika`, `Failed to connect to Tika` |
| 대화 자동 삭제 | `Deleted N old chats`, `Failed to delete chats` |
| 인사 동기화 | `HR sync` |
| SSO 로그인 | `SSO login` — `succeeded: empno=… ip=… ip_source=xff` / `failed: <원인>`. 원인: `sso rejected (False)` = SSO 서버가 거절(사번·k·PC IP 조합이 맞지 않음. `msg=`에 상대 서버 안내), `unexpected decrypt result` = 응답이 풀리지 않음(날짜 키·암호화 불일치), `not a cipher` = 평문 응답, `bad response` = XML 아님, `http status N` = SSO 서버가 오류로 응답(404면 `SSO_URL`의 경로가 틀린 것 — 호출 주소 전체를 `?` 앞까지 넣었는지 확인), `request failed: ReadTimeout/ConnectionError` = 연결 문제, `no email mapped to this employee number` = 스냅샷에 사번 없음, `no account for the mapped email` = 계정 없음(이 둘은 화면에 "등록된 계정이 없습니다" 안내), `employee snapshot unavailable` = 스냅샷 파일 문제, `client ip unavailable` = PC IP를 알 수 없음. `ip_source=remote`면 프록시가 `X-Forwarded-For`를 넘기지 않은 것 |
| 비밀번호 재설정 | `Password reset` (`mail failed … cause=` = 발송 실패와 원인, `unknown or ineligible … id=` = 없는 사원번호·계정 없음·대상 아님, `wrong code`, `completed`), `Mail API` (`request: from=… to=…` = 어느 사원번호로 보냈는지, `accepted … body=` = 메일 API 응답, 직원 스냅샷 읽기) |

```bash
docker logs --since 1h <컨테이너> 2>&1 | grep -E "Upstream|OpenAI Error|Ollama Error|Anthropic .* Error|Provider returned"
```
- `Error processing chat payload: An error occurred. Please contact the administrator.` 줄은 **원문이 아니다.** 사용자에게 나간 고정 문구가 다시 찍힌 것이므로 같은 시각의 바로 위 줄들을 본다.
- DB의 대화 기록에도 고정 문구가 저장된다. 원인 추적은 대화 시각으로 서버 로그를 맞춰 본다.
- 음성 합성(TTS) 오류는 상태 코드와 주소만 남고 모델 서버의 오류 본문은 로그에 남지 않는다.
