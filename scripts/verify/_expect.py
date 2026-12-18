# -*- coding: utf-8 -*-
"""검사 스크립트가 기대값(버전, alembic head)을 저장소에서 읽어 오는 헬퍼. 버전을 올려도 스크립트를 고치지 않게 하려는 것."""
import glob
import json
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def expected_version():
    """package.json 의 version (= 브랜치 이름, 예: 0.14.1-fix1)."""
    with open(os.path.join(REPO, "package.json"), encoding="utf-8") as f:
        return json.load(f)["version"]


def expected_head():
    """마이그레이션 파일에서 head 리비전을 구한다. head 가 하나가 아니면 예외."""
    revs, downs = set(), set()
    for path in glob.glob(os.path.join(REPO, "backend", "open_webui", "migrations", "versions", "*.py")):
        with open(path, encoding="utf-8") as f:
            src = f.read()
        r = re.search(r"^revision(?::[^=]+)?\s*=\s*['\"]([^'\"]+)", src, re.M)
        d = re.search(r"^down_revision(?:[^=]*)=\s*(.+)$", src, re.M)
        if r:
            revs.add(r.group(1))
            if d:
                downs.update(re.findall(r"['\"]([0-9a-f]+)['\"]", d.group(1)))
    heads = sorted(revs - downs)
    if len(heads) != 1:
        raise RuntimeError("alembic head 가 하나가 아니다: %s" % heads)
    return heads[0]


if __name__ == "__main__":
    print(expected_version(), expected_head())
