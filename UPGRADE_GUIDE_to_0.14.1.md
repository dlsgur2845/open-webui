# Open WebUI 0.14.1-fix1 폐쇄망 운영 적용 가이드

폐쇄망 운영 서버를 `0.14.0-fix1`에서 `0.14.1-fix1`로 올리는 절차다. 이미지 빌드와 반입 준비는 다루지 않는다 — 이미지 파일이 서버에 들어와 있는 상태에서 시작한다.

> 이번에 달라지는 것 (자세한 내용은 7장)
> - 업스트림 0.14.1 로 올라간다. **보안 수정이 포함돼 있다**(업스트림이 내용은 CVE 발급 뒤 공개한다고 밝혔다).
> - **채팅 중 가끔 뜨던 `Model not found`의 원인으로 보이는 버그가 고쳐진다.** 0.14.0은 동시 요청이 몰리면 DB 연결을 서로 기다리다 30초 뒤 실패하고, 그 실패가 화면에 `Model not found`로 나온다(같은 이미지에 동시 채팅 40건을 보내 재현했고, 운영 로그와 같은 줄이 찍혔다. 운영 로그에서 `QueuePool limit`이 함께 찍혔는지는 확인하지 못했다). 0.14.0에서 임시로 넣은 `DATABASE_ENABLE_SESSION_SHARING=true`는 이번에 뺀다(1장 ⑦).
> - 새 기능(캔버스, 아티팩트 저장, 라이브러리, 홈 위젯, 계정 보관 등)이 들어오고 **일부는 기본으로 켜진다.** 폐쇄망에서 끌 것을 첫 기동 전에 정한다(7장).
> - 사내 커스텀(단일 세션, SSO, 비밀번호 재설정, `DISABLE_ADMIN`, 대화 자동 삭제, 인사 동기화, 오류 문구 은닉, 로그아웃 타이머 등)은 환경변수가 그대로다. **아래 다섯 가지는 이번에 빈틈을 메우면서 동작이 달라진다**(7장 "커스텀 보강").
>   - 응답 도중에 모델 서버가 낸 오류도 화면에 고정 문구로 나온다(전에는 토스트에 원문이 떴다).
>   - 파일 처리(문서 추출·임베딩)가 실패하면 고정 문구가 나온다(전에는 원인 문자열이 떴다).
>   - "웹페이지 첨부"와 "화면 캡처"를 꺼 둔 서버에서는 지금까지 남아 있던 다른 입구도 막힌다.
>   - 이용 동의 창이 설정·관리 화면에서도 맨 위에 뜬다.
>   - 사용자용 웹에서는 관리자 계정이 채팅 중의 도구 실행과 실시간 연결에서도 일반 사용자로 다뤄진다.

**전제**
- 현재 `0.14.0-fix1`로 운영 중이다(`alembic_version = c3e5a7b9d1f2`).
- 구성: PostgreSQL(메인 DB) + 벡터 DB + 데이터 볼륨(`/app/backend/data`). 사용자용 웹(`DISABLE_ADMIN=true`)과 관리자용 웹이 **같은 DB**를 본다.
- 컨테이너는 기동할 때 DB 마이그레이션을 스스로 실행한다. 수동 명령은 없다.
- 전환 중 서버에서 인터넷 접속이 필요한 단계는 없다.

> **되돌릴 수 없는 전환이다.** 새 버전은 `auth` 테이블의 `active` 열을 지우고(계정 비활성 표시가 `user.archived_at`으로 옮겨진다) `pinned_note` 테이블을 `resource_pin`으로 바꾼다. 전환에 성공한 DB에 구 이미지를 다시 물리면 로그인부터 실패한다. 내려가는 방법은 **백업 복원**뿐이다.
>
> **두 웹을 같이 올린다.** DB 구조가 바뀌므로 사용자용 웹과 관리자용 웹을 한 번에 전환한다. 한쪽만 새 버전이면 구 버전 쪽이 오류를 낸다.

`0.13.5-fix1.x`나 `0.10.2-fix1.x`에서 바로 올리는 경로는 확인하지 않았다. 마이그레이션은 이어서 적용되도록 돼 있지만, 그 경우에는 `UPGRADE_GUIDE_to_0.14.0.md`(와 그 문서가 가리키는 `UPGRADE_GUIDE_to_0.13.5.md`)의 사전 조사를 함께 보고 **반드시 리허설부터** 한다.

## 반입물
- 이미지 파일: `ax-open-webui-0.14.1-fix1-linux-amd64` (확장자 없음. 내용은 gzip으로 압축한 `docker save` 결과)
  - 플랫폼 `linux/amd64`, 이미지 이름 `ax/open-webui:0.14.1-fix1`
  - 빌드 기준 커밋 `c8cd75792` — 로드 후 `docker run --rm --entrypoint sh ax/open-webui:0.14.1-fix1 -c 'echo $WEBUI_BUILD_HASH'`로 확인할 수 있다
  - 반입 후 손상 여부 확인: `sha256sum ax-open-webui-0.14.1-fix1-linux-amd64`
    → `37a0e6a7389ca29843c7d6ff144f49483d69c235bf549de5bc0eeb1374bed976`
  - 크기 1,620,335,629바이트. 0.14.0-fix1보다 크다(업스트림이 기동 시간을 줄이려고 파이썬 바이트코드를 미리 넣는다).
  - 분할 압축본으로 반입한 경우: `ax-open-webui-0.14.1-fix1.zipx`(720,336,113바이트)와 `ax-open-webui-0.14.1-fix1.zx01`(899,999,744바이트). 분할 zip 이고 압축은 하지 않았다(저장만). 두 파일을 같은 폴더에 두고 분할 zip 을 지원하는 프로그램으로 풀거나, 확장자를 `.zip` / `.z01` 로 되돌린 뒤 `zip -s 0 ax-open-webui-0.14.1-fix1.zip --out joined.zip && unzip joined.zip` 으로 푼다. 풀어서 나온 `ax-open-webui-0.14.1-fix1-linux-amd64` 의 sha256 이 위 값과 같아야 한다.
