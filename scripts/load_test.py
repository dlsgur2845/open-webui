#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""동시 접속 부하 테스트. 이미 돌고 있는 서버(운영 포함)를 겨냥한다.

파이썬 표준 라이브러리만 쓴다. 서버에 닿는 PC 에서 돌리거나, 웹 컨테이너 안에 복사해 돌린다:

    docker cp scripts/load_test.py <웹 컨테이너>:/tmp/load_test.py
    docker exec -it -e LOADTEST_PASSWORD='<시험 계정 비밀번호>' <웹 컨테이너> \\
        python3 /tmp/load_test.py --base http://localhost:8080 --email <시험 계정> --model <모델 id>

하는 일: 동시 건수를 단계별로 올려 가며 요청을 한꺼번에 보내고, 단계마다 성공·실패와 응답 시간을 찍는다.
실패가 나오면 거기서 멈춘다(--keep-going 을 주면 끝까지 간다).

데이터: 아무것도 만들거나 지우지 않는다. 조회와, 대화로 저장되지 않는 채팅 요청만 보낸다.
        바뀌는 것은 시험 계정의 로그인 세션뿐이다(--email 로 로그인하면 그 계정의 다른 브라우저 세션이 끊긴다).
주의:   실패가 나는 단계에서는 같은 서버를 쓰는 실제 사용자도 수십 초 멈추거나 오류를 볼 수 있다.
        chat 시나리오는 실제 모델 서버를 부른다(짧은 질문, 응답 길이 제한).

인증(하나만): --email + 비밀번호(환경변수 LOADTEST_PASSWORD, 없으면 물어본다)  — 일반 사용자 시험 계정을 쓸 것
              환경변수 LOADTEST_TOKEN  — 이미 가진 토큰이나 API 키

시나리오(--scenarios, 쉼표로 여러 개. 기본 chat):
    chat     채팅 한 건 (POST /api/chat/completions). 'Model not found' 가 나던 경로
    models   모델 목록 (GET /api/models). 화면을 열 때와 모델 선택 창
    session  세션 확인 (GET /api/v1/auths/). 화면을 열 때와 로그아웃 타이머 갱신. API 키로는 쓸 수 없다
    chats    대화 목록 (GET /api/v1/chats/?page=1). 왼쪽 목록
    open     화면 열기 — 설정·세션·모델 목록·대화 목록을 차례로. 출근 시간에 한꺼번에 접속하는 상황
