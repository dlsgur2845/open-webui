# CLAUDE.md

이 저장소에서 작업할 때 반드시 지켜야 할 규칙. (어느 PC에서 작업하든 동일하게 적용)

## 저장소 / 브랜치

- 이 저장소는 `dlsgur2845/open-webui` 포크. 배포 브랜치는 `X.Y.Z-fixN` 형식 (예: `0.14.1-fix1`)이며 업스트림 버전 + 커스텀 이식 커밋으로 구성된다. **이미 서버에 올린 버전을 고칠 때는 같은 태그로 다시 만들지 말고 `fixN.M`으로 올린다** (예: `0.14.1-fix1.1`) — 같은 태그를 `docker load`하면 서버의 기존 이미지를 덮어써 구분·롤백이 어렵다. 현행 브랜치는 `0.14.1-fix1`.
- **브랜치 체크아웃/생성 전에 반드시 `git fetch`로 리모트에 같은 이름의 브랜치가 있는지 먼저 확인할 것.** "checkout to X"는 대부분 이미 존재하는 리모트 브랜치로 전환하라는 의미다. (같은 이름으로 새 로컬 브랜치를 만들면 기존 커스텀 커밋이 빠진 채 작업하게 됨)
- `package.json`의 `version`은 브랜치명과 동일하게 (예: `0.14.1-fix1`).
- 커스텀 기능 내역·차기 버전 업그레이드 절차는 **`CUSTOMIZATIONS_0.14.1-fix1.md`**(현행 기준 문서)를 따를 것. 폐쇄망 운영 서버 적용 절차(사전 조사·전환·확인·롤백)는 **`UPGRADE_GUIDE_to_0.14.1.md`**. `CUSTOMIZATIONS_0.14.0-fix1.md`·`UPGRADE_GUIDE_to_0.14.0.md`·`CUSTOMIZATIONS_0.13.5-fix1.md`·`UPGRADE_GUIDE_to_0.13.5.md`·`CUSTOMIZATIONS_0.10.2-fix1.md`·`CUSTOMIZATIONS_0.6.43-fix2.1.md`·`MIGRATION_RUNBOOK_to_0.10.2.md`는 역사적 기록(대체됨).
- **alembic: 이미 배포된 커스텀 리비전의 `down_revision`을 바꾸지 말 것.** 운영 DB가 그 리비전으로 stamp돼 있어, 부모를 새 업스트림 head로 옮기면 신규 업스트림 마이그레이션이 전부 건너뛰어진다. 업스트림 버전을 올릴 때는 `(기존 커스텀 head, 새 업스트림 head)`를 부모로 하는 **merge 리비전을 추가**한다. (`CUSTOMIZATIONS_0.14.1-fix1.md` §1.4)
- **SSO 암호화(`utils/sso_client.py`의 `encrypt` / `decrypt` / `make_inst_code`)는 상대 시스템의 참조 구현을 그대로 옮긴 것이다. 표준 암호로 바꾸거나 식을 정리하지 말 것.** 고칠 일이 생기면 `backend/open_webui/test/test_sso_client.py`(참조 구현 사본과의 차등 테스트)부터 돌린다. (`CUSTOMIZATIONS_0.14.1-fix1.md` §2.8)
- **업스트림 버전을 올릴 때는 새 마이그레이션이 열·테이블을 지우는지 먼저 볼 것.** 지워지는 것을 커스텀 코드가 읽고 있으면 기동은 되고 그 기능만 실행 중에 죽는다(0.14.1의 `auth.active` 삭제 → SSO·비밀번호 재설정). (`CUSTOMIZATIONS_0.14.1-fix1.md` "차기 버전 업그레이드 절차" 6)
- **업스트림 라이선스 표시를 건드리지 말 것.** 0.13.x부터 `LICENSE covers this Open WebUI ... identifier` 주석이 붙은 문자열·UI(예: `'Open WebUI: Server Connection Error'`)는 번역·치환·삭제하지 않는다.
- 코드에 추가하는 주석은 한글로 작성. (예외: `scripts/load_test.py`는 주석·출력까지 ASCII로만 쓴다 — 폐쇄망 서버로 손으로 옮기는 파일이라, 옮기는 중 인코딩이 바뀌면 한글이 든 파이썬 파일은 실행되지 않는다)
- **이 저장소는 GitHub public이다. 사내 시스템 이름·API 주소·헤더 이름/값·기관 코드 같은 내부 식별자를 코드·주석·문서·compose·커밋 메시지 어디에도 넣지 말 것.** 연동 기능은 중립적인 이름(예: `HR_SYNC_*`)으로 만들고, 실제 값은 **배포 서버의 compose 환경변수로만** 주입한다. 저장소에는 빈 기본값과 설명만 남긴다.

## Docker 빌드 / 배포

