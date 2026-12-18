# -*- coding: utf-8 -*-
"""가짜 SSO 서버가 쓰는 참조 구현.

암호화 식을 여기에 다시 적지 않는다 — 단일 기준은 backend/open_webui/test/test_sso_client.py 의 `_ref_*`
(상대 시스템의 참조 구현 사본)이고, 이 파일은 그 함수들을 그대로 불러올 뿐이다.
"""
import importlib.util
import os

_TEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "backend", "open_webui", "test", "test_sso_client.py")


def _load():
    src = open(_TEST, encoding="utf-8").read()
    start, end = src.index("def _ref_to_byte"), src.index("def _random_dates")
    # 테스트 파일은 open_webui 패키지를 import 하므로 통째로 불러오지 않고, 참조 구현 구간과 그 앞의 표준 라이브러리 import 만 실행한다
    head = "\n".join(l for l in src[:start].splitlines() if l.startswith(("import ", "from ")) and "open_webui" not in l and "unittest" not in l)
    ns = {}
    exec(compile(head + "\n\n" + src[start:end], _TEST, "exec"), ns)
    return ns


_ns = _load()
make_inst_code = _ns["_ref_make_inst_code"]
encrypt = _ns["_ref_encrypt"]
decrypt = _ns["_ref_decrypt"]
