# -*- coding: utf-8 -*-
"""옛 방식(plain def) Filter 가 로드·실행되는지 본다(0.14.0 부터 진입 메서드는 async def 여야 하고, 옛 코드는 자동 변환된다). 사용: python3 filter_test.py <BASE>"""
import sys
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

BASE = sys.argv[1].rstrip("/")
PASS = "Vk7!pQz92m"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (" " + str(detail) if detail else ""))


A = requests.post(BASE + "/api/v1/auths/signin", json={"email": "adm@example.com", "password": PASS}, timeout=30).json()["token"]
H = {"Authorization": "Bearer " + A}

SRC = '''"""
title: Legacy Sync Filter
version: 0.1
"""
from pydantic import BaseModel


class Filter:
    class Valves(BaseModel):
        pass

    def __init__(self):
        self.valves = self.Valves()

    def inlet(self, body: dict, __user__: dict = None) -> dict:
        last = body["messages"][-1]["content"]
        if "BLOCKME" in str(last):
            raise Exception("blocked-by-legacy-filter")
        body["messages"][-1]["content"] = str(last) + " [inlet-ran]"
        return body

    def outlet(self, body: dict, __user__: dict = None) -> dict:
        return body
'''

requests.delete(BASE + "/api/v1/functions/id/legacy_sync_filter/delete", headers=H, timeout=30)
r = requests.post(BASE + "/api/v1/functions/create", headers=H, json={"id": "legacy_sync_filter", "name": "Legacy Sync Filter", "content": SRC, "meta": {"description": "plain def hooks"}}, timeout=60)
check("plain def Filter 등록(자동으로 async def 로 바뀜)", r.status_code == 200, "(%s %s)" % (r.status_code, r.text[:160]))
saved = requests.get(BASE + "/api/v1/functions/id/legacy_sync_filter", headers=H, timeout=30)
content = saved.json().get("content", "") if saved.status_code == 200 else ""
check("저장된 코드의 inlet·outlet 이 async def", "async def inlet" in content and "async def outlet" in content, content.count("async def"))
r = requests.post(BASE + "/api/v1/functions/id/legacy_sync_filter/toggle", headers=H, timeout=30)
r2 = requests.post(BASE + "/api/v1/functions/id/legacy_sync_filter/toggle/global", headers=H, timeout=30)
check("활성화 + 전역 적용", r.status_code == 200 and r2.status_code == 200, "(%s/%s)" % (r.status_code, r2.status_code))

msg = lambda t: {"model": "ok-model", "messages": [{"role": "user", "content": t}], "stream": False}
r = requests.post(BASE + "/api/chat/completions", headers=H, json=msg("hello"), timeout=60)
check("Filter 가 걸린 채로 정상 응답", r.status_code == 200 and "안녕하세요" in r.text, "(%s %s)" % (r.status_code, r.text[:100]))
r = requests.post(BASE + "/api/chat/completions", headers=H, json=msg("BLOCKME please"), timeout=60)
check("inlet 이 실행되어 요청을 막는다", r.status_code >= 400 and "blocked-by-legacy-filter" in r.text, "(%s %s)" % (r.status_code, r.text[:140]))

requests.delete(BASE + "/api/v1/functions/id/legacy_sync_filter/delete", headers=H, timeout=30)
fail = results.count(False)
print("\nRESULT pass=%d fail=%d" % (len(results) - fail, fail))