- **이미지 태그는 항상 `ax/` 프리픽스**: `ax/open-webui:<버전>` 형식.
- **플랫폼은 linux/amd64** (서버가 리눅스 amd64).
- **컨테이너는 non-root 필수**: `appusr:appgrp` (UID/GID 1000). Dockerfile 기본값에 반영되어 있음.
- **CUDA 미사용**: 서버에 GPU 없음. `USE_CUDA=false` (Dockerfile 기본값). CUDA를 켜면 이미지가 5GB→11GB로 커지므로 주의.
- **0.13.x부터 프런트 빌드는 Node 힙을 12GB까지 쓴다** (`package.json`의 `build` 스크립트). Docker Desktop VM 메모리가 8GB면 `npm run build` 단계에서 `cannot allocate memory`로 실패하므로, 빌드 전에 Docker 메모리를 14GB 이상으로 올릴 것.
- CI 빌드는 의도적으로 제거됨 — 로컬에서 docker build 후 tar.gz로 배포한다:
  ```bash
  docker build --build-arg BUILD_HASH=$(git rev-parse --short HEAD) -t ax/open-webui:<버전> .
  docker save ax/open-webui:<버전> | pigz > <프로젝트 상위 경로>/open-webui-<버전>.tar.gz
  ```
  내보내기 전 기존 tar.gz는 교체(덮어쓰기)하고, 서버에서는 `docker load`로 올린다.

## 설정 관리 방침

- **`ENABLE_PERSISTENT_CONFIG`는 기본값(`true`)을 그대로 쓴다.** 관리자 UI에서 바꾼 설정이 재시작 후에도 유지되어야 하기 때문. compose에 이 env를 넣지 말 것.
- 그 결과 **DB `config` 테이블이 env보다 우선한다.** `models/config.py`의 `persistent_enabled_for()`가 `True`를 반환 → `Config.get()`이 DB 행을 읽고, 행이 없을 때만 `DEFAULT_CONFIG`(=env)로 폴백한다. 부팅 시 `seed_defaults()`는 **DB에 없는 키만 삽입**하므로 기존 행은 절대 덮어쓰지 않는다.
- **따라서 `DEFAULT_CONFIG`에 등록된 키는 env를 고쳐도 기존 설치본에 반영되지 않는다.** (실사례: `ENABLE_WEBPAGE_ATTACHMENT=false` / `ENABLE_USER_PERSONAL_INFO=false` 무시 — 0.6.43-fix2.1 DB 이관본에 해당 행이 `true`로 이미 존재) env는 신규 설치의 초기값일 뿐이다.
- 값이 안 먹으면 **DB를 확인하고 직접 UPDATE**한다. `value`는 JSON 컬럼이므로 문자열 `'false'`가 아니라 JSON 불리언이어야 한다:
  ```sql
  SELECT key, value FROM config WHERE key = 'ui.enable_webpage_attachment';
  UPDATE config
  SET value = 'false'::json, updated_at = EXTRACT(EPOCH FROM NOW())::bigint
  WHERE key IN ('ui.enable_webpage_attachment', 'ui.enable_user_personal_info');
  ```
  `Config.get_many()`는 캐시 없이 매 요청 DB를 조회하므로 재기동 없이 즉시 반영된다.
- 반대로 **`HR_SYNC_*`, `PASSWORD_RESET_*`, `MAIL_API_*`, `SMTP_*`, `SSO_*`는 env 전용**이다(DB `config`를 거치지 않는다). 메일 서버 주소 같은 사내 값을 배포 compose에만 두기 위한 선택이며, compose를 고치고 재기동하면 바로 반영된다.
- **사용자를 DB에서 다시 읽는 코드는 `restrict_admin(...)`으로 감쌀 것.** 요청에 실려 온 사용자는 role 이 이미 낮춰져 있지만 `Users.get_user_by_id(...)`로 다시 읽으면 DB의 role(admin)이 돌아온다. `socket/main.py`와 `tools/builtin.py`의 해당 지점은 전부 감싸져 있어야 한다(0.14.1의 새 내장 도구·소켓 핸들러에서 실제로 빠져 있었다).
- **`DISABLE_ADMIN=true`는 "이 서버에서는 누구도 관리자가 아니다"라는 뜻이다.** 사용자용 웹과 관리자용 웹을 같은 DB로 따로 띄우는 운영 방식이며, 사용자용 웹에서는 관리자 계정도 인증 단계에서 일반 사용자로 낮춘다(`utils/auth.py::restrict_admin`). 화면에서 관리 버튼을 하나씩 숨기는 식으로 고치지 말 것 — role 검사가 수백 곳이다.
- **기능 토글은 입구가 여러 곳이다.** 웹페이지 첨부는 입력 메뉴·`#`/`@` 명령·주소창 파라미터, 화면 캡처는 채팅 입력 메뉴·채널 입력창·통화 화면의 카메라에 걸려 있다. 업스트림이 입구를 더하면 같은 토글에 묶을 것. (`CUSTOMIZATIONS_0.14.1-fix1.md` §3.2)
- 커스텀 기능 토글 3종(`ui.enable_image_capture` / `ui.enable_webpage_attachment` / `ui.enable_user_personal_info`)은 **쓰기 API가 없다** (`routers/` 전체에 쓰기 경로 0건, `main.py`의 읽기 전용 노출뿐). 관리자 UI로 되돌아갈 일이 없으므로 위 UPDATE는 사실상 영구 설정이다.