- 운영 스크립트 3종: `scripts/cleanup_chats.sh`, `chat_audit_report.sh`, `daily_active_users.sh` (0.14.0-fix1과 내용이 같다. 이미 쓰고 있으면 교체하지 않아도 된다)
- (부하 테스트를 할 때만) `scripts/load_test.py` — 이미지에 들어 있지 않다. 파일 하나이고 파이썬 표준 라이브러리만 쓴다 → 9장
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
  | `c3e5a7b9d1f2` 1행 | 정상. 진행 |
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
  UNION ALL SELECT 'automation', count(*) FROM automation
  UNION ALL SELECT 'pinned_note', count(*) FROM pinned_note;
  SELECT pg_size_pretty(pg_database_size(current_database()));
  ```

- [ ] **④ 비활성 계정 — 반드시 확인한다.** 새 버전은 `auth.active`가 **`true`가 아닌 계정을 전부 "보관"(로그인 차단) 상태로 옮긴다.** 값이 비어 있는(NULL) 계정도 포함된다.
  ```sql
  SELECT u.email, u.name, u.role, a.active
  FROM auth a JOIN "user" u ON u.id = a.id
  WHERE a.active IS NOT TRUE
  ORDER BY u.email;
  ```
  | 결과 | 조치 |
  |---|---|
  | 0행 | 해당 없음. 진행 |
  | 의도적으로 막아 둔 계정만 나옴 | 그대로 진행. 전환 뒤 "보관된 사용자"로 보인다 |
  | 쓰고 있는 계정이 나옴(특히 `active`가 비어 있는 계정) | 전환 전에 살린다: `UPDATE auth SET active = true WHERE id = '<id>';` — 놓쳤다면 전환 뒤 관리자용 웹의 사용자 관리에서 "사용자 보관 해제" |

- [ ] **⑤ 공유 폴더의 폴더 메모리** — 새 버전은 폴더에 저장한 메모리를 **그 폴더를 볼 수 있는 모든 사람의 대화에 쓰고, 누가 넣었는지도 보여 준다.** 지금까지는 넣은 사람만 봤다. 아래가 0이면 해당 없다. 0이 아니면 공유 폴더를 쓰는 사람들에게 "남이 보면 안 되는 폴더 메모리는 전환 전에 지우라"고 알린다.
  ```sql
  SELECT count(*) FROM memory WHERE folder_id IS NOT NULL;
  ```

- [ ] **⑥ 바깥에서 API로 부르는 연동이 있으면** 아래가 바뀌었는지 대조한다. 없으면 넘어간다.
  - 폴더 목록: `/api/v1/folders/shared` → `/api/v1/folders/`(내 폴더와 공유 폴더가 함께 온다. `permission` 대신 `write_access`)
  - 파이썬 코드 정리 API `/api/v1/utils/code/format` 삭제(브라우저에서 처리)
  - 내장 도구 이름: `create_tool` → `manage_tool`(`method: "create"`), `view_note` → `manage_note`(`method: "view"`), `manage_automation`의 `folder_id` → `folder`, `generate_video`의 `image_url` → `image_urls`(목록)
  - 머신 연동 헤더: `X-Terminal-…` → `X-Machine-…`
  - OpenAI 호환 Responses·임베딩 API: 모르는 모델 ID를 보내면 오류를 돌려준다(전에는 첫 번째 연결로 보냈다)
  - 도구 이름으로 동작을 가르는 Filter가 있으면 위 이름 변경을 확인한다

- [ ] **⑦ compose 환경변수 점검** — 사용자용 웹과 관리자용 웹 **양쪽**에 같이 적용한다.
  - **`DATABASE_ENABLE_SESSION_SHARING`을 넣어 뒀다면 지운다.** 0.14.0의 연결 대기 문제를 피하려던 임시 조치이고, 0.14.1은 이 값 없이도 같은 문제가 생기지 않는다(동시 채팅 100건으로 확인). 같은 이유로 `DATABASE_POOL_SIZE` / `DATABASE_POOL_MAX_OVERFLOW`를 늘려 뒀다면 그대로 둬도 되지만, 두 웹의 합이 PostgreSQL `max_connections`를 넘지 않는지 본다.
  - 새 기능 중 끌 것을 정해 **첫 기동 전에** 넣는다 → 7장. 먼저 기동한 쪽의 값이 DB에 굳는다.
  - `ENABLE_ORJSON`을 넣어 뒀다면 이제 무시된다(JSON 처리기가 바뀌었다. 같은 목적이면 `ENABLE_JITER=false`).
  - `PASSWORD_BLACKLIST`는 운영 compose의 현재 값을 그대로 둔다. 저장소의 compose에는 기관명 같은 금지어가 들어 있지 않으므로, 저장소 파일로 덮어쓰면 그 단어가 빠진다.
  - `WEBUI_SECRET_KEY`, `DATABASE_URL`, 벡터 DB 관련 값, 데이터 볼륨, `SSO_*`, `MAIL_API_*`, `PASSWORD_RESET_*`, `HR_SYNC_*`는 **그대로 둔다.**

## 2. 이미지 로드

운영 중에 미리 해 둘 수 있다(구 컨테이너에 영향 없음).

```bash
docker load -i ax-open-webui-0.14.1-fix1-linux-amd64     # 확장자가 없어도 docker 가 압축 형식을 알아서 인식한다
docker images | grep ax/open-webui
```
분할 압축본(`.zipx` + `.zx01`)으로 반입했다면 먼저 풀어서 위 파일을 얻는다("반입물" 참조).
- [ ] `ax/open-webui:0.14.1-fix1`가 목록에 보인다.
- [ ] 비루트 계정, 문서 파싱 모듈, SSO 단위 테스트 확인
  ```bash
  docker run --rm --entrypoint sh ax/open-webui:0.14.1-fix1 -c 'id; python3 -c "import hwp5, nltk, msoffcrypto, chardet; print(\"deps ok\")"; cd /app/backend && python3 open_webui/test/test_sso_client.py 2>&1 | tail -1'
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

