# 검증용 가짜 SSO 서버 (파이썬 3.9). 참조 구현(ref.py)으로 요청을 풀고 응답을 암호화한다.
#   /sso          정상: k 가 맞으면 "True", 아니면 "False" 를 같은 instCode 로 암호화해 돌려준다 (선언부 앞에 빈 줄)
#   /sso-euckr    같은 동작, 본문을 EUC-KR 로 인코딩
#   /sso-plain    암호화하지 않은 "True" (받는 쪽은 실패 처리해야 한다)
#   /sso-wrongkey 다른 날의 키로 암호화한 "True"
#   /sso-html     HTML 오류 화면      /sso-500  HTTP 500      /sso-slow  6초 뒤 응답      /sso-redirect  /sso 로 넘김
import json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
import ref

OUT = sys.argv[1]
VALID = {'1000001': 'K-ADMIN-OK', '1000002': 'K-HONG-OK', '1000004': 'K-NOACCOUNT-OK', '5555555': 'K-NOSNAPSHOT-OK'}


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype='text/xml; charset=utf-8', headers=None):
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.send_header('Connection', 'close'); self.end_headers(); self.wfile.write(body); self.close_connection = True

    def do_GET(self):
        url = urlsplit(self.path); q = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        inst = ref.make_inst_code()
        dec = {}
        for name in ('empno', 'k', 'empip'):
            try: dec[name] = ref.decrypt(q.get(name, ''), inst)
            except Exception as e: dec[name] = 'ERR:%s' % e
        ok = q.get('isencrypt') == 'Y' and VALID.get(dec.get('empno')) == dec.get('k')
        with open(OUT, 'a') as f:
            f.write(json.dumps({'t': time.strftime('%H:%M:%S'), 'path': url.path, 'isencrypt': q.get('isencrypt'), 'params': sorted(q),
                                'digits_only': all(v.isdigit() for k, v in q.items() if k != 'isencrypt'),
                                'raw_query': url.query, 'decrypted': dec, 'ok': ok}, ensure_ascii=False) + '\n')
        msg = '[성공]SSO 로그인 성공하셨습니다.' if ok else '[사번확인]로그인후 이용해 주세요'
        def xml(ret, enc='utf-8'):
            return ('\r\n\r\n\n<?xml version="1.0" encoding="%s"?>\n<empinfo><return>%s</return><msg>%s</msg></empinfo>\n' % (enc, ret, msg)).encode(enc)
        ret = ref.encrypt('True' if ok else 'False', inst)
        if url.path == '/sso': self.reply(200, xml(ret))
        elif url.path == '/sso-euckr': self.reply(200, xml(ret, 'euc-kr'), 'text/xml; charset=euc-kr')
        elif url.path == '/sso-plain': self.reply(200, xml('True'))
        elif url.path == '/sso-wrongkey': self.reply(200, xml(ref.encrypt('True', ref.make_inst_code('20200101'))))
        elif url.path == '/sso-html': self.reply(200, b'<html><body><h1>Error</h1></body></html>', 'text/html')
        elif url.path == '/sso-500': self.reply(500, xml(ret))
        elif url.path == '/sso-slow': time.sleep(6); self.reply(200, xml(ret))
        elif url.path == '/sso-redirect': self.reply(302, b'', headers={'Location': '/sso?' + url.query})
        else: self.reply(404, b'not found', 'text/plain')


ThreadingHTTPServer(('0.0.0.0', 18095), H).serve_forever()
