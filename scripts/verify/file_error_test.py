# -*- coding: utf-8 -*-
"""파일 처리 실패의 원문이 사용자에게 나가지 않는지 본다. 사용: python3 file_error_test.py <BASE> <앱 컨테이너>

서버는 RAG_EMBEDDING_ENGINE=openai + OPENAI_API_BASE_URL=가짜 모델 서버(fake_llm.py)로 떠 있어야 한다.
임베딩 요청이 실패하므로(가짜 서버는 임베딩을 받지 않는다) 파일 처리가 실패한다.
기대: 파일 상태·응답에는 고정 문구만 남고, 원문(가짜 서버의 문자열·주소)은 서버 로그에만 남는다.
사용자가 스스로 고칠 수 있는 "내용이 비어 있음"은 그대로 알려 준다.
"""
import subprocess
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

BASE, CONTAINER = sys.argv[1].rstrip("/"), sys.argv[2]
PASS = "Vk7!pQz92m"
FIXED = "파일을 처리하지 못했습니다. 관리자에게 문의하세요."
EMPTY = "내용이 비어있습니다. 텍스트나 데이터를 입력해주세요."
LEAKS = ("SECRET-LEAK", "host.docker.internal", "18082", "sk-LEAK", "internal-gpt", "embedding service", "Traceback")
res = []


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name, detail)


def clean(text):
    return not any(leak in text for leak in LEAKS)


r = requests.post(BASE + "/api/v1/auths/signup", json={"name": "Admin", "email": "adm@example.com", "password": PASS}, timeout=30)
if r.status_code != 200:
    r = requests.post(BASE + "/api/v1/auths/signin", json={"email": "adm@example.com", "password": PASS}, timeout=30)
H = {"Authorization": "Bearer " + r.json()["token"]}


def upload(name, content):
    """파일을 올리고 처리가 끝날 때까지 기다린 뒤 (업로드 응답, 최종 상태)를 돌려준다."""
    r = requests.post(BASE + "/api/v1/files/", headers=H, files={"file": (name, content, "text/plain")}, timeout=120)
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text[:200]}
    fid = body.get("id")
    status = {}
    for _ in range(60):
        if not fid:
            break
        s = requests.get(BASE + "/api/v1/files/%s/process/status" % fid, headers=H, timeout=30)
        status = s.json() if s.status_code == 200 else {"http": s.status_code, "text": s.text[:200]}
        if status.get("status") in ("completed", "failed"):
            break
        time.sleep(1)
    return r, status, fid


# 1) 임베딩 서버가 오류를 내는 경우
r, status, fid = upload("doc.txt", ("파일 처리 실패 검사용 문서입니다. " * 30).encode())
check("처리 실패로 끝난다(임베딩 요청 실패)", status.get("status") == "failed", "(%s)" % status)
check("파일 상태의 오류는 고정 문구", status.get("error") == FIXED, "(%s)" % status.get("error"))
check("업로드 응답·상태 응답에 원문이 없다", clean(r.text) and clean(str(status)), "(%s)" % r.text[:120])
if fid:
    detail = requests.get(BASE + "/api/v1/files/%s" % fid, headers=H, timeout=30)
    check("파일 조회 응답에도 원문이 없다", detail.status_code == 200 and clean(detail.text), "(%s)" % detail.status_code)

# 2) 빈 파일: 사용자가 고칠 수 있는 사유는 그대로
r, status, _ = upload("empty.txt", b"   \n")
text = r.text + str(status)
check("빈 파일은 '내용이 비어 있음'을 그대로 알려 준다", EMPTY in text and FIXED not in text, "(%s | %s)" % (r.status_code, str(status)[:120] or r.text[:120]))

time.sleep(1)
out = subprocess.run(["docker", "logs", "--since", "3m", CONTAINER], capture_output=True, text=True)
log = out.stdout + out.stderr
check("서버 로그에는 원인이 남는다(embedding service …)", "embedding service" in log.lower() and "Error processing file" in log, "(로그 %d자)" % len(log))

fail = res.count(False)
print("\nRESULT pass=%d fail=%d" % (len(res) - fail, fail))
sys.exit(1 if fail else 0)