- [ ] 로그가 `-> d4f6b8c0e2a3`까지 도달했다.
- [ ] 소요 시간: ______ (개발 환경의 작은 DB에서는 마이그레이션 구간이 1초 미만이었다. 새 테이블을 만들고 계정 표시를 옮길 뿐 대화 본문은 건드리지 않는다)
- [ ] 1장 ④에서 본 계정만 보관 상태가 됐다: `SELECT email FROM "user" WHERE archived_at IS NOT NULL;`
- [ ] 개발 단계에서 확인하지 못한 항목을 봤다: **업무 연동 Filter의 실제 동작**, 벡터 DB의 기존 컬렉션 검색, HWP 업로드(Tika), 사용 중인 워크스페이스 도구·함수의 로드, 인사 동기화의 실제 API 연동.

## 4. 전환

- [ ] **① 사용자 공지** — 작업 시간, 작업 후 새로고침·재로그인 필요, 폴더 메모리 안내(1장 ⑤, 해당할 때만).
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
- [ ] **④ compose 수정** — 두 서비스의 `image:`를 `ax/open-webui:0.14.1-fix1`로 바꾸고, 1장 ⑦에서 정한 것(지울 값, 새 환경변수)을 양쪽에 반영한다.
- [ ] **⑤ 한 대를 먼저 기동하고 로그를 따라간다** (두 대를 동시에 올리면 마이그레이션이 겹친다)
  ```bash
  docker compose up -d <사용자용 서비스명>
  docker logs -f <컨테이너> 2>&1 | grep -E "Running upgrade|Traceback|ERROR"
  ```
  정상 흐름 (6줄):
  ```
  Running upgrade 3b7e1c9a5f20 -> b475faffe76a, archive users
  Running upgrade b475faffe76a -> 99c4f364b9c2, add note link and note history
  Running upgrade 99c4f364b9c2 -> c4a9e2f71b36, add canvas
  Running upgrade c4a9e2f71b36 -> e3b7a1c95d24, add artifact tables
  Running upgrade e3b7a1c95d24 -> 7d2f4b9c1e60, add resource_pin table
  Running upgrade 7d2f4b9c1e60, c3e5a7b9d1f2 -> d4f6b8c0e2a3, merge custom token_jti branch into the 0.14.1 chain
  ```
- [ ] **⑥ 상태 확인 뒤 나머지 한 대를 기동**
  ```bash
  curl -s http://localhost:<포트>/health      # {"status":true}
  docker compose up -d <관리자용 서비스명>
  ```

## 5. 확인

**DB**
```sql
SELECT version_num FROM alembic_version;                 -- d4f6b8c0e2a3 1행
SELECT to_regclass('public.canvas') IS NOT NULL, to_regclass('public.artifact') IS NOT NULL,
       to_regclass('public.resource_pin') IS NOT NULL, to_regclass('public.pinned_note') IS NULL;   -- t | t | t | t
SELECT count(*) FROM information_schema.columns
WHERE table_name = 'auth' AND column_name IN ('token_jti', 'session_stamp', 'mfa');   -- 3
SELECT count(*) FROM information_schema.columns
WHERE table_name = 'auth' AND column_name = 'active';    -- 0 (삭제됨)
SELECT email FROM "user" WHERE archived_at IS NOT NULL;  -- 1장 ④에서 본 계정만
SELECT count(*) FROM resource_pin WHERE resource_type = 'note';   -- 1장 ③의 pinned_note 건수와 같다
```
- [ ] 위 결과가 맞다.
- [ ] 1장 ③의 건수와 같다(`pinned_note`는 위 마지막 줄로 대조).
- [ ] 1장 ②의 설정값이 그대로다.

