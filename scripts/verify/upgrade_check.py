# -*- coding: utf-8 -*-
"""직전 fix 버전 상태의 DB 를 새 이미지로 올린 뒤의 검사 (현재 내용: 0.14.0-fix1 → 0.14.1-fix1).

"버전 고유 검사"로 표시한 줄은 그 버전의 마이그레이션이 한 일을 본다 — 다음 이식에서는 새 버전의 마이그레이션에 맞춰 바꾼다.
 사용: python3 upgrade_check.py <BASE> <seed.json> <pg 컨테이너>"""
import json
import subprocess
import sys
import warnings

warnings.filterwarnings("ignore")
import os  # noqa: E402

import requests  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _expect import expected_head, expected_version  # noqa: E402

EXPECT_HEAD, EXPECT_VERSION = expected_head(), expected_version()

BASE, SEED, PG = sys.argv[1].rstrip("/"), json.load(open(sys.argv[2])), sys.argv[3]
PASS = "Vk7!pQz92m"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (" " + str(detail) if detail else ""))


def sql(q):
    return subprocess.run(["docker", "exec", PG, "psql", "-U", "postgres", "-d", "owui", "-Atc", q], capture_output=True, text=True).stdout.strip()


def get(path, token):
    return requests.get(BASE + path, headers={"Authorization": "Bearer " + token}, timeout=60)


# ---- DB
check("alembic head 는 새 merge 리비전 하나", sql("select version_num from alembic_version") == EXPECT_HEAD, sql("select version_num from alembic_version"))
tables = sql("select string_agg(table_name, ',' order by table_name) from information_schema.tables where table_schema='public'").split(",")
# ---- 버전 고유 검사 (0.14.1): 신규 테이블, auth.active → user.archived_at, pinned_note → resource_pin
check("0.14.1 신규 테이블 생성(canvas, artifact, resource_pin, note_link)", all(t in tables for t in ("canvas", "artifact", "resource_pin", "note_link")), [t for t in tables if t.startswith(("canvas", "artifact", "resource_pin", "note_"))])
check("auth.active 컬럼 삭제, user.archived_at 추가", sql("select count(*) from information_schema.columns where table_name='auth' and column_name='active'") == "0" and sql("select count(*) from information_schema.columns where table_name='user' and column_name in ('archived_at','archived_by')") == "2")
check("고정한 노트가 resource_pin 으로 이전되고 pinned_note 는 삭제", sql("select count(*) from resource_pin where resource_type='note'") == "1" and sql("select to_regclass('public.pinned_note') is null") == "t")
arch = sql("select email from \"user\" where archived_at is not null order by email")
check("비활성(active=false)이던 계정만 보관으로 전환", arch == "gone@example.com", arch)
r = requests.post(BASE + "/api/v1/auths/signin", json={"email": "gone@example.com", "password": PASS}, timeout=60)
check("보관된 계정은 로그인 거절", r.status_code in (400, 401, 403), "(%s %s)" % (r.status_code, r.text[:80]))
check("auth.token_jti 유지", sql("select count(*) from information_schema.columns where table_name='auth' and column_name in ('token_jti','session_stamp','mfa')") == "3")
check("건수 유지: user 4 / chat 3 / chat_message 6", sql('select count(*) from "user"') == "4" and sql("select count(*) from chat") == "3" and sql("select count(*) from chat_message") == "6", "(%s/%s/%s)" % (sql('select count(*) from "user"'), sql("select count(*) from chat"), sql("select count(*) from chat_message")))
cfg = dict(line.split("|", 1) for line in sql("select key, value from config where key in ('auth.jwt_expiry','ui.enable_webpage_attachment','ui.default_user_role','chat.delete.enable')").splitlines())
check("config 행 보존", cfg.get("auth.jwt_expiry") == '"3m"' and cfg.get("ui.enable_webpage_attachment") == "false" and cfg.get("ui.default_user_role") == '"user"', cfg)
key_row = sql("select left(key, 3), length(key) from api_key")
check("API 키는 해시로 저장돼 있다", key_row and not key_row.startswith("sk-"), key_row)
auto = sql("select data from automation")
check("자동화 데이터 유지", "오늘 할 일" in auto, auto[:140])

# ---- API
r = requests.post(BASE + "/api/v1/auths/signin", json={"email": "usera@example.com", "password": PASS}, timeout=60)
check("기존 계정 로그인", r.status_code == 200 and r.json().get("token"), r.status_code)
U = r.json()["token"]
r = get("/api/v1/chats/?page=1", U)
titles = [c.get("title") for c in r.json()] if r.status_code == 200 else []
check("기존 대화 3건이 목록에 보인다", len([t for t in titles if t and t.startswith("이관 검사 대화")]) == 3, titles)
r = get("/api/v1/chats/" + SEED["chat_ids"][0], U)
body = json.dumps(r.json(), ensure_ascii=False) if r.status_code == 200 else ""
check("기존 대화의 본문이 보인다", "업그레이드 검사 답변 0" in body and "업그레이드 검사 질문 0" in body, "(%s, %d자)" % (r.status_code, len(body)))
r = get("/api/v1/chats/", SEED["api_key"])
check("이전에 발급한 API 키가 계속 동작", r.status_code == 200, r.status_code)
A = requests.post(BASE + "/api/v1/auths/signin", json={"email": "adm@example.com", "password": PASS}, timeout=60).json()["token"]
r = get("/api/v1/automations/" + SEED["automation_id"], A)
a = r.json() if r.status_code == 200 else {}
check("기존 자동화 조회(새 형식)", r.status_code == 200 and (a.get("data") or {}).get("action", {}).get("prompt") == "오늘 할 일을 요약해 줘", "(%s %s)" % (r.status_code, json.dumps(a.get("data"), ensure_ascii=False)[:160]))
c = get("/api/config", A).json()
check("버전이 package.json 과 같고, jwt_expires_in 은 DB 값(180)", c.get("version") == EXPECT_VERSION and c.get("features", {}).get("jwt_expires_in") == "180.0", (c.get("version"), c.get("features", {}).get("jwt_expires_in")))
check("DB 에 꺼 둔 토글(enable_webpage_attachment=false)이 그대로 내려온다", c.get("features", {}).get("enable_webpage_attachment") is False)

fail = results.count(False)
print("\nRESULT pass=%d fail=%d" % (len(results) - fail, fail))
sys.exit(1 if fail else 0)
