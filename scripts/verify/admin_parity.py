# -*- coding: utf-8 -*-
"""admin_hidden.cjs(관리자 화면 비교) 전에 두 계정의 개인 자료를 같게 맞춘다. 사용: python3 admin_parity.py <BASE> <seed.json>

비교는 "관리자 계정에만 보이는 버튼·링크"를 찾는 것이라, 계정마다 다른 개인 자료가 섞이면 오탐이 난다.
seed_old.py 는 관리자에게만 고정 노트를 만들고 일반 계정에게만 대화를 만들므로: 노트는 지우고, 관리자에게도 대화 하나를 만든다
(제목은 비교에서 걸러지는 "이관 검사 대화 N" 형식).
"""
import json
import sys
import time
import uuid
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

B, SEED = sys.argv[1].rstrip("/"), json.load(open(sys.argv[2]))
A = requests.post(B + "/api/v1/auths/signin", json={"email": "adm@example.com", "password": "Vk7!pQz92m"}, timeout=30).json()["token"]
H = {"Authorization": "Bearer " + A}
if SEED.get("note_id"):
    print("delete note", requests.delete(B + "/api/v1/notes/%s/delete" % SEED["note_id"], headers=H, timeout=30).status_code)
m1, m2, now = str(uuid.uuid4()), str(uuid.uuid4()), int(time.time())
msgs = {
    m1: {"id": m1, "parentId": None, "childrenIds": [m2], "role": "user", "content": "질문", "timestamp": now, "models": ["ok-model"]},
    m2: {"id": m2, "parentId": m1, "childrenIds": [], "role": "assistant", "content": "답변", "model": "ok-model", "timestamp": now, "done": True},
}
r = requests.post(B + "/api/v1/chats/new", headers=H, timeout=30, json={"chat": {"title": "이관 검사 대화 9", "models": ["ok-model"], "history": {"messages": msgs, "currentId": m2}, "messages": list(msgs.values())}})
print("admin chat", r.status_code)