**기능 — 사용자용 웹**
- [ ] 로그인 / 로그아웃
- [ ] 기존 대화를 열었을 때 본문이 보인다
- [ ] 새 대화에 응답이 온다
- [ ] 파일 업로드(HWP 포함)와 지식 베이스 검색
- [ ] 이용 동의 모달(동의 기록이 없는 브라우저에서)
- [ ] 상단 바 오른쪽의 남은 시간(`59:59` 형태)과 `연장` 버튼. 설정을 열면 설정 화면 머리줄 오른쪽에, 사이드바의 라이브러리를 열어도 같은 자리에 보인다
- [ ] 다른 브라우저에서 같은 계정으로 로그인하면 먼저 로그인한 쪽이 로그아웃된다
- [ ] 연장 버튼을 누른 뒤에도 응답이 끊기지 않고 끝까지 나온다(연장 직후 긴 질문 하나)
- [ ] 꺼 둔 기능(웹페이지 첨부, 개인정보 입력, 7장에서 끄기로 한 새 기능)이 화면에 보이지 않는다
- [ ] (웹페이지 첨부를 꺼 뒀다면) 입력창에 `#https://example.com` 을 쳐도 첨부 항목이 나오지 않는다
- [ ] 동의 기록이 없는 브라우저(시크릿 창)로 로그인한 뒤 설정을 열어도 이용 동의 창이 맨 위에 보인다
- [ ] 관리자 계정으로 들어가도 일반 사용자와 같은 화면이다(설정에 관리 항목이 없다)
- [ ] 업무 연동 Filter: 질문 → 출처 칩·AI 고지 표시, 미등록 계정 차단
- [ ] (SSO를 켰다면) 포털에서 들어오면 메인 화면에 로그인된 채 도착한다. 로그에 `SSO login succeeded … ip_source=xff`이고 `ip=`가 내 PC 주소다
- [ ] (비밀번호 재설정을 켰다면) 로그인 화면의 "아이디·비밀번호를 잊으셨나요?" → 내 사원번호 입력 → 메일로 임시 비밀번호 수신 → 6자리 입력 → 화면에 내 아이디 표시 → 새 비밀번호로 변경 → 로그인
- [ ] (API 키를 쓰는 연동이 있다면) 기존 키로 호출이 된다
- [ ] **사용자가 몰리는 시간대에** 채팅에 `Model not found`가 뜨지 않고, 로그에 `QueuePool limit`·`Error processing chat metadata`가 없다 → 8장

**기능 — 관리자용 웹**
- [ ] 관리자 계정으로 로그인하면 설정에 관리 항목(사용자, 연결, 모델 등)이 보인다
- [ ] 동의 기록이 없는 브라우저(시크릿 창)로 로그인하면 관리 설정 화면 위에 이용 동의 창이 뜬다(전에는 설정 창에 가려졌다)
- [ ] 사용자 관리에서 1장 ④의 계정이 "보관됨"으로 보인다(필터에서 보관된 사용자 선택)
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
| 마이그레이션 도중 실패 | 이번 마이그레이션은 전부 한 트랜잭션으로 실행되므로 PostgreSQL에서는 도중에 실패하면 그때까지의 변경이 모두 취소된다. `SELECT version_num FROM alembic_version;`이 여전히 `c3e5a7b9d1f2`인지 확인하고, 맞으면 구 이미지로 재기동하거나 원인을 고쳐 새 이미지를 다시 기동한다. 다른 값이면 **구 이미지로 재기동하지 말고** 백업을 복원한다 |
| 전환 성공 후 문제 발견 | 두 컨테이너 정지 → 백업 3종 복원 → 구 이미지 기동(1장 ⑦에서 지운 `DATABASE_ENABLE_SESSION_SHARING=true`도 되살린다). 전환 이후 쌓인 대화는 사라진다 |

전환에 성공한 DB는 구 이미지로 되돌릴 수 없다(`auth.active` 열이 없어 구 버전은 로그인부터 실패하고, 새 리비전도 모른다).

## 7. 설정과 달라지는 동작

**설정은 DB가 환경변수보다 우선한다.** 관리자 설정 항목은 DB `config` 테이블에 행이 없을 때만 환경변수 값이 들어간다.
- 기존 항목(1장 ②)은 환경변수를 바꿔도 **바뀌지 않는다.** DB를 직접 고친다.
  ```sql
  UPDATE config SET value = 'false'::json, updated_at = EXTRACT(EPOCH FROM NOW())::bigint
  WHERE key = 'ui.enable_webpage_attachment';
  ```
- 새 버전에서 생긴 항목은 **첫 기동 때의 환경변수 값으로 굳는다.** 끄고 싶은 기능은 첫 기동 전에 compose에 넣는다. 놓쳤다면 관리자 화면(설정 > 기능 관리)이나 위와 같은 UPDATE로 바꾼다(키: `canvas.enable`, `artifacts.enable`, `tether.enable`).

