#!/bin/bash
# 커스텀 검증 묶음 실행기. 개발 PC(Docker, python3+requests, node)에서 돌린다 — 운영 서버용이 아니다.
#
#   scripts/verify/run.sh <단계|all> <새 이미지> [직전 fix 이미지]
#
# 단계: upgrade api restrict load mask mail sso archive ui uimisc offline  (all = 전부, 이 순서)
#   - upgrade 와 load 의 대조 실행은 직전 fix 이미지가 있어야 한다.
#   - ui, uimisc 와 mask·upgrade 의 화면 검사는 Playwright 가 필요하다: PLAYWRIGHT_NODE_PATH=<playwright 가 설치된 node_modules 경로>
#   - 끝에 '전체: 통과' 가 찍히고 종료 코드가 0 이어야 한다(결과 줄이 없는 단계도 실패로 센다).
# 결과는 $OWUI_VERIFY_WORK(기본 /tmp/owui-verify) 아래 logs/ 에 남고, 끝에 단계별 요약을 찍는다.
# 자세한 설명은 같은 폴더의 README.md.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
STEP="${1:-}"; NEW="${2:-}"; OLD="${3:-}"
[ -n "$STEP" ] && [ -n "$NEW" ] || { sed -n '2,12p' "$0"; exit 2; }
WORK="${OWUI_VERIFY_WORK:-/tmp/owui-verify}"; LOGS="$WORK/logs"; SHOTS="$WORK/shots"
mkdir -p "$LOGS" "$SHOTS"
NET=owui-verify; PG=owui-verify-pg
PASS='Vk7!pQz92m'
J='Content-Type: application/json'
SUMMARY="$LOGS/summary.txt"; : > "$SUMMARY"
FAILED=0

# 운영과 같은 짧은 토큰 수명. 모델 서버는 호스트의 가짜 서버(fake_llm.py, 18082)를 본다.
COMMON_ENV=(-e WEBUI_SECRET_KEY=localtestkey -e JWT_EXPIRES_IN=3m -e ENABLE_PASSWORD_VALIDATION=true -e ENABLE_API_KEYS=true
  -e OPENAI_API_BASE_URL=http://host.docker.internal:18082/v1 -e OPENAI_API_KEY=sk-x -e ENABLE_OLLAMA_API=false
  -e OFFLINE_MODE=true -e RAG_EMBEDDING_ENGINE=openai -e GLOBAL_LOG_LEVEL=INFO)