"""
import argparse, atexit, collections, getpass, json, os, ssl, sys, threading, time
import urllib.error, urllib.request

p = argparse.ArgumentParser(description="동시 접속 부하 테스트", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
p.add_argument("--base", required=True, help="서버 주소. 예: http://localhost:8080")
p.add_argument("--email", help="시험 계정 이메일(일반 사용자). 비밀번호는 LOADTEST_PASSWORD 또는 입력")
p.add_argument("--model", help="chat 시나리오에 쓸 모델 id(모델 선택 창에 보이는 모델의 id)")
p.add_argument("--scenarios", default="chat")
p.add_argument("--levels", default="5,10,20,30,40", help="동시 건수 단계. 기본 5,10,20,30,40")
p.add_argument("--rounds", type=int, default=1, help="단계마다 되풀이할 횟수")
p.add_argument("--keep-going", action="store_true", help="실패가 나와도 다음 단계로 간다")
p.add_argument("--prompt", default="hi")
p.add_argument("--max-tokens", type=int, default=8, help="chat 응답 길이 제한")
p.add_argument("--timeout", type=float, default=150, help="요청 하나의 제한 시간(초)")
p.add_argument("--recover-wait", type=int, default=300, help="실패 뒤 서버가 다시 정상이 되기를 기다리는 시간(초). 기본 300")
p.add_argument("--insecure", action="store_true", help="https 인증서를 검사하지 않는다")
p.add_argument("--yes", action="store_true", help="시작 전 확인을 건너뛴다")
args = p.parse_args()

BASE = args.base.rstrip("/")
LEVELS = [int(x) for x in args.levels.split(",") if x.strip()]
SCENARIOS = [s.strip() for s in args.scenarios.split(",") if s.strip()]
KNOWN = ("chat", "models", "session", "chats", "open")
CTX = ssl._create_unverified_context() if args.insecure else None
TOKEN = os.environ.get("LOADTEST_TOKEN", "")
SIGNIN_ERROR = ""
PASSWORD = None  # --email 로 로그인한 경우에만 채워진다(토큰이 만료되면 다시 로그인하는 데 쓴다)


def die(msg):
    print("!! " + msg)
    sys.exit(2)


def call(method, path, body=None, token=None, timeout=None):
    """(상태 코드, 본문 앞부분, 걸린 시간). 연결 실패·시간 초과는 상태 코드 0."""
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout or args.timeout, context=CTX) as r:
            return r.status, r.read(4000).decode("utf-8", "replace"), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read(4000).decode("utf-8", "replace"), time.time() - t0
    except Exception as e:  # 연결 거절, 시간 초과 등
        return 0, "%s: %s" % (type(e).__name__, e), time.time() - t0


def chat_body():
    return {"model": args.model, "messages": [{"role": "user", "content": args.prompt}], "stream": False, "max_tokens": args.max_tokens}


def run_scenario(name):
    """시나리오 한 번. (상태 코드, 본문, 걸린 시간) — open 은 여러 요청 가운데 첫 실패를, 없으면 마지막 것을 돌려준다."""
    if name == "chat":
        return call("POST", "/api/chat/completions", chat_body(), TOKEN)
    if name == "models":
        return call("GET", "/api/models", token=TOKEN)
    if name == "session":
        return call("GET", "/api/v1/auths/", token=TOKEN)
    if name == "chats":
        return call("GET", "/api/v1/chats/?page=1", token=TOKEN)
    t0 = time.time()
    last = None
    for method, path in (("GET", "/api/config"), ("GET", "/api/v1/auths/"), ("GET", "/api/models"), ("GET", "/api/v1/chats/?page=1")):
        last = call(method, path, token=TOKEN)
        if not 200 <= last[0] < 300:
            break
    return last[0], last[1], time.time() - t0


def signin():
    """--email 로 로그인해 TOKEN 을 바꾼다. 실패하면 None(이유는 SIGNIN_ERROR), 성공하면 응답(dict)."""
    global TOKEN, SIGNIN_ERROR
    st, text, _ = call("POST", "/api/v1/auths/signin", {"email": args.email, "password": PASSWORD}, timeout=60)
    if st != 200:
        SIGNIN_ERROR = "HTTP %s %s" % (st, text[:160])
        return None
    info = json.loads(text)
    TOKEN = info["token"]
    return info


def probe(name):
    """혼자 보낸 요청 한 번. 토큰이 만료돼 401 이면(시험이 토큰 수명보다 길어진 경우) 다시 로그인해 한 번 더 보낸다."""
    st, text, took = run_scenario(name)
    if st == 401 and PASSWORD and signin():
        print("        (토큰이 만료돼 다시 로그인했다)")
        st, text, took = run_scenario(name)
    return st, text, took


def classify(status, text):
    if 200 <= status < 300:
        return "정상"
    if "Model not found" in text:
        return "Model not found"
    if "QueuePool limit" in text:
        return "DB 연결 부족(본문에 표시)"
    if status == 0:
        return "연결 실패·시간 초과"
    if status in (401, 403):
        return "인증·권한(%d)" % status
    if status == 429:
        return "요청 제한(429)"
    return "HTTP %d" % status


# ── 입력 확인
for s in SCENARIOS:
    if s not in KNOWN:
        die("모르는 시나리오: %s (쓸 수 있는 것: %s)" % (s, ", ".join(KNOWN)))
if "chat" in SCENARIOS and not args.model:
    die("chat 시나리오는 --model 이 필요하다")
if not TOKEN and not args.email:
    die("--email 을 주거나 환경변수 LOADTEST_TOKEN 을 넣을 것")

st, text, _ = call("GET", "/health", timeout=20)
if st != 200:
    die("서버에 닿지 않는다: %s/health → %s %s" % (BASE, st, text[:120]))

if not TOKEN:
    PASSWORD = os.environ.get("LOADTEST_PASSWORD") or getpass.getpass("시험 계정 비밀번호: ")
    info = signin()
    if not info:
        die("로그인 실패: " + SIGNIN_ERROR)
    # 어떻게 끝나든(정상 종료, 중간에 멈춤, Ctrl-C) 이 스크립트가 받은 토큰은 로그아웃으로 무효화하고 떠난다
    atexit.register(lambda: call("POST", "/api/v1/auths/signout", token=TOKEN, timeout=20))
    print("로그인: %s (role=%s)" % (args.email, info.get("role")))
    if info.get("role") == "admin":
        print("   참고: 관리자 계정은 모델 권한 검사를 건너뛰어 일반 사용자와 결과가 다를 수 있다. 일반 사용자 계정을 권한다.")

print("대상 %s | 시나리오 %s | 동시 건수 %s | 단계마다 %d회" % (BASE, ",".join(SCENARIOS), ",".join(map(str, LEVELS)), args.rounds))
print("서버 쪽에서 같이 볼 것(다른 터미널):")
print("   docker logs -f --since 1m <웹 컨테이너> 2>&1 | grep -E 'Model not found|Model access denied|QueuePool limit'")
print("   psql: select state, count(*) from pg_stat_activity where datname = current_database() group by 1;")
if not args.yes:
    if not sys.stdin.isatty():
        die("확인을 받을 수 없다. 내용을 확인했으면 --yes 를 붙일 것")
    print("실패가 나는 단계에서는 이 서버의 실제 사용자도 수십 초 멈추거나 오류를 볼 수 있다.")
    if input("시작하려면 yes 를 입력: ").strip().lower() != "yes":
        die("취소했다")

# ── 준비: 시나리오마다 혼자 보낸 요청이 되는지
for s in SCENARIOS:
    st, text, took = probe(s)
    kind = classify(st, text)
    print("준비 [%s] 혼자 보낸 요청 → %s (%.1f초)%s" % (s, kind, took, "" if kind == "정상" else "  " + text[:160]))
    if kind != "정상":
        hint = ""
        if kind == "Model not found":
            hint = " — 혼자 보내도 바로 이 문구가 나오면 부하와 관계없이 이 계정이 그 모델을 쓸 수 없는 것이다(모델 id·권한 확인)"
        if s == "session" and st == 403:
            hint = " — API 키로는 세션 확인을 쓸 수 없다. session·open 시나리오를 빼거나 --email 로 로그인할 것"
        die("부하를 걸기 전부터 실패한다" + hint)

summary = []  # (시나리오, 단계, 종류별 건수, 최대 시간)
stopped = False
stuck = False
for s in SCENARIOS:
    if stopped:
        break
    for K in LEVELS:
        for rd in range(args.rounds):
            # 단계에 들어가기 전에 혼자 보낸 요청이 되는지 본다(토큰 만료면 여기서 다시 로그인된다)
            st, text, _ = probe(s)
            if classify(st, text) != "정상":
                print("[%s] 동시 %3d건을 보내기 전에 혼자 보낸 요청이 실패했다: %s  %s" % (s, K, classify(st, text), text.strip()[:120]))
                stuck = stopped = True
                break
            barrier = threading.Barrier(K)
            out = [None] * K

            def one(i):
                try:
                    barrier.wait(timeout=60)
                except threading.BrokenBarrierError:
                    pass
                out[i] = run_scenario(s)

            th = [threading.Thread(target=one, args=(i,), daemon=True) for i in range(K)]
            [t.start() for t in th]
            [t.join() for t in th]
            kinds = collections.Counter(classify(st, text) for st, text, _ in out)
            times = sorted(t for _, _, t in out)
            ok = kinds.get("정상", 0)
            print("[%s] 동시 %3d건%s | 정상 %3d | 실패 %3d | 응답 %.1f / %.1f / %.1f초 (최소/중간/최대)"
                  % (s, K, " (%d회째)" % (rd + 1) if args.rounds > 1 else "", ok, K - ok, times[0], times[len(times) // 2], times[-1]))
            for kind, n in kinds.most_common():
                if kind != "정상":
                    ex = next(text for st, text, _ in out if classify(st, text) == kind)
                    print("        %s %d건  예: %s" % (kind, n, ex.strip().replace("\n", " ")[:150]))
            summary.append((s, K, kinds, times[-1]))

            if ok < K:
                # 서버가 다시 정상이 될 때까지 기다린다(다음 단계가 여파를 받지 않게, 그리고 멈출 때 서버를 정상으로 두고 떠나게)
                t0 = time.time()
                recovered = False
                while time.time() - t0 < args.recover_wait:
                    st, text, _ = probe(s)
                    if classify(st, text) == "정상":
                        recovered = True
                        break
                    time.sleep(3)
                if not recovered:
                    # 회복되지 않은 서버에 부하를 더 걸지 않는다(--keep-going 이어도 멈춘다)
                    print("        !! %d초를 기다려도 혼자 보낸 요청이 정상으로 돌아오지 않았다 (마지막 응답: %s)" % (args.recover_wait, classify(st, text)))
                    print("        !! 서버 상태를 확인할 것 — 풀리지 않으면 웹 컨테이너를 재기동해야 한다")
                    stuck = True
                    stopped = True
                    break
                print("        혼자 보낸 요청이 다시 정상이 되기까지 %.0f초" % (time.time() - t0))
                if not args.keep_going:
                    print("        실패가 나와 여기서 멈춘다(끝까지 가려면 --keep-going)")
                    stopped = True
                    break
            else:
                time.sleep(1)
        if stopped:
            break

print()
print("===== 요약 =====")
failed = False
for s in SCENARIOS:
    rows = [r for r in summary if r[0] == s]
    if not rows:
        print("%-8s 돌리지 않았다(앞 시나리오에서 멈춤)" % s)
        continue
    bad = [r for r in rows if r[2].get("정상", 0) < r[1]]
    if bad:
        failed = True
        first = bad[0]
        what = ", ".join("%s %d건" % (k, n) for k, n in first[2].most_common() if k != "정상")
        print("%-8s 동시 %d건에서 처음 실패 — %s (최대 %.1f초)" % (s, first[1], what, first[3]))
    else:
        print("%-8s 동시 %d건까지 전부 정상 (최대 %.1f초)" % (s, rows[-1][1], max(r[3] for r in rows)))
if stuck:
    print("전체: !! 혼자 보낸 요청이 정상으로 돌아오지 않았다 — 지금 서버 상태를 확인할 것")
    sys.exit(3)
print("전체: " + ("!! 실패가 있었다" if failed else "전부 정상"))
sys.exit(1 if failed else 0)