**0.14.1에서 새로 생긴 기능과 기본값**
| 환경변수 | 기본값 | 기능 | 폐쇄망에서의 권장 |
|---|---|---|---|
| `ENABLE_CANVAS` | **켜짐** | 캔버스 — 도형·화살표·메모로 그리는 공유 보드. 사이드바 라이브러리에 나온다 | 쓰지 않으면 `false` |
| `ENABLE_ARTIFACTS` | **켜짐** | 아티팩트 — 대화에서 만든 페이지를 저장해 두고 다시 연다 | 쓰지 않으면 `false`. 아래 "아티팩트 보기 주소" 참고 |
| `ENABLE_TETHER` | **켜짐** | 내 PC를 머신으로 연결 | **`false`.** 이 포크에서는 데스크톱 앱 로그인이 막혀 있어 켜 둬도 쓸 수 없고 메뉴만 보인다 |
| `ENABLE_RUNTIMES` | `OFFLINE_MODE=true`가 아니면 **켜짐** | 관리자 설정 > 연결에서 Ollama·llama.cpp를 서버에 설치(인터넷에서 내려받는다) | **`false`.** 이 값은 DB에 저장되지 않으므로 compose를 고치고 재기동하면 바로 바뀐다 |
| `USER_PERMISSIONS_CANVAS_ALLOW_SHARING` 등 공유 권한 4종 | 꺼짐 | 캔버스·아티팩트를 다른 사람과 공유 / 링크로 공개 | 그대로 |
| `SAML_IDP_METADATA_URL` 등 `SAML_*` | 없음 | SAML 2.0 로그인 | 그대로(쓰지 않음) |
| `DATABASE_MIGRATION_URL` | `DATABASE_URL`과 같음 | 연결 풀러(PgBouncer 등)를 쓸 때 마이그레이션만 직접 연결로 보낸다 | 그대로 |

사용자별 권한(`USER_PERMISSIONS_FEATURES_CANVAS` / `_ARTIFACTS` / `_TETHER`, 기본 켜짐)은 관리자 설정의 그룹·기본 권한에서 바꿀 수 있다.

0.14.0 전환 때 정한 항목(캘린더 공개·구독·CalDAV, 팀, 작업 보드 등)은 지금 DB에 들어 있는 값이 유지된다.

기존 커스텀 환경변수(`JWT_EXPIRES_IN`, `DISABLE_ADMIN`, `CHAT_DELETE_*`, `ENABLE_PASSWORD_VALIDATION`, `PASSWORD_BLACKLIST`, `ENABLE_IMAGE_CAPTURE`, `ENABLE_WEBPAGE_ATTACHMENT`, `ENABLE_USER_PERSONAL_INFO`, `HR_SYNC_*`, `PASSWORD_RESET_*`, `MAIL_API_*`, `SMTP_*`, `SSO_*`)는 이름과 의미가 그대로다. 비밀번호 재설정과 사내 SSO의 설정·점검 방법도 `UPGRADE_GUIDE_to_0.14.0.md` 7장과 같다.

**커스텀 보강 — 이번 버전에서 달라지는 동작**

0.14.1 로 옮긴 뒤 "새로 생긴 코드에 사내 규칙이 빠진 곳"을 따로 점검했고, 그 과정에서 0.14.0-fix1 에도 있던 빈틈이 함께 나와 모두 메웠다.
- **응답 도중의 오류도 고정 문구로 나온다.** 모델 서버(게이트웨이)가 응답을 시작한 뒤 중간에 오류를 내면, 지금까지는 그 원문(내부 주소·모델 이름이 들어갈 수 있다)이 화면 위쪽 알림(토스트)으로 뜨고 대화 기록에도 저장됐다. 이제 "문제가 발생했습니다. 관리자에게 문의하세요."만 나오고 원문은 서버 로그에 남는다(8장). API 키로 직접 부르는 연동은 그대로 원문을 받는다.
- **파일 처리 실패 문구.** 올린 파일의 문서 추출이나 임베딩이 실패하면 "파일을 처리하지 못했습니다. 관리자에게 문의하세요."가 나온다. 전에는 원인 문자열(문서 추출 서버의 주소가 들어갈 수 있다)이 그대로 떴다. "내용이 비어 있음"(스캔 PDF 등)과 "중복된 내용"은 사용자가 고칠 수 있으므로 그대로 알려 준다. 원인은 서버 로그로 본다(8장).
- **기능 토글의 범위.** `ui.enable_webpage_attachment` 를 꺼 둔 서버에서는 입력 메뉴의 버튼뿐 아니라 입력창의 `#주소`·`@주소` 명령과 주소창의 `?load-url=`·`?youtube=` 로도 웹페이지를 첨부할 수 없다. `ui.enable_image_capture` 를 꺼 둔 서버에서는 채널 입력창의 "캡처"와 음성 통화 화면의 카메라(화면 공유) 버튼도 나오지 않는다. 지금 값은 1장 ②로 확인한다.
- **이용 동의 창.** 동의 기록이 없는 브라우저로 설정 화면이나 관리자용 웹의 첫 화면에 들어오면, 전에는 화면 전체를 덮는 설정 창이 동의 창을 가려 동의 없이 쓸 수 있었다. 이제 동의 창이 항상 맨 위에 뜬다. 창 제목도 "이용 동의"로 나온다.
- **사용자용 웹의 관리자 계정.** 화면과 API 뿐 아니라 채팅 중 모델이 부르는 내장 도구(노트·캔버스·아티팩트·자동화)와 실시간 연결에서도 일반 사용자 권한으로 동작한다. 관리자 계정이 사용자용 웹에서 남의 캔버스·아티팩트를 열 수 있던 경로를 막은 것이다. 관리자용 웹에서는 달라지는 것이 없다.