## 서버 환경 (배포 대상)

- 리눅스 amd64. 서버 시계는 NTP 동기화됨(2026-07-14 적용). 다만 **동기화 여부와 무관하게 시계 차이를 전제로 코드를 작성할 것** — 클라이언트(브라우저) 시계는 언제든 어긋날 수 있다.
- 짧은 토큰 만료(`JWT_EXPIRES_IN=3m` 수준)를 사용하므로 시계 차이에 민감하다.
- **토큰/세션 등 시간 검증은 서버에서만 한다.** 프론트엔드에서 브라우저 시계로 만료를 직접 판정하는 코드를 넣지 말 것. 프론트의 시간 표시/타이머는 세션 응답의 `server_timestamp`로 clockSkew를 보정해 서버 시간 기준으로 계산하고, 로그아웃 같은 최종 판정은 서버 응답(401)을 확인한 뒤 수행할 것.

## 테스트

- **검증 스크립트는 `scripts/verify/`에 있다.** `scripts/verify/run.sh all <새 이미지> <직전 fix 이미지>`가 업그레이드·API·동시 요청·오류 은닉·SSO·비밀번호 재설정·화면 검사를 한 번에 돌린다(`README.md` 참조). 커스텀을 고치거나 업스트림 버전을 올리면 돌릴 것. 실패가 나오면 직전 이미지에 같은 단계를 돌려 스크립트 문제인지부터 가린다.
- **외부에서 온 오류 문자열은 화면·DB로 내보내지 말 것.** 모델 서버 오류(HTTP 오류와 응답 도중 오류 모두), 파일 처리 실패의 원문은 로그에만 남기고 고정 문구를 쓴다. 새 경로를 만들거나 업스트림이 경로를 더하면 같은 규칙을 적용한다. (`CUSTOMIZATIONS_0.14.1-fix1.md` §2.1, §2.2)
- 채팅에 `Model not found`가 뜬다는 문의는 **모델 권한보다 DB 오류부터** 본다. 업스트림의 모델 조회가 DB 오류를 "없음"으로 바꿔 돌려주기 때문에, DB 연결 부족·끊김이 이 문구로 나타난다(0.14.0 운영에서 이 문구가 보고됐고, 같은 이미지에 동시 채팅을 몰아 보내자 같은 로그 줄이 재현됐다). 부하 테스트 스크립트는 `scripts/load_test.py` 하나다 — 표준 라이브러리만 쓰고 데이터를 만들지 않으며, `run.sh load`와 운영 서버가 같은 파일을 쓴다. `QueuePool limit` 로그는 같이 안 찍힐 수 있으니 없다고 배제하지 말 것 — 요청이 풀 대기 시간의 두 배(기본 60초)쯤 멈췄다가 실패하는지로 가린다. 업스트림 버전을 올리면 일반 사용자 계정으로 동시 채팅 40건·100건 시험을 돌릴 것. (`CUSTOMIZATIONS_0.14.1-fix1.md` §5, §6)

- 토큰/세션 관련 프론트엔드 수정은 **API 테스트만으로 부족**하다. 반드시 브라우저 시계를 어긋나게 한 시나리오까지 검증할 것:
  - Playwright에서 `Date`를 +180초 시프트(=서버가 3분 느린 상황)한 브라우저로 로그인 → 세션이 유지되는지
  - 유휴 상태로 실제 만료 시점까지 대기 → 서버 시간 기준으로 정상 로그아웃되는지
  - 테스트 컨테이너는 `-e JWT_EXPIRES_IN=3m`으로 실전과 동일한 짧은 만료로 띄운다
- 앱 레이아웃(`src/routes/(app)/+layout.svelte`)에 1초 주기 만료 타이머와 clockSkew 보정, 활동 기반 자동 갱신(mousemove 제외: keydown/click/touchstart/scroll만) 로직이 있다.
- 로그아웃 타이머 표시는 **맨 위에 실제로 보이는지**로 검사한다(`elementFromPoint`). 0.14.x는 설정 창(관리 설정 포함)이 화면 전체를 덮고 모바일에서는 탭 서랍이 상단 바를 덮으므로, DOM에 타이머가 있어도 가려질 수 있다. 화면 구조를 바꾸거나 업스트림 버전을 올리면 큰 화면·모바일 × 채팅·워크스페이스·설정 창에서 하나씩 보이는지 확인할 것. (`CUSTOMIZATIONS_0.14.1-fix1.md` §1.6)

## 공용 PC 주의사항

- git `user.name`/`user.email`/`credential.helper` 등은 `--global` 없이 **저장소 로컬로만** 설정.
- 도구 설치는 사용자 로컬 우선 (예: node는 nvm으로 홈 디렉토리에).
- GCM으로 GitHub 인증 시 토큰이 Windows 자격 증명 관리자에 남으므로, 민감한 환경에서는 작업 후 삭제.
