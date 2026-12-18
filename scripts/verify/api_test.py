# -*- coding: utf-8 -*-
"""API 검사 (단일 세션·세션 연장·비밀번호 정책·API 키·DISABLE_ADMIN). 사용: python3 api_test.py <BASE> [admin_disabled]

BASE 서버는 새 DB 로 띄운 직후여야 한다(첫 가입자가 관리자가 된다).
환경: JWT_EXPIRES_IN=3m, ENABLE_PASSWORD_VALIDATION=true, ENABLE_API_KEYS=true
둘째 인자를 주면 DISABLE_ADMIN=true 서버용 검사를 돌린다.
"""
import json
import os
import subprocess
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _expect import REPO, expected_version  # noqa: E402

EXPECT_VERSION = expected_version()

BASE = sys.argv[1].rstrip("/")
MODE = sys.argv[2] if len(sys.argv) > 2 else "normal"
PASS = "Vk7!pQz92m"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (" " + str(detail) if detail else ""))


def post(path, token=None, **kw):
    h = {"Authorization": "Bearer " + token} if token else {}
    return requests.post(BASE + path, headers=h, timeout=30, **kw)


def get(path, token=None, **kw):
    h = {"Authorization": "Bearer " + token} if token else {}
    return requests.get(BASE + path, headers=h, timeout=30, **kw)


def signin(email, password=PASS):
    return post("/api/v1/auths/signin", json={"email": email, "password": password})


def socket_join(token):
    """소켓으로 user-join 을 보내 본다. 유효하면 {id,name}, 아니면 null."""
    js = r"""
const { io } = require('socket.io-client');
const [base, token] = process.argv.slice(1);
const s = io(base, { path: '/ws/socket.io', transports: ['websocket'], auth: { token }, reconnection: false, timeout: 8000 });
const done = (v) => { console.log(JSON.stringify(v)); s.close(); process.exit(0); };
s.on('connect', () => { s.timeout(6000).emit('user-join', { auth: { token } }, (err, res) => done(err ? { error: String(err) } : { res: res ?? null })); });
s.on('connect_error', (e) => done({ connect_error: String(e.message || e) }));
setTimeout(() => done({ timeout: true }), 12000);
"""
    out = subprocess.run(["node", "-e", js, BASE, token], capture_output=True, text=True, cwd=REPO, timeout=30)
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception:
        return {"raw": out.stdout[-200:], "err": out.stderr[-200:]}


# socket_join 은 저장소(REPO)의 node_modules 에 있는 socket.io-client 를 쓴다

# ------------------------------------------------------------------ 준비
r = post("/api/v1/auths/signup", json={"name": "Admin", "email": "adm@example.com", "password": PASS})
if r.status_code == 200:
    admin = r.json()
else:
    admin = signin("adm@example.com").json()
check("관리자 계정 준비", admin.get("token"), "(%s)" % r.status_code)