# SSO·비밀번호 재설정 화면 검사용 서버(포트 3999 고정 — 스크립트들이 이 주소를 쓴다)
UI_ENV=(-e WEBUI_SECRET_KEY=testkey -e OFFLINE_MODE=true -e ENABLE_OLLAMA_API=false -e JWT_EXPIRES_IN=3m -e ENABLE_PASSWORD_VALIDATION=true)
SSO_ENV=(-e SSO_ENABLED=true -e SSO_URL=http://host.docker.internal:18095/sso -e SSO_TIMEOUT=5)
RESET_ENV=(-e PASSWORD_RESET_ENABLED=true -e MAIL_API_URL=http://host.docker.internal:18090/mail)

note() { echo "== $*"; }
record() { # record <단계 이름> <로그 파일>: RESULT 줄(또는 passed 줄)을 요약에 옮긴다. 결과 줄이 없거나 FAIL 이 있으면 실패
  local line; line=$(grep -E "RESULT|passed$|^Ran [0-9]+ tests|^OK$" "$2" | tr '\n' ' ')
  local fails; fails=$(grep -c "^FAIL" "$2")
  local verdict=ok
  if [ -z "$line" ] || [ "$fails" != 0 ] || echo "$line" | grep -qE "fail=[1-9]|pass=0 "; then verdict='!! 실패'; FAILED=1; fi
  printf '%-28s %-8s %s (FAIL 줄 %s)\n' "$1" "$verdict" "${line:-결과 줄 없음 — 로그 확인: $2}" "$fails" | tee -a "$SUMMARY"
  grep -E "^FAIL|Traceback|^ERR" "$2" | cut -c1-300
}
expect() { # expect <설명> <조건 명령...>: 판정 줄이 없는 단계(load, ops, offline)의 조건을 요약에 남긴다
  local what=$1; shift
  if "$@"; then printf '%-28s %-8s %s\n' "" ok "$what" | tee -a "$SUMMARY"; else printf '%-28s %-8s %s\n' "" '!! 실패' "$what" | tee -a "$SUMMARY"; FAILED=1; fi
}
wait_http() { local c=000; for _ in $(seq 1 200); do c=$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:$1/health"); [ "$c" = 200 ] && break; sleep 3; done; [ "$c" = 200 ] || echo "!! 포트 $1 이 뜨지 않았다"; }
rmc() { docker rm -f "$@" >/dev/null 2>&1; }
py() { python3 "$@" 2>&1 | grep -v -i -E "NotOpenSSLWarning|warnings.warn"; }
start_fakes() {
  stop_fakes; rm -f "$WORK/api.jsonl" "$WORK/sso.jsonl"
  (cd "$HERE" && nohup python3 fake_llm.py > "$LOGS/fake_llm.log" 2>&1 &) 2>/dev/null
  (cd "$HERE/mailapi" && nohup python3 fake_api.py "$WORK/api.jsonl" > "$LOGS/fake_api.log" 2>&1 &) 2>/dev/null
  (cd "$HERE/sso" && nohup python3 fake_sso.py "$WORK/sso.jsonl" > "$LOGS/fake_sso.log" 2>&1 &) 2>/dev/null
  sleep 2
}
stop_fakes() { pkill -f "fake_llm.py" 2>/dev/null; pkill -f "fake_api.py" 2>/dev/null; pkill -f "fake_sso.py" 2>/dev/null; true; }
pg_up() { rmc $PG; docker network create $NET >/dev/null 2>&1; docker run -d --name $PG --network $NET -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=owui postgres:18-alpine >/dev/null
  for _ in $(seq 1 60); do docker exec $PG pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done; sleep 2; }
pg_down() { rmc $PG; docker network rm $NET >/dev/null 2>&1; }
psql_q() { docker exec $PG psql -U postgres -d "${2:-owui}" -Atc "$1"; }
signup_admin() { curl -s -X POST "localhost:$1/api/v1/auths/signup" -H "$J" -d "{\"name\":\"Admin\",\"email\":\"adm@example.com\",\"password\":\"$PASS\"}" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])"; }
signin() { curl -s -X POST "localhost:$1/api/v1/auths/signin" -H "$J" -d "{\"email\":\"$2\",\"password\":\"$PASS\"}" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])"; }
add_user() { curl -s -o /dev/null -X POST "localhost:$1/api/v1/auths/add" -H "$J" -H "Authorization: Bearer $2" -d "{\"name\":\"$3\",\"email\":\"$4\",\"password\":\"$PASS\",\"role\":\"user\"}"; }
# mk_ui <컨테이너 이름> <계정 만들기 yes|no> [추가 docker 옵션...] : 3999 에 화면 검사용 서버를 새로 띄운다
mk_ui() {
  local name=$1 accounts=$2; shift 2
  rmc owui-sso owui-m1; rm -f "$WORK/api.jsonl" "$WORK/sso.jsonl"
  docker create --name "$name" -p 3999:8080 "${UI_ENV[@]}" "$@" "$NEW" >/dev/null
  docker cp "$HERE/hr" "$name:/app/backend/data/hr"; docker start "$name" >/dev/null; wait_http 3999
  if [ "$accounts" = yes ]; then local t; t=$(signup_admin 3999); add_user 3999 "$t" "홍길동" hong@example.com; add_user 3999 "$t" "User A" usera@example.com; fi
}
node_pw() { # node_pw <스크립트> : pw/ 폴더에서 Playwright 스크립트를 돌린다
  ( cd "$HERE/pw" && NODE_PATH="${PLAYWRIGHT_NODE_PATH:?PLAYWRIGHT_NODE_PATH 를 지정할 것}" node "$1" 2>&1 )
}

step_upgrade() {
  [ -n "$OLD" ] || { echo "upgrade: 직전 fix 이미지를 셋째 인자로 줄 것"; return; }
  note "upgrade: 직전 버전 DB 를 만들고 새 이미지로 올린다"
  pg_up; rmc owui-verify-old owui-verify-new owui-verify-userweb
  docker run -d --name owui-verify-old --network $NET -p 8201:8080 "${COMMON_ENV[@]}" -e DATABASE_URL=postgresql://postgres:pw@$PG:5432/owui -e ENABLE_WEBPAGE_ATTACHMENT=false "$OLD" >/dev/null
  wait_http 8201; py "$HERE/seed_old.py" http://localhost:8201 "$WORK/seed.json" $PG > "$LOGS/seed.log"; tail -4 "$LOGS/seed.log"
  docker exec $PG pg_dump -U postgres -Fc owui > "$WORK/old-state.dump"; rmc owui-verify-old
  docker run -d --name owui-verify-new --network $NET -p 8202:8080 "${COMMON_ENV[@]}" -e DATABASE_URL=postgresql://postgres:pw@$PG:5432/owui "$NEW" >/dev/null
  wait_http 8202; docker logs -t owui-verify-new 2>&1 | grep -E "Running upgrade|Traceback" | cut -c1-200 | tee "$LOGS/upgrade-migrations.log"
  py "$HERE/upgrade_check.py" http://localhost:8202 "$WORK/seed.json" $PG > "$LOGS/upgrade.log"; record upgrade "$LOGS/upgrade.log"

  if [ -n "${PLAYWRIGHT_NODE_PATH:-}" ]; then
    note "upgrade/ui-admin: 같은 DB 를 보는 사용자용 웹(DISABLE_ADMIN)과 관리자용 웹의 화면 비교"
    # 두 계정의 개인 자료를 같게 맞춘다: 관리자에게만 있는 고정 노트를 지우고, 관리자에게도 대화 하나를 만든다
    py "$HERE/admin_parity.py" http://localhost:8202 "$WORK/seed.json" > "$LOGS/admin-parity.log"
    docker run -d --name owui-verify-userweb --network $NET -p 8208:8080 "${COMMON_ENV[@]}" -e DISABLE_ADMIN=true -e DATABASE_URL=postgresql://postgres:pw@$PG:5432/owui "$NEW" >/dev/null; wait_http 8208
    USERWEB=http://localhost:8208 ADMINWEB=http://localhost:8202 OUT="$SHOTS" node_pw admin_hidden.cjs > "$LOGS/ui-admin.log"; record ui-admin "$LOGS/ui-admin.log"
    rmc owui-verify-userweb
  else echo "ui-admin                     건너뜀   PLAYWRIGHT_NODE_PATH 가 없다" | tee -a "$SUMMARY"; FAILED=1; fi

  note "upgrade/chatdelete: 대화 자동 삭제(내부 하위 채팅 포함)"
  py "$HERE/chat_delete_test.py" "$WORK/seed.json" $PG owui-verify-new > "$LOGS/chatdelete.log"; record chatdelete "$LOGS/chatdelete.log"

  note "upgrade/ops: 운영 스크립트 3종 (postgres 컨테이너 안에서 실행, bash 설치에 인터넷 필요)"
  docker cp "$REPO/scripts" $PG:/tmp/scripts >/dev/null
  docker exec $PG sh -c 'apk add --no-cache bash >/dev/null 2>&1; cd /tmp/scripts; export APP_USER=postgres APP_PASSWORD=pw APP_DB=owui
    bash daily_active_users.sh --days 3 >/tmp/daily.out 2>&1; echo "daily_active_users exit=$? ($(grep -c "example.com" /tmp/daily.out)명 표시)"
    bash chat_audit_report.sh --detail 10 --days 3 >/tmp/audit.out 2>&1; echo "chat_audit_report exit=$? (본문 줄 $(grep -c "업그레이드 검사" /tmp/audit.out))"
    bash cleanup_chats.sh --days 0 >/tmp/dry.out 2>&1; echo "cleanup_chats dry-run exit=$? ($(grep -c "DRY-RUN" /tmp/dry.out))"
    echo yes | bash cleanup_chats.sh --days 0 --execute >/tmp/clean.out 2>&1; echo "cleanup_chats execute exit=$?"' > "$LOGS/ops.log" 2>&1
  echo "남은 chat=$(psql_q 'select count(*) from chat') 주인 없는 메시지=$(psql_q 'select count(*) from chat_message m where not exists (select 1 from chat c where c.id=m.chat_id)') 주인 없는 보기 상태=$(psql_q 'select count(*) from chat_view_state v where not exists (select 1 from chat c where c.id=v.chat_id)')" >> "$LOGS/ops.log"
  sed 's/^/  ops: /' "$LOGS/ops.log" | tee -a "$SUMMARY"
  expect "ops: 스크립트 4회 모두 exit=0, 본문 표시, 실행 뒤 남은 chat 0·주인 없는 행 0" sh -c "[ \$(grep -c 'exit=0' '$LOGS/ops.log') = 4 ] && ! grep -q '본문 줄 0)' '$LOGS/ops.log' && grep -q '남은 chat=0 주인 없는 메시지=0 주인 없는 보기 상태=0' '$LOGS/ops.log'"
  rmc owui-verify-new; pg_down
}

step_api() {
  note "api: 단일 세션·세션 연장·비밀번호 정책·API 키 / DISABLE_ADMIN"
  rmc owui-verify-api owui-verify-noadm
  docker run -d --name owui-verify-api -p 8203:8080 "${COMMON_ENV[@]}" "$NEW" >/dev/null
  docker run -d --name owui-verify-noadm -p 8204:8080 "${COMMON_ENV[@]}" -e DISABLE_ADMIN=true "$NEW" >/dev/null
  wait_http 8203; wait_http 8204
  py "$HERE/api_test.py" http://localhost:8203 > "$LOGS/api.log"; record api "$LOGS/api.log"
  py "$HERE/api_test.py" http://localhost:8204 admin_disabled > "$LOGS/api-disable-admin.log"; record api-disable-admin "$LOGS/api-disable-admin.log"
  rmc owui-verify-api owui-verify-noadm
}

step_restrict() {
  note "restrict: 같은 DB 의 관리자용 웹·사용자용 웹에서 관리자 계정의 내장 도구·웹소켓 접근 (DISABLE_ADMIN)"
  pg_up; rmc owui-verify-adminweb owui-verify-userweb
  docker run -d --name owui-verify-adminweb --network $NET -p 8211:8080 "${COMMON_ENV[@]}" -e DATABASE_URL=postgresql://postgres:pw@$PG:5432/owui "$NEW" >/dev/null; wait_http 8211
  docker run -d --name owui-verify-userweb --network $NET -p 8212:8080 "${COMMON_ENV[@]}" -e DISABLE_ADMIN=true -e DATABASE_URL=postgresql://postgres:pw@$PG:5432/owui "$NEW" >/dev/null; wait_http 8212
  py "$HERE/restrict_test.py" http://localhost:8211 owui-verify-adminweb http://localhost:8212 owui-verify-userweb > "$LOGS/restrict.log"; record restrict "$LOGS/restrict.log"
  rmc owui-verify-adminweb owui-verify-userweb; pg_down
}

load_one() { # load_one <이미지> <이름> <DB>
  rmc "$2"; psql_q "create database $3" postgres >/dev/null
  docker run -d --name "$2" --network $NET -p 8205:8080 "${COMMON_ENV[@]}" -e ENABLE_PASSWORD_VALIDATION=false -e OPENAI_API_BASE_URL=http://owui-verify-llm:18082/v1 \
    -e DATABASE_URL=postgresql://postgres:pw@$PG:5432/$3 "$1" >/dev/null; wait_http 8205
  # 준비: 관리자, 모두에게 열린 모델, 일반 사용자 한 명. 부하는 운영에서 쓰는 것과 같은 scripts/load_test.py 로 건다
  local t; t=$(signup_admin 8205); curl -s -o /dev/null "localhost:8205/api/models" -H "Authorization: Bearer $t"
  curl -s -o /dev/null -X POST "localhost:8205/api/v1/models/create" -H "$J" -H "Authorization: Bearer $t" \
    -d '{"id":"ok-model","name":"ok-model","meta":{},"params":{},"base_model_id":null,"is_active":true,"access_grants":[{"principal_type":"user","principal_id":"*","permission":"read"}]}'
  add_user 8205 "$t" "Load" load@example.com
  LOADTEST_PASSWORD="$PASS" python3 "$REPO/scripts/load_test.py" --base http://localhost:8205 --email load@example.com --model ok-model \
    --levels 40,100 --rounds 2 --keep-going --yes 2>&1 | grep -E '^\[chat\]|^        |^ready|^chat |^RESULT' > "$LOGS/load-$2.log"
  echo "서버 로그의 QueuePool limit / Model not found 줄 수: $(docker logs "$2" 2>&1 | grep -cE 'QueuePool limit|Model not found')" >> "$LOGS/load-$2.log"
  sed "s/^/  $2: /" "$LOGS/load-$2.log" | tee -a "$SUMMARY"; rmc "$2"
}
load_ok() { # 새 버전: 단계 줄이 4개(40건·100건 × 2회)이고 전부 정상, 로그 줄 수 0
  [ "$(grep -c '^\[chat\] concurrent' "$1")" = 4 ] && grep -q '^RESULT: ALL OK$' "$1" && grep -q '줄 수: 0$' "$1"
}
step_load() {
  note "load: 일반 사용자 동시 채팅 40건·100건 (DB 풀 기본값). 전부 200 이고 로그 줄 수가 0 이어야 한다"
  pg_up
  # 이 단계의 가짜 모델 서버는 같은 Docker 네트워크 안의 컨테이너로 띄운다(파이썬이 든 새 이미지를 빌려 쓴다).
  # PC 의 가짜 서버를 host.docker.internal 로 부르면 Docker Desktop(Mac)에서 100건 가운데 몇 건이 35~70초 늦게 닿는 일이 있어 응답 시간을 믿을 수 없다
  rmc owui-verify-llm; docker create --name owui-verify-llm --network $NET --entrypoint python3 "$NEW" /tmp/fake_llm.py >/dev/null
  docker cp "$HERE/fake_llm.py" owui-verify-llm:/tmp/fake_llm.py >/dev/null; docker start owui-verify-llm >/dev/null; sleep 3
  load_one "$NEW" owui-verify-load loadnew
  expect "load: 새 버전은 40건·100건 전부 200, 서버 로그의 QueuePool limit·Model not found 0줄" load_ok "$LOGS/load-owui-verify-load.log"
  if [ -n "$OLD" ]; then note "load: 대조 — 직전 버전에 같은 시험(0.14.0-fix1 은 여기서 30초 대기와 오류가 난다)"; load_one "$OLD" owui-verify-loadold loadold; fi
  rmc owui-verify-llm; pg_down
}

step_mask() {
  note "mask: 외부 모델 서버 오류 원문 은닉(HTTP 오류, 응답 도중 오류) / 파일 처리 실패 문구 / 옛 방식 Filter"
  rmc owui-verify-mask; docker run -d --name owui-verify-mask -p 8207:8080 "${COMMON_ENV[@]}" "$NEW" >/dev/null; wait_http 8207; signup_admin 8207 >/dev/null
  py "$HERE/mask_test.py" http://localhost:8207 owui-verify-mask > "$LOGS/mask.log"; record mask "$LOGS/mask.log"
  py "$HERE/filter_test.py" http://localhost:8207 > "$LOGS/filter.log"; record filter "$LOGS/filter.log"
  py "$HERE/file_error_test.py" http://localhost:8207 owui-verify-mask > "$LOGS/file-error.log"; record file-error "$LOGS/file-error.log"
  if [ -n "${PLAYWRIGHT_NODE_PATH:-}" ]; then
    UI=http://localhost:8207 CONTAINER=owui-verify-mask OUT="$SHOTS" node_pw stream_error.cjs > "$LOGS/stream-error.log"; record stream-error "$LOGS/stream-error.log"
  else echo "stream-error                 건너뜀   PLAYWRIGHT_NODE_PATH 가 없다" | tee -a "$SUMMARY"; FAILED=1; fi
  rmc owui-verify-mask
}

step_mail() {
  note "mail: 비밀번호 재설정(메일 API 방식)"
  mk_ui owui-m1 no "${RESET_ENV[@]}"
  py "$HERE/mailapi/api_mail_test.py" "$WORK/api.jsonl" > "$LOGS/mail.log"; record mail "$LOGS/mail.log"; rmc owui-m1
}

step_sso() {
  note "sso: 단위 테스트(이미지 안) + 통합(가짜 SSO 서버)"
  mk_ui owui-sso no "${SSO_ENV[@]}"
  docker exec -w /app/backend owui-sso python3 open_webui/test/test_sso_client.py > "$LOGS/sso-unit.log" 2>&1; record sso-unit "$LOGS/sso-unit.log"
  py "$HERE/sso/sso_test.py" "$WORK/sso.jsonl" > "$LOGS/sso.log"
  echo "RESULT pass=$(grep -c '^PASS' "$LOGS/sso.log") fail=$(grep -c '^FAIL' "$LOGS/sso.log")" >> "$LOGS/sso.log"; record sso "$LOGS/sso.log"; rmc owui-sso
}

step_archive() {
  note "archive: 보관된 계정의 SSO 로그인·비밀번호 재설정 차단"
  mk_ui owui-sso no "${SSO_ENV[@]}" "${RESET_ENV[@]}" -e PASSWORD_RESET_RESEND_INTERVAL=5
  py "$HERE/archive_test.py" http://localhost:3999 "$WORK/api.jsonl" owui-sso > "$LOGS/archive.log"; record archive "$LOGS/archive.log"; rmc owui-sso
}

step_ui() {
  note "ui: 타이머·세션·SSO·재설정 화면 (Playwright)"
  mk_ui owui-sso yes "${SSO_ENV[@]}" "${RESET_ENV[@]}" -e PASSWORD_RESET_RESEND_INTERVAL=5
  UI=http://localhost:3999 API=http://localhost:3999 OUT="$SHOTS" TAG=verify node_pw timer_shots.cjs > "$LOGS/ui-timer-place.log"
  echo "RESULT pass=$(grep -c '^PASS' "$LOGS/ui-timer-place.log") fail=$(grep -c '^FAIL' "$LOGS/ui-timer-place.log")" >> "$LOGS/ui-timer-place.log"; record ui-timer-place "$LOGS/ui-timer-place.log"
  UI=http://localhost:3999 OUT="$SHOTS" node_pw canvas_probe.cjs > "$LOGS/ui-timer-editors.log"
  echo "RESULT pass=$(grep -c '^PASS' "$LOGS/ui-timer-editors.log") fail=$(grep -c '^FAIL' "$LOGS/ui-timer-editors.log")" >> "$LOGS/ui-timer-editors.log"; record ui-timer-editors "$LOGS/ui-timer-editors.log"
  UI=http://localhost:3999 OUT="$SHOTS" node_pw timer_ui.cjs > "$LOGS/ui-timer.log"; record ui-timer "$LOGS/ui-timer.log"
  UI=http://localhost:3999 OUT="$SHOTS" node_pw timer_settings.cjs > "$LOGS/ui-timer-settings.log"; record ui-timer-settings "$LOGS/ui-timer-settings.log"
  UI=http://localhost:3999 API=http://localhost:3999 node_pw session_shift.cjs > "$LOGS/ui-clock-shift.log"; record ui-clock-shift "$LOGS/ui-clock-shift.log"
  UI=http://localhost:3999 API=http://localhost:3999 OUT="$SHOTS" node_pw timer_long.cjs > "$LOGS/ui-timer-long.log"; record ui-timer-long "$LOGS/ui-timer-long.log"
  UI=http://localhost:3999 API=http://localhost:3999 OUT="$SHOTS" node_pw sso_stale.cjs > "$LOGS/ui-sso-stale.log"; record ui-sso-stale "$LOGS/ui-sso-stale.log"
  # 계정 없는 사번의 안내에는 가입 링크가 나와야 하므로 신규 가입을 켠다(토큰 수명도 3분으로 되돌린다)
  py "$HERE/admin_config.py" http://localhost:3999 ENABLE_SIGNUP=true JWT_EXPIRES_IN=3m > "$LOGS/ui-admin-config.log"
  BASE=http://localhost:3999 OUT="$SHOTS" node_pw sso_noaccount.cjs > "$LOGS/ui-sso-noaccount.log"; record ui-sso-noaccount "$LOGS/ui-sso-noaccount.log"
  BASE=http://localhost:3999 OUT="$SHOTS" node_pw sso_ui.cjs > "$LOGS/ui-sso-entry.log"; record ui-sso-entry "$LOGS/ui-sso-entry.log"
  # 재설정 화면은 요청 한도가 깨끗한 새 서버에서 본다
  mk_ui owui-sso yes "${SSO_ENV[@]}" "${RESET_ENV[@]}" -e PASSWORD_RESET_RESEND_INTERVAL=5
  BASE=http://localhost:3999 MODE=employee APILOG="$WORK/api.jsonl" OUT="$SHOTS" node_pw reset_panel.cjs > "$LOGS/ui-reset.log"; record ui-reset "$LOGS/ui-reset.log"
  rmc owui-sso
}

step_uimisc() {
  note "uimisc: 이용 동의 모달(설정 창 위에 뜨는지 포함), 기능 토글의 모든 입구 (Playwright)"
  rmc owui-def owui-off
  docker run -d --name owui-def -p 3994:8080 -e WEBUI_SECRET_KEY=testkey -e OFFLINE_MODE=true -e ENABLE_OLLAMA_API=false -e ENABLE_CHANNELS=true "$NEW" >/dev/null
  docker run -d --name owui-off -p 3993:8080 -e WEBUI_SECRET_KEY=testkey -e OFFLINE_MODE=true -e ENABLE_OLLAMA_API=false -e ENABLE_CHANNELS=true -e ENABLE_WEBPAGE_ATTACHMENT=false -e ENABLE_USER_PERSONAL_INFO=false -e ENABLE_IMAGE_CAPTURE=false "$NEW" >/dev/null
  for p in 3994 3993; do wait_http $p; t=$(signup_admin $p); add_user $p "$t" "User A" usera@example.com; done
  BASE=http://localhost:3994 OFF=http://localhost:3993 OUT="$SHOTS" node_pw ui_misc.cjs > "$LOGS/ui-misc.log"; record ui-misc "$LOGS/ui-misc.log"
  rmc owui-def owui-off
}

step_offline() {
  note "offline: 네트워크를 끊은 컨테이너에서 기동·가입·업로드·임베딩 (기본 임베딩 모델)"
  rmc owui-verify-nonet; docker run -d --name owui-verify-nonet --network none -e WEBUI_SECRET_KEY=testkey "$NEW" >/dev/null
  for _ in $(seq 1 200); do [ "$(docker inspect -f '{{.State.Health.Status}}' owui-verify-nonet 2>/dev/null)" = healthy ] && break; sleep 3; done
  docker cp "$HERE/offline_check.py" owui-verify-nonet:/tmp/offline_check.py
  docker exec owui-verify-nonet python3 /tmp/offline_check.py > "$LOGS/offline.log" 2>&1
  { echo "image: $(docker exec owui-verify-nonet sh -c 'echo hash=$WEBUI_BUILD_HASH; id -u; grep -m1 version /app/package.json')" | tr '\n' ' '; echo; } >> "$LOGS/offline.log"
  sed 's/^/  offline: /' "$LOGS/offline.log" | tee -a "$SUMMARY"; rmc owui-verify-nonet
  expect "offline: 가입·로그인·업로드·임베딩·검색이 모두 된다" sh -c "grep -q 'signup 200' '$LOGS/offline.log' && grep -q \"'status': 'completed'\" '$LOGS/offline.log' && grep -q 'kb add (embedding) 200 ok' '$LOGS/offline.log' && grep -q 'query 200' '$LOGS/offline.log'"
}

ALL="upgrade api restrict load mask mail sso archive ui uimisc offline"
case "$STEP" in
  all) start_fakes; for s in $ALL; do "step_$s"; done; stop_fakes ;;
  upgrade|api|restrict|load|mask|mail|sso|archive|ui|uimisc|offline) start_fakes; "step_$STEP"; stop_fakes ;;
  *) echo "모르는 단계: $STEP"; exit 2 ;;
esac
echo; echo "===== 요약 ($NEW) ====="; cat "$SUMMARY"
if [ "$FAILED" = 0 ]; then echo "전체: 통과"; else echo "전체: !! 실패 또는 건너뛴 단계가 있다"; fi
exit "$FAILED"