**전환 후 달라지는 동작 (업스트림 0.14.1)**
- **계정을 막는 방법이 "보관"으로 바뀐다.** 관리자용 웹의 사용자 관리에서 "사용자 보관"을 누르면 그 사람은 바로 로그아웃되고 로그인이 막힌다. 대화·파일·그룹은 그대로 남고 "사용자 보관 해제"로 되살린다. 전환 전에 비활성이던 계정은 보관 상태로 넘어온다(1장 ④). 보관된 계정은 **SSO로도 들어오지 못하고**(로그인 화면에 "SSO 인증에 실패했습니다.", 로그 `account is not active`) **비밀번호 재설정 메일도 받지 못한다**(화면 안내는 다른 경우와 같다).
- **사이드바에 라이브러리**가 생기고 노트·캔버스·아티팩트가 그 안에 모인다. 채팅뿐 아니라 폴더·노트·캔버스·아티팩트도 사이드바에 고정할 수 있다. 기존 노트 고정은 그대로 넘어온다.
- **새 채팅 화면(홈)에 위젯**을 놓을 수 있다("홈 편집"). `/home` 주소는 `/`로 넘어간다.
- **미리보기 이름**: 채팅 옆 "아티팩트" 탭이 "미리보기"로, 인용 출처의 "미리보기" 탭이 "출처"로 바뀌었다. 설정 > 인터페이스의 "아티팩트 자동 감지"는 "미리보기 자동 열기"가 됐다.
- **공유 폴더**: 폴더 메모리가 폴더 구성원 공용이 된다(1장 ⑤). 편집할 수 있는 공유 폴더 안의 채팅에서 모델이 만든 노트·자동화는 그 폴더에 저장돼 구성원이 볼 수 있다. 개인 설정의 메모리 목록에는 내 계정 메모리만 나온다.
- **아티팩트 보기 주소**: 저장한 아티팩트 페이지는 `/api/v1/artifacts/view/<토큰>/…` 주소로 열린다. 이 주소는 로그아웃하거나 다른 곳에서 다시 로그인한 뒤에도 열린다(그 아티팩트의 파일만 읽을 수 있고, 비밀번호를 바꾸거나 계정이 보관되거나 읽기 권한을 잃으면 막힌다). 사용자당 세션 1개 정책의 예외이므로, 아티팩트를 쓰지 않을 거면 `ENABLE_ARTIFACTS=false`로 끈다.
- **관리 화면**: 모델 일괄 관리(여러 개를 골라 켜기·숨기기·공개 범위 변경), 사용자별 최근 활동과 "이 사용자에게 보이는 것" 미리보기, 벡터 DB에 무엇이 들어 있는지 보는 화면(설정 > 문서)이 생겼다.
- **업로드 크기 제한**: `FILE_MAX_SIZE`가 파일을 메모리에 올리기 전에 적용된다.
- **이메일 앞뒤 공백**: 로그인·가입·계정 수정에서 이메일 앞뒤 공백을 떼고 처리한다.
- **ColBERT 재순위 모델**(`jinaai/jina-colbert-v2` 등)을 쓰고 있으면 `colbert-ai` 패키지가 이미지에서 빠졌으므로 동작하지 않는다. 쓰지 않으면 해당 없다.
- **기동 시간과 이미지 크기**: 컨테이너가 더 빨리 뜨고, 이미지는 커졌다.
- **데스크톱 앱 로그인과 "내 PC 연결"(Tether)**, **`DISABLE_ADMIN=true`인 서버의 관리자 계정**, **다른 곳에서 다시 로그인했을 때의 동작**, **`ENABLE_MFA`를 켤 경우의 요청 제한**은 0.14.0-fix1과 같다(`UPGRADE_GUIDE_to_0.14.0.md` 7장).

## 8. 로그 보는 법

화면에는 오류 원문 대신 고정 문구만 보인다. 원인은 서버 로그에서 찾는다.

