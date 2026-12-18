# -*- coding: utf-8 -*-
"""관리자 설정(인증) 값을 바꾼다. 사용: python3 admin_config.py <BASE> KEY=값 [KEY=값 ...]   (true/false 는 불리언으로)"""
import sys
import warnings

warnings.filterwarnings("ignore")
import requests  # noqa: E402

B = sys.argv[1].rstrip("/")
A = requests.post(B + "/api/v1/auths/signin", json={"email": "adm@example.com", "password": "Vk7!pQz92m"}, timeout=30).json()["token"]
H = {"Authorization": "Bearer " + A}
cfg = requests.get(B + "/api/v1/auths/admin/config", headers=H, timeout=30).json()
for pair in sys.argv[2:]:
    key, value = pair.split("=", 1)
    cfg[key] = {"true": True, "false": False}.get(value.lower(), value)
r = requests.post(B + "/api/v1/auths/admin/config", headers=H, json=cfg, timeout=30)
print("admin config", r.status_code, {p.split("=")[0]: r.json().get(p.split("=")[0]) for p in sys.argv[2:]} if r.status_code == 200 else r.text[:200])
sys.exit(0 if r.status_code == 200 else 1)
