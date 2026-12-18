# -*- coding: utf-8 -*-
"""직전 fix 버전(현재 내용: 0.14.0-fix1) 서버에 업그레이드 검사용 데이터를 넣는다.

사용: python3 seed_old.py <BASE> <결과 json> <pg 컨테이너> [DB 이름=owui]

BASE 는 새 PostgreSQL DB 로 띄운 직전 버전 서버여야 한다(첫 가입자가 관리자가 된다).
서버 환경: ENABLE_API_KEYS=true, ENABLE_PASSWORD_VALIDATION=true, ENABLE_WEBPAGE_ATTACHMENT=false
(꺼 둔 토글이 DB 행으로 남는지 upgrade_check.py 가 본다).

"버전 고유"로 표시한 부분은 다음 버전의 마이그레이션이 바꾸는 데이터를 미리 만들어 두는 것이다 —
이식할 때마다 새 버전의 마이그레이션에 맞춰 바꾼다.
"""
import json
import subprocess
import sys
import time
import uuid
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

BASE, OUT, PG = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
DB = sys.argv[4] if len(sys.argv) > 4 else "owui"
PASS = "Vk7!pQz92m"


def post(path, token=None, **kw):
    h = {"Authorization": "Bearer " + token} if token else {}
    return requests.post(BASE + path, headers=h, timeout=60, **kw)


def get(path, token=None):
    h = {"Authorization": "Bearer " + token} if token else {}
    return requests.get(BASE + path, headers=h, timeout=60)


def sql(q):
    return subprocess.run(["docker", "exec", PG, "psql", "-U", "postgres", "-d", DB, "-Atc", q], capture_output=True, text=True).stdout.strip()


r = post("/api/v1/auths/signup", json={"name": "Admin", "email": "adm@example.com", "password": PASS})
A = (r.json() if r.status_code == 200 else post("/api/v1/auths/signin", json={"email": "adm@example.com", "password": PASS}).json())["token"]
for name, email in (("홍길동", "hong@example.com"), ("User A", "usera@example.com"), ("퇴사자", "gone@example.com")):
    print("add", email, post("/api/v1/auths/add", A, json={"name": name, "email": email, "password": PASS, "role": "user"}).status_code)

U = post("/api/v1/auths/signin", json={"email": "usera@example.com", "password": PASS}).json()["token"]

chat_ids = []
for n in range(3):
    m1, m2 = str(uuid.uuid4()), str(uuid.uuid4())
    now = int(time.time())
    messages = {
        m1: {"id": m1, "parentId": None, "childrenIds": [m2], "role": "user", "content": "업그레이드 검사 질문 %d" % n, "timestamp": now, "models": ["ok-model"]},
        m2: {"id": m2, "parentId": m1, "childrenIds": [], "role": "assistant", "content": "업그레이드 검사 답변 %d — 본문 확인용" % n, "model": "ok-model", "timestamp": now, "done": True},
    }
    body = {"chat": {"title": "이관 검사 대화 %d" % n, "models": ["ok-model"], "history": {"messages": messages, "currentId": m2}, "messages": list(messages.values())}}
    r = post("/api/v1/chats/new", U, json=body)
    print("chat", r.status_code, r.text[:80] if r.status_code != 200 else r.json()["id"])
    if r.status_code == 200:
        chat_ids.append(r.json()["id"])

# API 키: 일반 사용자는 권한이 있어야 발급되므로 관리자 계정으로 만든다
r = post("/api/v1/auths/api_key", A)
api_key = r.json().get("api_key") if r.status_code == 200 else None
print("api_key", r.status_code, (api_key or r.text)[:10])
print("api key works on old:", get("/api/v1/chats/", api_key).status_code if api_key else None)

r = post(
    "/api/v1/automations/create",
    A,
    json={
        "name": "매일 요약",
        "data": {
            "triggers": [{"type": "schedule", "rrule": "DTSTART:20270101T090000\nRRULE:FREQ=DAILY"}],
            "action": {"type": "prompt", "prompt": "오늘 할 일을 요약해 줘", "model_id": "ok-model"},
        },
        "is_active": False,
    },
)
print("automation", r.status_code, r.text[:120])
auto_id = r.json().get("id") if r.status_code == 200 else None

# 관리자 설정 하나를 바꿔 DB config 행으로 남긴다
cfg = get("/api/v1/auths/admin/config", A).json()
cfg["DEFAULT_USER_ROLE"] = "user"
cfg["JWT_EXPIRES_IN"] = "3m"
print("admin config", post("/api/v1/auths/admin/config", A, json=cfg).status_code)

# ---- 버전 고유 (0.14.0 → 0.14.1): 고정한 노트(pinned_note → resource_pin), 비활성 계정(auth.active → user.archived_at)
r = post("/api/v1/notes/create", A, json={"title": "이관 검사 노트", "data": {"content": {"json": None, "html": "<p>본문</p>", "md": "본문"}}, "meta": None, "access_grants": []})
note_id = r.json().get("id") if r.status_code == 200 else None
print("note", r.status_code, "pin", post("/api/v1/notes/%s/pin" % note_id, A).status_code if note_id else None)
print("deactivate gone@example.com:", sql("update auth set active=false where id=(select id from \"user\" where email='gone@example.com') returning active"))
print("auth.active 분포:", sql("select active, count(*) from auth group by 1 order by 1").replace("\n", " "))
print("비활성 계정의 로그인(구버전):", post("/api/v1/auths/signin", json={"email": "gone@example.com", "password": PASS}).status_code)

json.dump({"chat_ids": chat_ids, "api_key": api_key, "automation_id": auto_id, "note_id": note_id}, open(OUT, "w"))
print("saved", OUT, "| alembic:", sql("select version_num from alembic_version"))