| 찾을 것 | 검색어 |
|---|---|
| **채팅에 `Model not found`** | `Error processing chat metadata: Model not found`. 같은 시각 앞뒤를 본다 — `QueuePool limit … connection timed out`이나 다른 DB 오류가 있으면 **DB 문제**(연결 부족·접속 끊김)이다. `Model access denied … reason=model_read_denied`면 그 사용자에게 모델 읽기 권한이 없는 것이다. `reason=model_unregistered`만 있을 때는 둘 중 하나다 — **DB 연결 부족**(모델 조회가 DB 오류를 삼키므로 `QueuePool limit`이 한 줄도 안 남을 수 있다. 요청이 `DATABASE_POOL_TIMEOUT`의 두 배, 기본값이면 60초쯤 멈췄다가 실패하고, 같은 사용자가 같은 모델로 다른 때에는 잘 된다)이거나, 관리자 설정에 등록되지 않은 모델을 일반 사용자가 고른 것(바로 실패하고 매번 실패한다). 부하를 걸어 확인하는 법은 9장 |
| DB 연결 부족 | `QueuePool limit`, `Authentication is temporarily unavailable` |
| 모델 서버가 돌려준 오류 원문 | `Upstream`, `OpenAI Error`, `Ollama Error`, `Anthropic Messages Error`, `Anthropic count_tokens Error`, `Provider returned HTTP` |
| 응답 도중 발생한 오류 | `Provider returned error` — `(streaming)` / `(non-streaming)` / `(streaming, raw line)`. 화면에는 고정 문구만 나가고 원문은 이 줄에만 남는다 |
| 파일 처리(문서 추출·임베딩) 실패 | `Error processing file`, `File processing error detail`, 바로 위의 스택 트레이스. 화면과 파일 상태에는 고정 문구만 남는다 |
| 모델 서버 연결 실패 | `Server disconnected`, `Client error`, `Connection error`, 스택 트레이스 |
| 문서 추출 실패 | `Error calling Tika`, `Failed to connect to Tika` |
| 대화 자동 삭제 | `Deleted N old chats`, `Failed to delete chats` |
| 인사 동기화 | `HR sync` |
| SSO 로그인 | `SSO login` — `succeeded: empno=… ip=… ip_source=xff` / `failed: <원인>`. 원인: `account is not active` = **보관된 계정**, `sso rejected (False)` = SSO 서버가 거절(사번·k·PC IP 조합이 맞지 않음. `msg=`에 상대 서버 안내), `unexpected decrypt result` = 응답이 풀리지 않음(날짜 키·암호화 불일치), `not a cipher` = 평문 응답, `bad response` = XML 아님, `http status N` = SSO 서버가 오류로 응답(404면 `SSO_URL`의 경로가 틀린 것 — 호출 주소 전체를 `?` 앞까지 넣었는지 확인), `request failed: ReadTimeout/ConnectionError` = 연결 문제, `no email mapped to this employee number` = 스냅샷에 사번 없음, `no account for the mapped email` = 계정 없음(이 둘은 화면에 "등록된 계정이 없습니다" 안내), `employee snapshot unavailable` = 스냅샷 파일 문제, `client ip unavailable` = PC IP를 알 수 없음. `ip_source=remote`면 프록시가 `X-Forwarded-For`를 넘기지 않은 것 |
| 비밀번호 재설정 | `Password reset` (`mail failed … cause=` = 발송 실패와 원인, `unknown or ineligible … id=` = 없는 사원번호·계정 없음·보관된 계정·대상 아님, `wrong code`, `completed`), `Mail API` (`request: from=… to=…` = 어느 사원번호로 보냈는지, `accepted … body=` = 메일 API 응답, 직원 스냅샷 읽기) |

```bash
docker logs --since 1h <컨테이너> 2>&1 | grep -E "Model not found|Model access denied|QueuePool limit"
docker logs --since 1h <컨테이너> 2>&1 | grep -E "Upstream|OpenAI Error|Ollama Error|Anthropic .* Error|Provider returned"
```
- `Model not found`는 DB에서 모델 정보를 읽지 못했을 때도 같은 문구로 나온다(오류를 "없음"으로 바꿔 돌려주는 코드가 업스트림에 그대로 있다). 0.14.1은 연결 부족으로 그렇게 되는 경우를 없앴지만, **이 문구가 다시 보이면 권한보다 DB 오류부터 의심한다.**
- `Error processing chat payload: An error occurred. Please contact the administrator.` 줄은 **원문이 아니다.** 사용자에게 나간 고정 문구가 다시 찍힌 것이므로 같은 시각의 바로 위 줄들을 본다.
- DB의 대화 기록에도 고정 문구가 저장된다. 원인 추적은 대화 시각으로 서버 로그를 맞춰 본다.
- 음성 합성(TTS) 오류는 상태 코드와 주소만 남고 모델 서버의 오류 본문은 로그에 남지 않는다.

## 9. 부하 테스트 (선택)

동시 접속이 몰릴 때 채팅이 멈추거나 `Model not found`가 나는지를 돌고 있는 서버에서 직접 확인하는 방법이다. 전환 전(0.14.0-fix1)에 문제를 확인하거나, 전환 후 고쳐졌는지 확인할 때 쓴다.

**데이터는 바뀌지 않는다.** 스크립트는 조회와, 대화로 저장되지 않는 채팅 요청만 보낸다. 계정·대화·파일·설정을 만들거나 고치거나 지우지 않는다(시험용 서버에서 돌리기 전후로 모든 테이블의 행 수가 같은 것을 확인했다). 바뀌는 것은 시험 계정의 로그인 세션 하나다.

**다만 실제 사용자에게 영향이 간다.** 실패가 나는 단계에서는 그 서버를 쓰는 다른 사용자도 30~60초 멈추거나 오류를 본다(0.14.0-fix1에서 시험했을 때 성공한 요청까지 30초씩 늦어졌다). 그래서 다음을 지킨다.

- **사용자가 적은 시간에** 돌린다.
- **시험 전용 일반 사용자 계정**을 쓴다. 로그인하면 그 계정의 다른 브라우저 세션이 끊긴다(단일 세션). 관리자 계정은 모델 권한 검사를 건너뛰므로 쓰지 않는다.
- **사용자용 웹**에 건다.
- 기본값 그대로 쓴다 — 동시 5, 10, 20, 30, 40건으로 올라가다 **실패가 처음 나오면 서버가 회복된 것을 확인하고 멈춘다.** `--keep-going`은 운영에서 쓰지 않는다.
- `chat`은 실제 모델 서버를 부른다. 단계마다 동시 건수만큼 짧은 질문(`hi`, 응답 8토큰 제한)이 간다.

