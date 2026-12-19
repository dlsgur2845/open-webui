#!/bin/bash
# 로컬 부하 테스트. 개발 PC 에 시험용 서버(PostgreSQL + 가짜 모델 서버 + 웹)를 컨테이너로 따로 띄워 동시 채팅을 보낸다.
# 채팅의 'Model not found' 를 재현하고, 원인이 DB 연결 풀임을 설정을 바꿔 가며 보인다.
# Docker 가 필요한 까닭: 시험용 서버를 새로 띄웠다 지우기 때문이다. 운영 서버·운영 데이터에는 닿지 않는다.
# 이미 돌고 있는 서버(운영)에 부하를 걸려면 이것이 아니라 scripts/load_test.py 를 쓴다.
#
#   scripts/verify/load_test_local.sh [문제가 난 이미지] [고친 이미지]
#       기본: ax/open-webui:0.14.0-fix1  ax/open-webui:0.14.1-fix1
#
# 경우(CASES 로 고를 수 있다. 기본은 전부, 이 순서):
#   base    문제가 난 이미지, DB 풀 기본값(5+10, 대기 30초)            → 재현돼야 한다
#   shrink  같은 이미지, 풀을 2개로 줄이고 대기 5초                   → 동시 몇 건만으로 재현돼야 한다(풀 크기가 문턱을 정한다)
#   share   같은 이미지, DATABASE_ENABLE_SESSION_SHARING=true          → 나오지 않아야 한다
#   pool    같은 이미지, DATABASE_POOL_SIZE=30 + MAX_OVERFLOW=30       → 나오지 않아야 한다
#   new     고친 이미지, DB 풀 기본값                                  → 나오지 않아야 한다
#   tool-old  운영용 스크립트(scripts/load_test.py)를 문제가 난 이미지의 컨테이너 안에서 돌린다 → 실패를 잡아내고, DB 행 수가 그대로여야 한다
#   tool-new  같은 것을 고친 이미지에서                                → 전부 정상이고, DB 행 수가 그대로여야 한다
# 환경변수: LEVELS="10,20,30,40,60"(동시 건수)  SHRINK_LEVELS="1,2,3,5"  CASES="base shrink share pool new tool-old tool-new"
#           TOOL_LEVELS="10,40,60"  TOOL_SCENARIOS="chat,models,session,chats,open"
# 결과는 $OWUI_VERIFY_WORK(기본 /tmp/owui-verify)/loadtest 에 남는다. 기대와 다르면 종료 코드 1.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OLD="${1:-ax/open-webui:0.14.0-fix1}"; NEW="${2:-ax/open-webui:0.14.1-fix1}"
LEVELS="${LEVELS:-10,20,30,40,60}"; SHRINK_LEVELS="${SHRINK_LEVELS:-1,2,3,5}"
CASES="${CASES:-base shrink share pool new tool-old tool-new}"
TOOL_LEVELS="${TOOL_LEVELS:-10,40,60}"; TOOL_SCENARIOS="${TOOL_SCENARIOS:-chat,models,session,chats,open}"
WORK="${OWUI_VERIFY_WORK:-/tmp/owui-verify}/loadtest"; mkdir -p "$WORK"
NET=owui-loadtest; PG=owui-loadtest-pg; WEB=owui-loadtest-web; LLM=owui-loadtest-llm; PORT=8215
SUMMARY="$WORK/summary.txt"; : > "$SUMMARY"
FAILED=0

# 토큰 수명은 시험보다 길게 둔다(운영의 짧은 만료는 이 문제와 관계가 없다).
# 가짜 모델 서버(fake_llm.py)는 같은 Docker 네트워크 안의 컨테이너로 띄운다. PC 에 띄우고 host.docker.internal 로 부르면
# Docker Desktop(Mac)에서 동시 100건 가운데 몇 건이 35~70초 늦게 모델 서버에 닿는 일이 있어(50회에 5회꼴, 응답은 정상)
# 제품의 지연으로 잘못 읽힌다. 네트워크 안에 두면 50회 5,000건에서 한 번도 나오지 않았다.
ENVS=(-e WEBUI_SECRET_KEY=localtestkey -e JWT_EXPIRES_IN=2h -e ENABLE_PASSWORD_VALIDATION=false
  -e OPENAI_API_BASE_URL=http://$LLM:18082/v1 -e OPENAI_API_KEY=sk-x -e ENABLE_OLLAMA_API=false
  -e OFFLINE_MODE=true -e RAG_EMBEDDING_ENGINE=openai -e GLOBAL_LOG_LEVEL=INFO)

cleanup() { docker rm -f $WEB $PG $LLM >/dev/null 2>&1; docker network rm $NET >/dev/null 2>&1; }
trap cleanup EXIT

