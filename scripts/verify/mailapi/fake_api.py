# 검증용 가짜 메일 API (파이썬 3.9). 받은 요청을 JSON 줄로 기록한다.
#   POST /mail          → 200 {"result":"SUCCESS"}
#   POST /mail-500      → 500, 받은 본문을 그대로 되돌려 준다(응답을 로그에 남길 때 코드가 가려지는지 확인용)
#   POST /mail-200fail  → 200 {"result":"FAIL", ...본문 되돌림}
import json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

OUT = sys.argv[1]


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0))
        raw = self.rfile.read(n) if n else b''
        ctype = self.headers.get('Content-Type', '')
        url = urlsplit(self.path)
        if 'json' in ctype:
            source, params = 'json', json.loads(raw.decode('utf-8'))
        elif raw:
            source, params = 'form', {k: v[0] for k, v in parse_qs(raw.decode('utf-8'), keep_blank_values=True).items()}
        else:
            source, params = 'query', {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        with open(OUT, 'a') as f:
            f.write(json.dumps({'t': time.strftime('%H:%M:%S'), 'path': url.path, 'source': source, 'content_type': ctype,
                                'header': self.headers.get('X-Probe'), 'raw_ascii_only': all(b < 128 for b in raw), 'params': params},
                               ensure_ascii=False) + '\n')
        echo = params.get('body', '')
        if url.path == '/mail-500':
            code, body = 500, {'error': 'internal', 'echo': echo}
        elif url.path == '/mail-200fail':
            code, body = 200, {'result': 'FAIL', 'echo': echo}
        else:
            code, body = 200, {'result': 'SUCCESS'}
        b = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type', 'application/json; charset=UTF-8')
        self.send_header('Content-Length', str(len(b))); self.send_header('Connection', 'close'); self.end_headers(); self.wfile.write(b)
        self.close_connection = True


ThreadingHTTPServer(('0.0.0.0', 18090), H).serve_forever()
