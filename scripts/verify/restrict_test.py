# -*- coding: utf-8 -*-
"""DISABLE_ADMIN 서버에서 관리자 계정이 HTTP 밖의 경로(내장 도구, 웹소켓)로도 일반 사용자인지 본다.

사용: python3 restrict_test.py <관리자용 웹 BASE> <관리자용 웹 컨테이너> <사용자용 웹 BASE> <사용자용 웹 컨테이너>

HTTP 요청은 토큰 검증(get_token_user)에서 role 이 낮춰지지만, 내장 도구와 소켓 핸들러는 사용자를 DB 에서
다시 읽는다. 그 자리에 restrict_admin 이 빠지면 관리자 계정이 남의 캔버스·아티팩트를 볼 수 있다.
같은 DB 를 보는 두 서버에서 같은 검사를 한다: 관리자용 웹(DISABLE_ADMIN 없음)에서는 관리자가 볼 수 있어야 하고
(검사가 제대로 겨누고 있다는 뜻), 사용자용 웹(DISABLE_ADMIN=true)에서는 전부 막혀야 한다.
DB 는 새것이어야 한다(첫 가입자가 관리자). 계정과 자료는 관리자용 웹으로 만든다.
"""
import json
import os
import subprocess
import sys
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _expect import REPO  # noqa: E402

ADMINWEB, ADMIN_CONTAINER, USERWEB, USER_CONTAINER = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3].rstrip("/"), sys.argv[4]
PASS = "Vk7!pQz92m"
res = []


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name, detail)


def post(base, path, token=None, **kw):
    return requests.post(base + path, headers={"Authorization": "Bearer " + token} if token else {}, timeout=30, **kw)


def get(base, path, token=None):
    return requests.get(base + path, headers={"Authorization": "Bearer " + token} if token else {}, timeout=30)


def signin(base, email):
    return post(base, "/api/v1/auths/signin", json={"email": email, "password": PASS}).json()


SOCKET_JS = r"""
const { io } = require('socket.io-client');
const [base, token, event, payload] = process.argv.slice(1);
const s = io(base, { path: '/ws/socket.io', transports: ['websocket'], auth: { token }, reconnection: false, timeout: 8000 });
const done = (v) => { console.log(JSON.stringify(v)); s.close(); process.exit(0); };
s.on('connect', () => {
  s.timeout(6000).emit('user-join', { auth: { token } }, (err, joined) => {
    if (err || !joined) return done({ join_failed: String(err || 'rejected') });
    s.timeout(6000).emit(event, JSON.parse(payload), (err2, ack) => done(err2 ? { error: String(err2) } : { ack: ack ?? null }));
  });
});
s.on('connect_error', (e) => done({ connect_error: String(e.message || e) }));
setTimeout(() => done({ timeout: true }), 20000);
"""


def socket_emit(base, token, event, payload):
    """소켓으로 user-join 뒤 event 를 보내고 ack 값을 돌려준다(저장소의 socket.io-client 사용)."""
    out = subprocess.run(["node", "-e", SOCKET_JS, base, token, event, json.dumps(payload)], capture_output=True, text=True, cwd=REPO, timeout=40)
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception:
        return {"raw": out.stdout[-200:], "err": out.stderr[-200:]}


TOOL_CODE = """
import asyncio, json
from open_webui.tools.builtin import manage_canvas, manage_artifact
async def main():
    user = {'id': %r, 'role': %r, 'name': 'Admin', 'email': 'adm@example.com'}
    out = await %s
    print('TOOL ' + (out if isinstance(out, str) else json.dumps(out, ensure_ascii=False))[:300].replace('\\n', ' '))
asyncio.run(main())
"""


def tool(container, user_id, role, call):
    """앱 컨테이너 안에서 내장 도구를 직접 부른다(같은 환경변수 = 같은 DISABLE_ADMIN). 도구는 사용자를 DB 에서 다시 읽는다."""
    out = subprocess.run(["docker", "exec", container, "python3", "-c", TOOL_CODE % (user_id, role, call)], capture_output=True, text=True)
    lines = [line for line in out.stdout.splitlines() if line.startswith("TOOL ")]
    return lines[-1][5:] if lines else "NO OUTPUT: " + out.stderr[-300:]


