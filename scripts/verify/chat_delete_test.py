# -*- coding: utf-8 -*-
"""대화 자동 삭제(models/chats.py::delete_chats_older_than) 검사. 사용: python3 chat_delete_test.py <seed.json> <pg 컨테이너> <앱 컨테이너> [DB=owui]

seed_old.py 가 만든 대화 가운데 하나를 400일 전으로 돌리고, 그 대화와 최근 대화에 각각 내부 하위 채팅
(meta.internal=true, meta.parent_chat_id=<부모>)을 붙인 뒤 365일 기준으로 삭제를 돌린다.
기대: 오래된 대화와 그 하위 채팅만 삭제(2건), 최근 대화의 하위 채팅은 유지, 주인 없는 메시지 0건.
"""
import json
import subprocess
import sys
import time

SEED, PG, APP = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3]
DB = sys.argv[4] if len(sys.argv) > 4 else "owui"
res = []


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name, detail)


def sql(q):
    out = subprocess.run(["docker", "exec", PG, "psql", "-U", "postgres", "-d", DB, "-Atc", q], capture_output=True, text=True)
    return out.stdout.strip()


old, new = SEED["chat_ids"][0], SEED["chat_ids"][1]
user = sql("select user_id from chat where id='%s'" % old)
now = int(time.time())
ago = now - 400 * 86400
sql("update chat set updated_at=%d, created_at=%d where id='%s'" % (ago, ago, old))
for cid, parent in (("child-old", old), ("child-new", new)):
    meta = json.dumps({"internal": True, "parent_chat_id": parent})
    sql("insert into chat (id,user_id,title,chat,created_at,updated_at,archived,pinned,meta) values ('%s','%s','내부 하위','{}',%d,%d,false,false,'%s')" % (cid, user, now, now, meta))
    sql("insert into chat_message (id,chat_id,user_id,role,content,created_at,updated_at) values ('m-%s','%s','%s','assistant','\"x\"',%d,%d)" % (cid, cid, user, now, now))
check("준비: 하위 채팅 2건과 그 메시지가 들어갔다", sql("select count(*) from chat where id in ('child-old','child-new')") == "2" and sql("select count(*) from chat_message where chat_id in ('child-old','child-new')") == "2")
before = int(sql("select count(*) from chat"))

code = "import asyncio\nfrom open_webui.models.chats import Chats\nprint('DELETED', asyncio.run(Chats.delete_chats_older_than(365)))\n"
out = subprocess.run(["docker", "exec", APP, "python3", "-c", code], capture_output=True, text=True)
deleted = [l for l in (out.stdout + out.stderr).splitlines() if l.startswith("DELETED")]
check("오래된 대화와 그 내부 하위 채팅만 삭제(2건)", deleted == ["DELETED 2"], "(%s)" % (deleted or out.stderr[-200:]))
left = sql("select string_agg(id, ',' order by id) from chat where id in ('%s','%s','child-old','child-new')" % (old, new)).split(",")
check("최근 대화와 그 하위 채팅은 남는다", sorted(left) == sorted([new, "child-new"]), "(%s)" % left)
check("전체 건수가 2 줄었다", int(sql("select count(*) from chat")) == before - 2)
check("주인 없는 메시지 0건", sql("select count(*) from chat_message m where not exists (select 1 from chat c where c.id=m.chat_id)") == "0")
check("주인 없는 보기 상태·공유 0건", sql("select (select count(*) from chat_view_state v where not exists (select 1 from chat c where c.id=v.chat_id)) + (select count(*) from shared_chat s where not exists (select 1 from chat c where c.id=s.chat_id))") == "0")

fail = res.count(False)
print("\nRESULT pass=%d fail=%d" % (len(res) - fail, fail))
sys.exit(1 if fail else 0)