docker rm -f $WEB $PG $LLM >/dev/null 2>&1; docker network create $NET >/dev/null 2>&1
# 가짜 모델 서버: 파이썬이 든 이미지가 필요해 시험할 웹 이미지를 빌려 쓴다(진입점만 python3 로 바꾼다)
LLM_IMAGE="$OLD"; docker image inspect "$LLM_IMAGE" >/dev/null 2>&1 || LLM_IMAGE="$NEW"
docker create --name $LLM --network $NET --entrypoint python3 "$LLM_IMAGE" /tmp/fake_llm.py 2>&1 >/dev/null | grep -v "requested image's platform"
docker cp "$HERE/fake_llm.py" $LLM:/tmp/fake_llm.py >/dev/null && docker start $LLM >/dev/null
for _ in $(seq 1 60); do docker exec $LLM python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:18082/v1/models', timeout=3)" >/dev/null 2>&1 && break; sleep 1; done
docker exec $LLM python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:18082/v1/models', timeout=3)" >/dev/null 2>&1 || { echo "!! 가짜 모델 서버가 뜨지 않았다"; exit 1; }
docker run -d --name $PG --network $NET -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=owui postgres:18-alpine >/dev/null
for _ in $(seq 1 60); do docker exec $PG pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done; sleep 2

# start_web <DB 이름> <이미지> [추가 docker 옵션...] : 새 DB 로 웹 컨테이너를 띄운다. 뜨지 않으면 1
start_web() {
  local db=$1 image=$2 code=000; shift 2
  docker rm -f $WEB >/dev/null 2>&1
  docker exec $PG psql -U postgres -d postgres -Atc "create database $db" >/dev/null
  docker run -d --name $WEB --network $NET -p $PORT:8080 "${ENVS[@]}" -e DATABASE_URL=postgresql://postgres:pw@$PG:5432/$db "$@" "$image" 2>&1 >/dev/null | grep -v "requested image's platform"
  for _ in $(seq 1 200); do code=$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:$PORT/health"); [ "$code" = 200 ] && break; sleep 3; done
  [ "$code" = 200 ]
}
# row_counts <DB 이름> : 모든 테이블의 행 수(테이블 이름 순)
row_counts() {
  docker exec $PG psql -U postgres -d "$1" -Atc "select format('select %L, count(*) from %I;', tablename, tablename) from pg_tables where schemaname = 'public' order by 1" \
    | docker exec -i $PG psql -U postgres -d "$1" -At
}

# run_case <이름> <기대: repro|clean> <이미지> <동시 건수들> <설명> [추가 docker 옵션...]
run_case() {
  local key=$1 want=$2 image=$3 levels=$4 title=$5; shift 5
  local db="lt_$key" log="$WORK/$key.log"
  echo; echo "== [$key] $title"; echo "   이미지 $image   추가 설정: ${*:-없음}"
  if ! start_web "$db" "$image" "$@"; then echo "   !! 서버가 뜨지 않았다"; printf '%-8s %-8s %s\n' "$key" '!! 실패' "서버가 뜨지 않았다" >> "$SUMMARY"; FAILED=1; return; fi
  python3 "$HERE/load_test_local.py" "http://localhost:$PORT" $WEB $PG "$db" "$levels" 2>&1 | grep -v -i -E "NotOpenSSLWarning|warnings.warn" | tee "$log" | sed 's/^/   /'
  docker logs $WEB > "$WORK/$key.server.log" 2>&1; docker rm -f $WEB >/dev/null 2>&1

  local res mnf pool other first verdict=ok
  res=$(grep '^RESULT' "$log"); mnf=$(echo "$res" | sed -n 's/.*mnf=\([0-9]*\).*/\1/p'); pool=$(echo "$res" | sed -n 's/.*pool=\([0-9]*\).*/\1/p')
  other=$(echo "$res" | sed -n 's/.*other=\([0-9]*\).*/\1/p'); first=$(echo "$res" | sed -n 's/.*first=\([0-9-]*\).*/\1/p')
  if [ "$want" = repro ]; then
    # 재현: 'Model not found' 응답이 있어야 한다. 연결 풀 초과 로그는 참고로만 센다 —
    # 모델 조회가 DB 오류를 삼키므로, 실패한 요청이 전부 모델 조회에서 막히면 이 로그는 한 줄도 남지 않는다
    [ "${mnf:-0}" -gt 0 ] || verdict='!! 실패'
    printf '%-8s %-8s %s\n' "$key" "$verdict" "재현 기대 — Model not found ${mnf:-?}건(동시 ${first:-?}건부터), 연결 풀 초과 로그 ${pool:-?}줄, 그 외 실패 ${other:-?}건 | $title" >> "$SUMMARY"
  else
    { [ "${mnf:-1}" = 0 ] && [ "${pool:-1}" = 0 ] && [ "${other:-1}" = 0 ]; } || verdict='!! 실패'
    printf '%-8s %-8s %s\n' "$key" "$verdict" "정상 기대 — Model not found ${mnf:-?}건, 연결 풀 초과 로그 ${pool:-?}줄, 그 외 실패 ${other:-?}건 | $title" >> "$SUMMARY"
  fi
  [ "$verdict" = ok ] || FAILED=1
}