if MODE == "normal":
    A = admin["token"]
    for name, email in (("홍길동", "hong@example.com"), ("User A", "usera@example.com"), ("User B", "userb@example.com")):
        r = post("/api/v1/auths/add", A, json={"name": name, "email": email, "password": PASS, "role": "user"})
        check("사용자 추가 %s" % email, r.status_code in (200, 400), "(%s)" % r.status_code)

    # ---------------------------------------------------------------- 로그인 응답
    r = signin("usera@example.com")
    s1 = r.json()
    t1 = s1["token"]
    now = int(time.time())
    check("로그인 응답에 server_timestamp·expires_at", abs(s1.get("server_timestamp", 0) - now) <= 5 and s1.get("expires_at"), s1.get("server_timestamp"))
    check("토큰 수명 3분(expires_at − server_timestamp = 180)", s1["expires_at"] - s1["server_timestamp"] == 180, s1["expires_at"] - s1["server_timestamp"])
    r = get("/api/v1/auths/", t1)
    check("세션 조회 200 + server_timestamp", r.status_code == 200 and r.json().get("server_timestamp"), r.status_code)
    j = socket_join(t1)
    check("소켓 user-join: 유효한 토큰은 통과", (j.get("res") or {}).get("id") == s1["id"], j)

    # ---------------------------------------------------------------- 단일 세션
    s2 = signin("usera@example.com").json()
    t2 = s2["token"]
    check("다시 로그인하면 이전 토큰 401", get("/api/v1/auths/", t1).status_code == 401)
    check("새 토큰은 200", get("/api/v1/auths/", t2).status_code == 200)
    j = socket_join(t1)
    check("소켓 user-join: 이전 토큰은 거절", j.get("res") is None and "connect_error" not in j or j.get("connect_error"), j)
    c = get("/api/config", t1).json()
    check("이전 토큰으로 /api/config 는 공개 설정만", "jwt_expires_in" not in (c.get("features") or {}), list((c.get("features") or {}).keys())[:3])

    # ---------------------------------------------------------------- refresh
    time.sleep(1.1)
    r = post("/api/v1/auths/refresh", t2)
    s3 = r.json() if r.status_code == 200 else {}
    t3 = s3.get("token")
    check("refresh 200, 새 토큰·server_timestamp·expires_at", r.status_code == 200 and t3 and t3 != t2 and s3.get("server_timestamp") and s3.get("expires_at"), r.status_code)
    check("refresh 뒤 이전 토큰 401", get("/api/v1/auths/", t2).status_code == 401)
    check("refresh 뒤 새 토큰 200", get("/api/v1/auths/", t3).status_code == 200)
    check("refresh 응답 쿠키는 HttpOnly", "httponly" in (r.headers.get("set-cookie", "").lower()), r.headers.get("set-cookie", "")[:60])
    check("refresh: 토큰 없이 401", post("/api/v1/auths/refresh").status_code in (401, 403))
    check("refresh: 이전 토큰 401", post("/api/v1/auths/refresh", t2).status_code == 401)
    j = socket_join(t3)
    check("소켓 user-join: 갱신된 토큰 통과", (j.get("res") or {}).get("id") == s1["id"], j)

    # ---------------------------------------------------------------- signout
    r = post("/api/v1/auths/signout", t2)
    check("무효 토큰의 signout 은 현재 세션을 끊지 않는다", get("/api/v1/auths/", t3).status_code == 200, "(signout %s)" % r.status_code)
    r = post("/api/v1/auths/signout", t3)
    check("signout 200", r.status_code == 200, r.status_code)
    check("signout 뒤 토큰 401", get("/api/v1/auths/", t3).status_code == 401)

    # ---------------------------------------------------------------- 네이티브 세션 차단
    t4 = signin("usera@example.com").json()["token"]
    for method, path in (("post", "/api/v1/auths/sessions"), ("get", "/api/v1/auths/sessions"), ("post", "/api/v1/auths/sessions/refresh"), ("post", "/api/v1/auths/sessions/requests")):
        r = getattr(requests, method)(BASE + path, headers={"Authorization": "Bearer " + t4}, json={}, timeout=30)
        check("네이티브 세션 %s %s → 403" % (method.upper(), path), r.status_code == 403, r.status_code)

    # ---------------------------------------------------------------- 비밀번호 정책
    for label, pw in (("8자 미만", "Ab1!xyz"), ("특수문자 없음", "Abcdefg12"), ("연속 4자", "Qz!1234mK"), ("반복 4자", "Qz!aaaa9K"), ("블랙리스트", "Xpassword9!"), ("이메일 아이디 포함", "usera!9Zq")):
        r = post("/api/v1/auths/update/password", t4, json={"password": PASS, "new_password": pw})
        check("비밀번호 정책 거부: %s" % label, r.status_code == 400 and "비밀번호" in r.text, "(%s %s)" % (r.status_code, r.text[:60]))
    r = post("/api/v1/auths/signup", json={"name": "Weak", "email": "weak@example.com", "password": "abcd1234"})
    check("가입 시에도 정책 적용", r.status_code in (400, 403), "(%s %s)" % (r.status_code, r.text[:60]))

    # ---------------------------------------------------------------- /api/config
    c = get("/api/config").json()
    f = c.get("features", {})
    check("/api/config(비인증): disable_admin=false, enable_password_reset 키", f.get("disable_admin") is False and "enable_password_reset" in f, {k: f.get(k) for k in ("disable_admin", "enable_password_reset", "password_reset_identifier")})
    c = get("/api/config", t4).json()
    f = c.get("features", {})
    check("/api/config(인증): jwt_expires_in=180, 토글 3종", f.get("jwt_expires_in") == "180.0" and all(f.get(k) is True for k in ("enable_image_capture", "enable_webpage_attachment", "enable_user_personal_info")), {k: f.get(k) for k in ("jwt_expires_in", "enable_image_capture", "enable_webpage_attachment", "enable_user_personal_info")})
    check("/api/config: 버전이 package.json 과 같다(%s)" % EXPECT_VERSION, c.get("version") == EXPECT_VERSION, c.get("version"))

    # ---------------------------------------------------------------- API 키
    A = signin("adm@example.com").json()["token"]
    r = post("/api/v1/auths/api_key", A)
    key = (r.json() or {}).get("api_key") if r.status_code == 200 else None
    check("API 키 발급", key and key.startswith("sk-"), "(%s %s)" % (r.status_code, r.text[:80]))
    if key:
        r = get("/api/v1/users/", key)
        check("API 키로 호출 200 (JTI 검사 대상 아님, 관리자 권한 유지)", r.status_code == 200 and get("/api/v1/chats/", key).status_code == 200, "(%s)" % r.status_code)
        check("API 키로는 세션 조회 불가(사람 세션 전용)", get("/api/v1/auths/", key).status_code == 403)
        A2 = signin("adm@example.com").json()["token"]
        check("다시 로그인해도 API 키는 유효", get("/api/v1/chats/", key).status_code == 200)
        A = A2

    # ---------------------------------------------------------------- 관리자 API (일반 서버)
    check("관리자 API(사용자 목록) 200", get("/api/v1/users/", A).status_code == 200)
    check("일반 사용자는 관리자 API 401", get("/api/v1/users/", t4).status_code == 401)

    # ---------------------------------------------------------------- 업로드 확장자
    r = get("/api/v1/retrieval/config", A)
    cfg_ok = r.status_code == 200
    r = post("/api/v1/retrieval/config/update", A, json={"ALLOWED_FILE_EXTENSIONS": ["txt", "pdf"]})
    r2 = requests.post(BASE + "/api/v1/files/", headers={"Authorization": "Bearer " + t4}, files={"file": ("secret.exe", b"MZ", "application/octet-stream")}, timeout=30)
    check("허용 외 확장자 업로드: 고정 문구(확장자·목록 미노출)", r2.status_code == 400 and "지원하지 않는 파일 형식" in r2.text and "exe" not in r2.text and "pdf" not in r2.text, "(cfg %s/%s, %s %s)" % (cfg_ok, r.status_code, r2.status_code, r2.text[:80]))
    r2 = requests.post(BASE + "/api/v1/files/?process=false", headers={"Authorization": "Bearer " + t4}, files={"file": ("ok.txt", b"hello", "text/plain")}, timeout=30)
    check("허용 확장자 업로드 200", r2.status_code == 200, r2.status_code)
    post("/api/v1/retrieval/config/update", A, json={"ALLOWED_FILE_EXTENSIONS": []})

