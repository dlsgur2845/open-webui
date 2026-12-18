# -*- coding: utf-8 -*-
"""호스트에서 미리 빌드한 프런트(./build)를 그대로 쓰는 Dockerfile 변형을 만든다.

프런트 빌드는 Node 힙을 12GB 까지 쓰므로 Docker VM 메모리가 작으면 컨테이너 안 빌드가 실패한다
(CUSTOMIZATIONS 문서 §4.1). 그럴 때:

    H=$(git rev-parse --short HEAD)
    APP_BUILD_HASH=$H APP_BUILD_CHANNEL=unknown npm run build      # 호스트에서 프런트 빌드
    git status --short static                                       # pyodide-lock.json 이 바뀌었으면 되돌리고 다시 확인
    python3 scripts/prebuilt_dockerfile.py /tmp/Dockerfile.prebuilt
    docker build --platform linux/amd64 -f /tmp/Dockerfile.prebuilt --build-arg BUILD_HASH=$H -t ax/open-webui:<버전> .

원본 Dockerfile 에서 프런트 스테이지의 `npm ci` 와 `npm run build` 두 덩어리만 뺀다. 업스트림이 그 부분을 바꾸면
아래 문자열이 맞지 않아 멈추므로(조용히 다른 것을 만들지 않는다), 그때 이 파일을 새 Dockerfile 에 맞춘다.
"""
import io
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else None
if not OUT:
    sys.exit("사용: python3 scripts/prebuilt_dockerfile.py <만들 파일 경로>")

src = io.open(os.path.join(REPO, "Dockerfile"), encoding="utf-8").read()
NPM_CI = """# to store git revision in build
RUN apk add --no-cache git

COPY package.json package-lock.json ./
# the frontend build never uses onnxruntime-node's CUDA binaries
RUN ONNXRUNTIME_NODE_INSTALL_CUDA=skip npm ci --force

"""
NPM_BUILD = """ENV APP_BUILD_HASH=${BUILD_HASH}
ENV APP_BUILD_CHANNEL=${BUILD_CHANNEL}
RUN npm run build && \\
    if [ "$USE_SLIM" = "true" ]; then find build -type f -name '*.map' -delete; fi
"""
for name, block in (("npm ci", NPM_CI), ("npm run build", NPM_BUILD)):
    if src.count(block) != 1:
        sys.exit("Dockerfile 의 '%s' 부분이 예상과 다르다 — 이 스크립트를 새 Dockerfile 에 맞출 것" % name)
if not os.path.isfile(os.path.join(REPO, "build", "index.html")):
    sys.exit("./build 가 없다 — 먼저 호스트에서 npm run build 를 돌릴 것")
out = src.replace(NPM_CI, "# 호스트에서 미리 빌드한 프런트(./build)를 그대로 쓴다 — Docker VM 메모리로는 컨테이너 안 빌드가 안 된다\n").replace(NPM_BUILD, "")
io.open(OUT, "w", encoding="utf-8").write(out)
print("written", OUT)