```bash
# 1) 파일을 웹 컨테이너에 넣는다(이미지에는 없다). 컨테이너를 다시 만들면 사라진다
docker cp load_test.py <사용자용 웹 컨테이너>:/tmp/load_test.py

# 2) 다른 터미널에서 서버 로그를 켜 둔다
docker logs -f --since 1m <사용자용 웹 컨테이너> 2>&1 | grep -E "Model not found|Model access denied|QueuePool limit"

# 3) 돌린다. 비밀번호는 명령줄 인자가 아니라 환경변수로 준다(-it 를 붙이면 시작 전에 yes 를 물어본다)
docker exec -it -e LOADTEST_PASSWORD='<시험 계정 비밀번호>' <사용자용 웹 컨테이너> \
    python3 /tmp/load_test.py --base http://localhost:8080 --email <시험 계정 이메일> --model <모델 id>
```

`<모델 id>`는 그 계정의 모델 선택 창에 보이는 모델의 id다(관리자 설정 > 모델에서 확인). 서버에 닿는 PC에 python3가 있으면 거기서 `--base <서버 주소>`로 돌려도 된다(프록시까지 거치므로 실제 접속에 더 가깝다. 사설 인증서면 `--insecure`).

| 시나리오(`--scenarios`) | 보내는 요청 |
|---|---|
| `chat` (기본) | 채팅 한 건. `Model not found`가 나던 경로 |
| `models` | 모델 목록 |
| `session` | 세션 확인 |
| `chats` | 대화 목록 |
| `open` | 화면 열기 — 설정·세션·모델 목록·대화 목록을 차례로. 출근 시간에 한꺼번에 접속하는 상황 |

시험용 서버에서는 **채팅만 실패했다.** 0.14.0-fix1에서 나머지 넷은 동시 60건까지 정상이었으므로, 운영에서는 `chat`만 돌려도 된다. 여유가 있으면 `--scenarios chat,open`.

**결과 읽는 법**

```
ready [chat] single request -> ok (0.0s)
[chat] concurrent  30 | ok  30 | failed   0 | time 0.6 / 0.8 / 0.9s (min/median/max)
[chat] concurrent  40 | ok  32 | failed   8 | time 0.6 / 30.8 / 30.8s (min/median/max)
        DB pool exhausted (shown in body) x6  e.g. {"detail":"QueuePool limit of size 5 overflow 10 reached, ...
        Model not found x2  e.g. {"detail":"Model not found"}
        single request back to normal after 0s
        stopping here because of the failures (use --keep-going to continue)

===== SUMMARY =====
chat     first failure at concurrent 40 - DB pool exhausted (shown in body) x6, Model not found x2 (max 30.8s)
RESULT: FAILURES
```

- 스크립트의 설명과 출력은 영어다(아래 "파일이 깨질 때" 참조). `concurrent 40`은 동시 40건, `ok`/`failed`는 성공/실패 건수, `time`은 응답 시간의 최소/중간/최대(초)다.
- 실패가 없고 응답이 몇 초 안이면 그 동시 건수는 견디는 것이다. 마지막 줄이 `RESULT: ALL OK`(종료 코드 0). 실패가 있으면 `RESULT: FAILURES`(종료 코드 1).
- 실패가 나오면 스크립트가 혼자 보낸 요청이 다시 되는지 확인한다. 시험용 서버에서는 동시 100건을 두 번 보낸 뒤에도 바로 회복됐다. `RESULT: SERVER DID NOT RECOVER`(종료 코드 3)가 나오면 서버 상태를 직접 확인하고, 풀리지 않으면 웹 컨테이너를 재기동한다.
- **응답 시간이 30초 근처로 뛰면** DB 연결을 기다린 것이다(`DATABASE_POOL_TIMEOUT` 기본 30초). `Model not found`는 60초 근처에서 나온다.
- 준비 단계(`ready … single request`)에서 바로 `Model not found`가 나오면 부하 문제가 아니라 그 계정이 그 모델을 쓸 수 없는 것이다.
- 시험용 서버에서의 결과: 0.14.0-fix1 기본 설정은 20건까지 정상, 30~40건에서 실패가 시작됐다(실행마다 다르다). 0.14.0-fix1에 `DATABASE_ENABLE_SESSION_SHARING=true`를 넣은 것과 0.14.1-fix1 기본 설정은 60건까지 전부 정상이었다. 운영은 모델 서버 응답 시간, 워커 수, 실제 사용자의 요청이 더해지므로 숫자가 다를 수 있다.
- 동시 건수는 "같은 순간에 보낸 요청 수"다. 접속자 수가 아니다 — 접속자 수백 명이어도 같은 1초 안에 채팅을 보내는 사람은 그보다 훨씬 적다.

**파일이 깨질 때**

- `load_test.py`는 일부러 ASCII(영문)로만 썼다. 폐쇄망으로 옮기는 경로가 글자 인코딩을 바꾸면(UTF-8 → CP949 등) 한글이 든 파이썬 파일은 `SyntaxError: (unicode error) 'utf-8' codec can't decode byte 0xb5 …`로 실행되지 않는다. 한글이 든 옛 파일에서 실제로 났던 오류이고, 지금 파일은 변환돼도 바이트가 같다.
- 이 오류가 나면 옛 파일이다. 새 파일로 바꾸거나, 서버에서 `iconv -f cp949 -t utf-8 load_test.py > fixed.py`로 되돌린다.
- 줄바꿈이 Windows 방식(CRLF)으로 바뀐 것은 문제없다.
