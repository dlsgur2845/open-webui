# 네트워크를 끊은 컨테이너 안에서 실행: 가입·로그인·파일 업로드·임베딩(지식 베이스 추가)까지 되는지 본다
import json
import time
import urllib.error
import urllib.request

B = "http://localhost:8080"


def call(method, path, data=None, token=None, raw=None, ctype="application/json"):
    h = {}
    if token:
        h["Authorization"] = "Bearer " + token
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = ctype
    if raw is not None:
        body = raw
        h["Content-Type"] = ctype
    req = urllib.request.Request(B + path, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300].decode("utf-8", "replace")


st, r = call("POST", "/api/v1/auths/signup", {"name": "Admin", "email": "adm@example.com", "password": "Vk7!pQz92m"})
print("signup", st)
st, r = call("POST", "/api/v1/auths/signin", {"email": "adm@example.com", "password": "Vk7!pQz92m"})
print("signin", st)
tok = r["token"]
bnd = "----x"
content = ("오프라인 임베딩 확인용 문서입니다. " * 40).encode()
raw = (
    ('--%s\r\nContent-Disposition: form-data; name="file"; filename="offline.txt"\r\nContent-Type: text/plain\r\n\r\n' % bnd).encode()
    + content
    + ("\r\n--%s--\r\n" % bnd).encode()
)
t0 = time.time()
st, r = call("POST", "/api/v1/files/", token=tok, raw=raw, ctype="multipart/form-data; boundary=" + bnd)
print("upload", st, (r.get("data") or {}).get("status") if isinstance(r, dict) else r, "%.1fs" % (time.time() - t0))
fid = r.get("id") if isinstance(r, dict) else None
if fid:
    s = None
    for i in range(90):
        st, s = call("GET", "/api/v1/files/%s/process/status" % fid, token=tok)
        if isinstance(s, dict) and s.get("status") in ("completed", "failed"):
            break
        time.sleep(2)
    print("process status", st, s, "%.1fs" % (time.time() - t0))
    st, kb = call("POST", "/api/v1/knowledge/create", {"name": "오프라인", "description": "x"}, tok)
    print("kb create", st, kb if st != 200 else "")
    if st == 200:
        t1 = time.time()
        st, a = call("POST", "/api/v1/knowledge/%s/file/add" % kb["id"], {"file_id": fid}, tok)
        print("kb add (embedding)", st, str(a)[:160] if st != 200 else "ok", "%.1fs" % (time.time() - t1))
        st, q = call("POST", "/api/v1/retrieval/query/collection", {"collection_names": [kb["id"]], "query": "오프라인 임베딩", "k": 1}, tok)
        docs = (q.get("documents") or [[]])[0] if isinstance(q, dict) else q
        print("query", st, str(docs)[:80])
