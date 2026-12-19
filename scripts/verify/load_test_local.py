# -*- coding: utf-8 -*-
"""로컬 부하 테스트의 동시 채팅 부분. load_test_local.sh 가 부른다(시험용으로 새로 띄운 서버 전용 — 계정과 모델을 만든다).

사용: python3 load_test_local.py <BASE> <웹 컨테이너> <PG 컨테이너> <DB 이름> <동시 건수들(쉼표). 비우면 준비만>

새 DB 서버(첫 가입자가 관리자)에 일반 사용자 40명과 모두에게 열린 모델 하나를 만들고,
동시 건수를 올려 가며 일반 사용자 토큰으로 채팅을 한꺼번에 보낸다. 단계마다 다음을 찍는다.
  - 응답 분포: 정상 / 'Model not found' / 그 외, 응답 시간 범위
  - 시험 중 DB 연결 수의 최댓값(pg_stat_activity)과 그중 'idle in transaction' 의 최댓값
  - 그 단계에서 늘어난 서버 로그 줄 수: 채팅 처리부 경고, 권한 검사 경고, 연결 풀 초과
모델은 처음부터 끝까지 등록돼 있고 권한도 바뀌지 않는다. 그런데도 'Model not found' 가 나오면 원인은 모델이 아니다."""
import collections, subprocess, sys, threading, time, warnings
warnings.filterwarnings("ignore")
import requests  # noqa: E402

BASE, WEB, PG, DB = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3], sys.argv[4]
LEVELS = [int(x) for x in sys.argv[5].split(",") if x]
PASS, N, MODEL = "Vk7!pQz92m", 40, "ok-model"
CHAT = {"model": MODEL, "messages": [{"role": "user", "content": "hi"}], "stream": False}
LOG_PATTERNS = [
    ("채팅 처리부 경고", "Error processing chat metadata: Model not found"),
    ("권한 검사 경고", "reason=model_unregistered"),
    ("연결 풀 초과", "QueuePool limit"),
]


def post(path, token=None, timeout=200, **kw):
    return requests.post(BASE + path, headers={"Authorization": "Bearer " + token} if token else {}, timeout=timeout, **kw)


def log_counts():
    out = subprocess.run(["docker", "logs", WEB], capture_output=True, text=True, errors="replace")
    text = out.stdout + out.stderr
    return [text.count(p) for _, p in LOG_PATTERNS], text


def db_connections():
    q = "select count(*), count(*) filter (where state = 'idle in transaction') from pg_stat_activity where datname = '%s'" % DB
    out = subprocess.run(["docker", "exec", PG, "psql", "-U", "postgres", "-d", "postgres", "-Atc", q], capture_output=True, text=True)
    try:
        total, idle_tx = out.stdout.strip().split("|")
        return int(total), int(idle_tx)
    except ValueError:
        return 0, 0


# ── 준비: 관리자, 모두에게 열린 모델, 일반 사용자 40명
r = post("/api/v1/auths/signup", json={"name": "Admin", "email": "adm@example.com", "password": PASS})
if r.status_code != 200:
    r = post("/api/v1/auths/signin", json={"email": "adm@example.com", "password": PASS})
A = r.json()["token"]
requests.get(BASE + "/api/models", headers={"Authorization": "Bearer " + A}, timeout=60)
post("/api/v1/models/create", A, json={"id": MODEL, "name": MODEL, "meta": {}, "params": {}, "base_model_id": None, "is_active": True,
                                         "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}]})
tokens = []
for i in range(N):
    email = "load%d@example.com" % i
    post("/api/v1/auths/add", A, json={"name": "L%d" % i, "email": email, "password": PASS, "role": "user"})
    tokens.append(post("/api/v1/auths/signin", json={"email": email, "password": PASS}).json()["token"])
r = post("/api/chat/completions", tokens[0], json=CHAT)
print("준비: 일반 사용자 1명이 혼자 보낸 채팅 → HTTP %s %s" % (r.status_code, "정상" if r.status_code == 200 else r.text[:120]))
if r.status_code != 200:
    print("RESULT setup_failed=1 mnf=0 pool=0 other=1 first=-")
    sys.exit(0)

total_mnf = total_other = 0
first_level = "-"
sample = None
before, _ = log_counts()
for K in LEVELS:
    barrier = threading.Barrier(K)
    out = [None] * K
    peak = [0, 0]
    running = [True]

    def sampler():
        while running[0]:
            t, i = db_connections()
            peak[0], peak[1] = max(peak[0], t), max(peak[1], i)
            time.sleep(0.3)

    def one(i):
        barrier.wait()
        t0 = time.time()
        try:
            r = post("/api/chat/completions", tokens[i % N], json=CHAT)
            kind = "ok" if r.status_code == 200 else ("mnf" if "Model not found" in r.text else "other")
            out[i] = (kind, r.status_code, r.text[:100], time.time() - t0)
        except Exception as e:
            out[i] = ("other", 0, type(e).__name__, time.time() - t0)

    s = threading.Thread(target=sampler)
    s.start()
    th = [threading.Thread(target=one, args=(i,)) for i in range(K)]
    [t.start() for t in th]
    [t.join() for t in th]
    running[0] = False
    s.join()

    kinds = collections.Counter(o[0] for o in out)
    times = [o[3] for o in out]
    after, _ = log_counts()
    delta = [a - b for a, b in zip(after, before)]
    before = after
    print("동시 %3d건 | 정상 %3d | Model not found %3d | 그 외 %3d | 응답 %.1f~%.1f초 | DB 연결 최대 %d (그중 트랜잭션을 연 채 대기 %d) | 로그: %s"
          % (K, kinds["ok"], kinds["mnf"], kinds["other"], min(times), max(times), peak[0], peak[1],
             ", ".join("%s %d" % (name, d) for (name, _), d in zip(LOG_PATTERNS, delta))))
    for kind, n in collections.Counter((o[1], o[2]) for o in out if o[0] != "ok").most_common(3):
        print("            실패 응답 %d건: HTTP %s %s" % (n, kind[0], kind[1]))
    total_mnf += kinds["mnf"]
    total_other += kinds["other"]
    if kinds["mnf"] and first_level == "-":
        first_level = str(K)
        sample = next(o for o in out if o[0] == "mnf")

    # 다음 단계가 앞 단계의 여파를 받지 않게, 혼자 보낸 채팅이 다시 정상이 될 때까지 기다린다
    t0 = time.time()
    while time.time() - t0 < 180:
        try:
            if post("/api/chat/completions", tokens[0], timeout=100, json=CHAT).status_code == 200:
                break
        except Exception:
            pass
        time.sleep(2)
    waited = time.time() - t0
    if waited > 3:
        print("            (혼자 보낸 채팅이 다시 정상이 되기까지 %.0f초)" % waited)
        before, _ = log_counts()

final, text = log_counts()
print("서버 로그 누계: " + ", ".join("%s %d줄" % (name, c) for (name, _), c in zip(LOG_PATTERNS, final)))
for _, p in LOG_PATTERNS:
    line = next((ln for ln in text.splitlines() if p in ln), None)
    if line:
        print("  로그 예: " + line.strip()[:230])
if sample:
    print("  응답 예: HTTP %s %s" % (sample[1], sample[2]))
print("RESULT mnf=%d pool=%d other=%d first=%s" % (total_mnf, final[2], total_other, first_level))