# ---------------------------------------------------------------- 준비 (관리자용 웹에서)
r = post(ADMINWEB, "/api/v1/auths/signup", json={"name": "Admin", "email": "adm@example.com", "password": PASS})
A = (r.json() if r.status_code == 200 else signin(ADMINWEB, "adm@example.com"))["token"]
post(ADMINWEB, "/api/v1/auths/add", A, json={"name": "User A", "email": "usera@example.com", "password": PASS, "role": "user"})
U = signin(ADMINWEB, "usera@example.com")["token"]
r = post(ADMINWEB, "/api/v1/canvases/create", U, json={"title": "남의 캔버스", "data": {}})
canvas_id = r.json().get("id") if r.status_code == 200 else None
check("준비: 일반 사용자가 캔버스를 만든다", canvas_id, "(%s %s)" % (r.status_code, r.text[:80]))
r = post(ADMINWEB, "/api/v1/artifacts/create", U, json={"title": "남의 아티팩트", "operations": [{"op": "put", "path": "index.html", "content": "<h1>private</h1>"}]})
artifact_id = r.json().get("id") if r.status_code == 200 else None
check("준비: 일반 사용자가 아티팩트를 만든다", artifact_id, "(%s %s)" % (r.status_code, r.text[:80]))
r = post(ADMINWEB, "/api/v1/notes/create", U, json={"title": "남의 노트", "data": {"content": {"json": None, "html": "<p>private</p>", "md": "private"}}, "meta": None, "access_grants": []})
note_id = r.json().get("id") if r.status_code == 200 else None
check("준비: 일반 사용자가 노트를 만든다", note_id, "(%s)" % r.status_code)


def run_checks(web, base, container, admin_sees):
    """한 서버에서 관리자 계정으로 남의 자료에 접근해 본다. admin_sees: 그 서버에서 관리자 우회가 통해야 하는지."""
    want = "허용" if admin_sees else "거절"
    admin = signin(base, "adm@example.com")
    token = admin["token"]
    role = get(base, "/api/v1/auths/", token).json().get("role")
    check("[%s] 세션 응답의 role" % web, role == ("admin" if admin_sees else "user"), "(%s)" % role)

    # HTTP (기준선: 토큰 검증에서 이미 낮춰진다)
    for name, path in (("캔버스", "/api/v1/canvases/%s" % canvas_id), ("아티팩트", "/api/v1/artifacts/%s" % artifact_id), ("노트", "/api/v1/notes/%s" % note_id)):
        status = get(base, path, token).status_code
        check("[%s] HTTP: 관리자가 남의 %s 조회 → %s" % (web, name, want), (status == 200) == admin_sees, "(%s)" % status)

    # 웹소켓: 핸들러가 사용자를 DB 에서 다시 읽는다
    r = socket_emit(base, token, "artifact:join", {"artifact_id": artifact_id})
    check("[%s] 소켓: 관리자가 남의 아티팩트 방 입장 → %s" % (web, want), "ack" in r and bool(r["ack"]) == admin_sees, "(%s)" % r)

    # 내장 도구: 요청에 실려 오는 __user__ 의 role 은 그 서버의 세션 role 과 같다
    out = tool(container, admin["id"], role, "manage_canvas(method='view', id=%r, __user__=user, __metadata__={})" % canvas_id)
    check("[%s] 도구 manage_canvas(view): 관리자가 남의 캔버스 → %s" % (web, want), ("남의 캔버스" in out) == admin_sees and ("Access denied" in out) != admin_sees, "(%s)" % out[:110])
    out = tool(container, admin["id"], role, "manage_artifact(method='view', id=%r, path='index.html', __user__=user, __metadata__={})" % artifact_id)
    check("[%s] 도구 manage_artifact(view): 관리자가 남의 아티팩트 → %s" % (web, want), ("private" in out) == admin_sees, "(%s)" % out[:110])
    if not admin_sees:
        out = tool(container, admin["id"], role, "manage_canvas(method='delete', id=%r, __user__=user, __metadata__={})" % canvas_id)
        owner = signin(base, "usera@example.com")["token"]
        check("[%s] 도구 manage_canvas(delete): 관리자가 남의 캔버스를 지우지 못한다" % web, "Access denied" in out and get(base, "/api/v1/canvases/%s" % canvas_id, owner).status_code == 200, "(%s)" % out[:110])
        r = socket_emit(base, owner, "artifact:join", {"artifact_id": artifact_id})
        check("[%s] 소켓: 주인은 자기 아티팩트 방에 들어간다" % web, r.get("ack") is True, "(%s)" % r)


run_checks("관리자용 웹", ADMINWEB, ADMIN_CONTAINER, True)
run_checks("사용자용 웹", USERWEB, USER_CONTAINER, False)

fail = res.count(False)
print("\nRESULT pass=%d fail=%d" % (len(res) - fail, fail))
sys.exit(1 if fail else 0)