# run_tool <이름> <기대: repro|clean> <이미지> <설명> : 운영용 스크립트(scripts/load_test.py)를 웹 컨테이너 안에서 돌려 본다
run_tool() {
  local key=$1 want=$2 image=$3 title=$4
  local db="lt_${key//-/_}" log="$WORK/$key.log" rc verdict=ok same
  echo; echo "== [$key] $title"; echo "   이미지 $image   시나리오 $TOOL_SCENARIOS   동시 건수 $TOOL_LEVELS"
  if ! start_web "$db" "$image"; then echo "   !! 서버가 뜨지 않았다"; printf '%-8s %-8s %s\n' "$key" '!! 실패' "서버가 뜨지 않았다" >> "$SUMMARY"; FAILED=1; return; fi
  # 계정·모델만 만든다(동시 건수를 비워 주면 준비만 한다). 시험 계정은 일반 사용자 load0@example.com
  python3 "$HERE/load_test_local.py" "http://localhost:$PORT" $WEB $PG "$db" "" 2>&1 | grep -v -i -E "NotOpenSSLWarning|warnings.warn" | grep '^준비' | sed 's/^/   /'
  row_counts "$db" > "$WORK/$key.rows-before.txt"
  docker cp "$HERE/../load_test.py" $WEB:/tmp/load_test.py >/dev/null
  docker exec -e LOADTEST_PASSWORD='Vk7!pQz92m' $WEB python3 /tmp/load_test.py --base http://localhost:8080 --email load0@example.com --model ok-model \
    --scenarios "$TOOL_SCENARIOS" --levels "$TOOL_LEVELS" --keep-going --yes > "$log" 2>&1; rc=$?
  sed 's/^/   /' "$log"
  row_counts "$db" > "$WORK/$key.rows-after.txt"
  docker logs $WEB > "$WORK/$key.server.log" 2>&1; docker rm -f $WEB >/dev/null 2>&1
  if [ "$(wc -l < "$WORK/$key.rows-before.txt" | tr -d ' ')" -lt 10 ]; then same="!! DB 행 수를 세지 못했다"; verdict='!! 실패'
  elif diff -q "$WORK/$key.rows-before.txt" "$WORK/$key.rows-after.txt" >/dev/null; then same="DB 행 수 그대로($(wc -l < "$WORK/$key.rows-after.txt" | tr -d ' ')개 테이블)"; else same="!! DB 행 수가 달라졌다: $(diff "$WORK/$key.rows-before.txt" "$WORK/$key.rows-after.txt" | grep '^[<>]' | tr '\n' ' ')"; verdict='!! 실패'; fi
  if [ "$want" = repro ]; then [ "$rc" = 1 ] || verdict='!! 실패'; else [ "$rc" = 0 ] || verdict='!! 실패'; fi
  printf '%-8s %-8s %s\n' "$key" "$verdict" "$([ "$want" = repro ] && echo '실패를 잡아내야 한다' || echo '전부 정상이어야 한다') — 종료 코드 $rc, $same | $title" >> "$SUMMARY"
  grep -A8 '^===== 요약' "$log" | grep -v '=====' | sed "s/^/           /" >> "$SUMMARY"
  [ "$verdict" = ok ] || FAILED=1
}

for c in $CASES; do
  case "$c" in
    base)   run_case base   repro "$OLD" "$LEVELS"        "문제가 난 이미지, DB 풀 기본값" ;;
    shrink) run_case shrink repro "$OLD" "$SHRINK_LEVELS" "같은 이미지, 풀 2개·대기 5초" -e DATABASE_POOL_SIZE=2 -e DATABASE_POOL_MAX_OVERFLOW=0 -e DATABASE_POOL_TIMEOUT=5 ;;
    share)  run_case share  clean "$OLD" "$LEVELS"        "같은 이미지, 세션 공유 켬" -e DATABASE_ENABLE_SESSION_SHARING=true ;;
    pool)   run_case pool   clean "$OLD" "$LEVELS"        "같은 이미지, 풀 30+30" -e DATABASE_POOL_SIZE=30 -e DATABASE_POOL_MAX_OVERFLOW=30 ;;
    new)    run_case new    clean "$NEW" "$LEVELS"        "고친 이미지, DB 풀 기본값" ;;
    tool-old) run_tool tool-old repro "$OLD" "운영용 스크립트를 문제가 난 이미지에서(DB 풀 기본값)" ;;
    tool-new) run_tool tool-new clean "$NEW" "운영용 스크립트를 고친 이미지에서(DB 풀 기본값)" ;;
    *) echo "모르는 경우: $c"; FAILED=1 ;;
  esac
done

echo; echo "===== 요약 ====="; cat "$SUMMARY"
if [ "$FAILED" = 0 ]; then echo "전체: 기대대로"; else echo "전체: !! 기대와 다른 경우가 있다"; fi
exit "$FAILED"
