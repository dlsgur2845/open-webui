# -*- coding: utf-8 -*-
"""보관(archive)된 계정이 SSO 로그인·비밀번호 재설정에서 막히는지 본다 (0.14.1: auth.active → user.archived_at).

사용: python3 archive_test.py <BASE> <메일 API 기록 파일> <컨테이너 이름>

서버는 새 DB 에 SSO_ENABLED·PASSWORD_RESET_ENABLED·MAIL_API_URL·PASSWORD_RESET_RESEND_INTERVAL=5 로 떠 있어야 하고,
가짜 SSO(sso/fake_sso.py)·가짜 메일 API(mailapi/fake_api.py)가 돌고 있어야 한다 (mk_ui.sh 가 띄우는 구성과 같다 — 계정은 이 스크립트가 만든다).
"""
import subprocess
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

B, APILOG, CONTAINER = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
P = "Vk7!pQz92m"
res = []


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name, detail)


def post(path, token=None, **kw):
    return requests.post(B + path, headers={"Authorization": "Bearer " + token} if token else {}, timeout=30, **kw)


def get(path, token=None, **kw):
    return requests.get(B + path, headers={"Authorization": "Bearer " + token} if token else {}, timeout=30, allow_redirects=False, **kw)


def mails():
    try:
        return len(open(APILOG).read().splitlines())
    except FileNotFoundError:
        return 0


def server_log():
    out = subprocess.run(["docker", "logs", CONTAINER], capture_output=True, text=True)
    return out.stdout + out.stderr


r = post("/api/v1/auths/signup", json={"name": "Admin", "email": "adm@example.com", "password": P})
A = (r.json() if r.status_code == 200 else post("/api/v1/auths/signin", json={"email": "adm@example.com", "password": P}).json())["token"]
r = post("/api/v1/auths/add", A, json={"name": "홍길동", "email": "hong@example.com", "password": P, "role": "user"})
if r.status_code == 200:
    hid = r.json()["id"]
else:
    users = get("/api/v1/users/?query=hong@example.com", A).json()["users"]
    hid = [u for u in users if u["email"] == "hong@example.com"][0]["id"]

# 보관 전: SSO·재설정 모두 동작
r = get("/login?empno=1000002&k=K-HONG-OK")
check("보관 전 SSO 로그인 성공", r.status_code == 302 and r.headers.get("location") == "/auth" and "token=" in r.headers.get("set-cookie", ""))
tok = r.headers.get("set-cookie", "token=;").split("token=")[1].split(";")[0]
check("보관 전 그 세션으로 API 200", get("/api/v1/chats/", tok).status_code == 200)
b = mails()
post("/api/v1/auths/password/reset/request", json={"employee_no": "1000002"})
time.sleep(3)
check("보관 전 재설정 메일 발송", mails() == b + 1)

# 보관
r = post("/api/v1/users/%s/archive" % hid, A)
check("관리자가 계정 보관", r.status_code == 200 and r.json().get("archived_at"), "(%s)" % r.status_code)
check("보관 즉시 기존 세션 401", get("/api/v1/chats/", tok).status_code == 401)
r = get("/login?empno=1000002&k=K-HONG-OK")
loc = requests.utils.unquote(r.headers.get("location", ""))
check("보관된 계정의 SSO 로그인은 실패 안내, 쿠키 없음", r.status_code == 302 and loc == "/auth?error=SSO 인증에 실패했습니다." and "token=" not in r.headers.get("set-cookie", ""), "(%s)" % loc)
r = post("/api/v1/auths/signin", json={"email": "hong@example.com", "password": P})
check("보관된 계정의 비밀번호 로그인 거절", r.status_code in (400, 401, 403), "(%s)" % r.status_code)
time.sleep(6)  # 재발송 간격(5초)을 넘긴다
b = mails()
r = post("/api/v1/auths/password/reset/request", json={"employee_no": "1000002"})
time.sleep(3)
check("보관된 계정의 재설정 요청: 응답은 같고 메일은 안 나간다", r.status_code == 200 and r.json().get("status") is True and mails() == b, "(%s 메일 %d→%d)" % (r.json(), b, mails()))
log = server_log()
check("로그: SSO 는 account is not active, 재설정은 unknown or ineligible", "account is not active" in log and "unknown or ineligible account: id=1000002" in log)

# 복원
r = post("/api/v1/users/%s/restore" % hid, A)
check("복원", r.status_code == 200 and not r.json().get("archived_at"), "(%s)" % r.status_code)
r = get("/login?empno=1000002&k=K-HONG-OK")
check("복원 뒤 SSO 로그인 성공", r.status_code == 302 and r.headers.get("location") == "/auth", "(%s %s)" % (r.status_code, r.headers.get("location")))

fail = res.count(False)
print("\nRESULT pass=%d fail=%d" % (len(res) - fail, fail))
sys.exit(1 if fail else 0)
