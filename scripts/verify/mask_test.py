# -*- coding: utf-8 -*-
"""외부 모델 서버 오류 원문 은닉 검사. 사용: python3 mask_test.py <BASE> <컨테이너 이름>
서버는 OPENAI_API_BASE_URL=http://host.docker.internal:18082/v1 로 떠 있어야 한다."""
import subprocess
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

BASE, CONTAINER = sys.argv[1].rstrip("/"), sys.argv[2]
PASS = "Vk7!pQz92m"
LEAKS = ("SECRET-LEAK", "10.9.8.7", "sk-LEAK", "internal-gpt")
GENERIC = "An error occurred. Please contact the administrator."
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (" " + str(detail) if detail else ""))


def clean(text):
    return not any(x in text for x in LEAKS)


tok = requests.post(BASE + "/api/v1/auths/signin", json={"email": "adm@example.com", "password": PASS}, timeout=30).json()["token"]
H = {"Authorization": "Bearer " + tok}

r = requests.get(BASE + "/api/models", headers=H, timeout=60)
ids = [m["id"] for m in r.json().get("data", [])] if r.status_code == 200 else []
check("가짜 모델 서버의 모델이 보인다", "err-json" in ids and "ok-model" in ids, ids[:8])

msg = [{"role": "user", "content": "hi"}]
r = requests.post(BASE + "/api/chat/completions", headers=H, json={"model": "ok-model", "messages": msg, "stream": False}, timeout=60)
check("정상 모델 응답 200", r.status_code == 200 and "안녕하세요" in r.text, "(%s %s)" % (r.status_code, r.text[:80]))

for path in ("/api/chat/completions", "/openai/chat/completions"):
    for model, stream in (("err-json", False), ("err-text", False), ("err-sse", True), ("err-json", True)):
        r = requests.post(BASE + path, headers=H, json={"model": model, "messages": msg, "stream": stream}, timeout=60)
        check("%s %s stream=%s: 원문 없음" % (path, model, stream), r.status_code >= 400 and clean(r.text), "(%s %s)" % (r.status_code, r.text[:110].replace("\n", " ")))

r = requests.post(BASE + "/openai/embeddings", headers=H, json={"model": "ok-model", "input": "x"}, timeout=60)
check("/openai/embeddings 오류: 원문 없음", r.status_code >= 400 and clean(r.text), "(%s %s)" % (r.status_code, r.text[:110]))
r = requests.post(BASE + "/openai/responses", headers=H, json={"model": "ok-model", "input": "x"}, timeout=60)
check("/openai/responses 오류: 원문 없음", r.status_code >= 400 and clean(r.text), "(%s %s)" % (r.status_code, r.text[:110]))

time.sleep(1)
logs = subprocess.run(["docker", "logs", "--since", "3m", CONTAINER], capture_output=True, text=True).stdout
logs += subprocess.run(["docker", "logs", "--since", "3m", CONTAINER], capture_output=True, text=True).stderr
check("서버 로그에는 원문이 남는다", "SECRET-LEAK" in logs, "(로그 %d자)" % len(logs))

fail = results.count(False)
print("\nRESULT pass=%d fail=%d" % (len(results) - fail, fail))
sys.exit(1 if fail else 0)