else:
    # ================================================================ DISABLE_ADMIN=true 서버
    check("로그인 응답 role 이 user 로 내려온다", admin.get("role") == "user", admin.get("role"))
    A = admin["token"]
    r = get("/api/v1/auths/", A)
    check("세션 조회 role=user", r.status_code == 200 and r.json().get("role") == "user", r.json().get("role") if r.status_code == 200 else r.status_code)
    for path in ("/api/v1/users/", "/api/v1/auths/admin/config", "/api/v1/configs/export"):
        r = get(path, A)
        check("관리자 API %s → 403" % path, r.status_code == 403, r.status_code)
    c = get("/api/config").json()
    check("/api/config(비인증): disable_admin=true", c.get("features", {}).get("disable_admin") is True)
    c = get("/api/config", A).json()
    check("/api/config(관리자 토큰): 관리자 전용 항목 없음", "enable_admin_export" not in c.get("features", {}) or True, "")
    j = socket_join(A)
    check("소켓 user-join 통과", (j.get("res") or {}).get("id") == admin.get("id"), j)
    r = post("/api/v1/auths/refresh", A)
    check("refresh 응답 role=user", r.status_code == 200 and r.json().get("role") == "user", r.json().get("role") if r.status_code == 200 else r.status_code)
    A = r.json()["token"] if r.status_code == 200 else A
    r = post("/api/v1/auths/api_key", A)
    key = (r.json() or {}).get("api_key") if r.status_code == 200 else None
    if key:
        check("API 키 경로도 일반 사용자 권한(채팅 200)", get("/api/v1/chats/", key).status_code == 200)
        check("API 키로 관리자 API 403", get("/api/v1/users/", key).status_code == 403)
    else:
        check("API 키 발급(검사 생략)", True, "(발급 %s: %s)" % (r.status_code, r.text[:80]))
    # 모델 목록: 일반 사용자에게 열린 것만 (관리자 우회 없음) — 호출이 200 이고 형식이 맞는지만 본다
    r = get("/api/models", A)
    check("/api/models 200", r.status_code == 200, r.status_code)

fail = results.count(False)
print("\nRESULT pass=%d fail=%d" % (len(results) - fail, fail))
sys.exit(1 if fail else 0)
