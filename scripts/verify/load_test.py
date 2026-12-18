# -*- coding: utf-8 -*-
"""동시 채팅 시험. 사용: python3 load_test.py <BASE> <동시 건수> [반복]
새 DB 서버(첫 가입자가 관리자)에 일반 사용자 40명을 만들고, 모델을 일반 사용자에게 연 뒤, 사용자 토큰으로 채팅을 한꺼번에 보낸다."""
import collections, json, sys, threading, time, warnings
warnings.filterwarnings("ignore")
import requests  # noqa: E402

BASE, K = sys.argv[1].rstrip("/"), int(sys.argv[2])
ROUNDS = int(sys.argv[3]) if len(sys.argv) > 3 else 1
PASS, N, MODEL = "Vk7!pQz92m", 40, "ok-model"


def post(path, token=None, **kw):
    return requests.post(BASE + path, headers={"Authorization": "Bearer " + token} if token else {}, timeout=200, **kw)


r = post("/api/v1/auths/signup", json={"name": "Admin", "email": "adm@example.com", "password": PASS})
if r.status_code != 200:
    r = post("/api/v1/auths/signin", json={"email": "adm@example.com", "password": PASS})
A = r.json()["token"]
requests.get(BASE + "/api/models", headers={"Authorization": "Bearer " + A}, timeout=60)
r = post("/api/v1/models/create", A, json={"id": MODEL, "name": MODEL, "meta": {}, "params": {}, "base_model_id": None, "is_active": True,
                                             "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}]})
tokens = []
for i in range(N):
    email = "load%d@example.com" % i
    post("/api/v1/auths/add", A, json={"name": "L%d" % i, "email": email, "password": PASS, "role": "user"})
    tokens.append(post("/api/v1/auths/signin", json={"email": email, "password": PASS}).json()["token"])
r = post("/api/chat/completions", tokens[0], json={"model": MODEL, "messages": [{"role": "user", "content": "hi"}], "stream": False})
print("단건(일반 사용자):", r.status_code, r.text[:80])

for rd in range(ROUNDS):
    barrier = threading.Barrier(K)
    out = [None] * K

    def one(i):
        barrier.wait()
        t0 = time.time()
        try:
            r = post("/api/chat/completions", tokens[i % N], json={"model": MODEL, "messages": [{"role": "user", "content": "hi"}], "stream": False})
            out[i] = (r.status_code, "ok" if r.status_code == 200 else r.text[:90], time.time() - t0)
        except Exception as e:
            out[i] = (0, type(e).__name__, time.time() - t0)

    th = [threading.Thread(target=one, args=(i,)) for i in range(K)]
    [t.start() for t in th]
    [t.join() for t in th]
    c = collections.Counter((s, b) for s, b, _ in out)
    for (s, b), n in c.most_common():
        ts = [t for s2, b2, t in out if (s2, b2) == (s, b)]
        print("K=%d round%d: %dx status=%s %s  time %.1f~%.1fs" % (K, rd, n, s, b, min(ts), max(ts)))
