# SSO 로그인 통합 검사 (호스트에서 실행, 파이썬 3.9). 컨테이너 owui-sso 가 3999 에, 가짜 SSO 가 18095 에 떠 있어야 한다.
import base64, json, subprocess, sys, time, urllib.request, urllib.error, urllib.parse

LOG = sys.argv[1]
B = 'http://localhost:3999'
P0 = 'Vk7!pQz92m'
FAIL_MSG = 'SSO 인증에 실패했습니다.'
NO_ACCOUNT_MSG = '등록된 계정이 없습니다. 회원가입 후 이용해 주세요.'
res = []


def check(name, ok, detail=''):
    res.append(bool(ok))
    print(('PASS  ' if ok else 'FAIL  ') + name, detail)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect)


def canon(headers):
    return {'-'.join(w.capitalize() for w in k.split('-')): v for k, v in headers.items()}


def get(path, headers=None):
    r = urllib.request.Request(B + path, headers=headers or {})
    try:
        x = opener.open(r, timeout=30)
        return x.status, canon(x.headers), x.read()
    except urllib.error.HTTPError as e:
        return e.code, canon(e.headers), e.read()


def api(method, path, data=None, token=None):
    h = {'Content-Type': 'application/json'}
    if token:
        h['Authorization'] = 'Bearer ' + token
    r = urllib.request.Request(B + path, method=method, data=json.dumps(data).encode() if data is not None else None, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=30) as x:
            return x.status, json.loads(x.read() or b'null')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:200]


def records():
    try:
        return [json.loads(l) for l in open(LOG).read().splitlines() if l.strip()]
    except FileNotFoundError:
        return []


def token_of(headers):
    for part in (headers.get('Set-Cookie') or headers.get('set-cookie') or '').split(','):
        if part.strip().startswith('token='):
            return part.strip().split(';')[0][len('token='):]
    return None


def claims(token):
    body = token.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)))


def server_log():
    out = subprocess.run(['docker', 'logs', 'owui-sso'], capture_output=True, text=True)
    return out.stdout + out.stderr


def sso(env, empno='1000002', k='K-HONG-OK', ip='10.20.30.40'):
    args = ['docker', 'exec']
    for key, value in env.items():
        args += ['-e', f'{key}={value}']
    code = f'''
import logging, time
logging.disable(logging.CRITICAL)
from open_webui.utils import sso_client
t = time.time(); r = sso_client.authenticate({empno!r}, {k!r}, {ip!r})
print(r.ok, "|", r.reason, "|", round(time.time() - t, 1))
'''
    out = subprocess.run(args + ['owui-sso', 'python3', '-c', code], capture_output=True, text=True)
    return out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr.strip()[-200:]


# ---------- 준비: 계정
st, r = api('POST', '/api/v1/auths/signup', {'name': 'Admin', 'email': 'adm@example.com', 'password': P0})
admin = r['token']
for addr, name in [('hong@example.com', 'Gildong Hong'), ('gone@example.com', 'Left Company')]:
    api('POST', '/api/v1/auths/add', {'name': name, 'email': addr, 'password': P0, 'role': 'user'}, admin)

# ---------- 파라미터 누락
for path in ('/login', '/login?empno=1000002', '/login?k=K-HONG-OK', '/login?empno=&k='):
    st, h, body = get(path)
    check(f'누락 → 400  ({path})', st == 400, f'({st} {body[:60]})')
st, h, body = get('/login?empno=' + urllib.parse.quote('사번') + '&k=x')
check('ASCII 가 아닌 값 → 400', st == 400, f'({st})')
check('누락·형식 오류일 때는 SSO 서버를 부르지 않는다', len(records()) == 0)

# ---------- 성공
old = api('POST', '/api/v1/auths/signin', {'email': 'hong@example.com', 'password': P0})[1]['token']
base = len(records())
st, h, body = get('/login?empno=1000002&k=K-HONG-OK', {'X-Forwarded-For': '10.20.30.40, 172.18.0.1'})
tok = token_of(h)
check('성공 → 302 로 /auth, 세션 쿠키 발급', st == 302 and h.get('Location') == '/auth' and bool(tok), f"({st} {h.get('Location')})")
rec = records()[base] if len(records()) > base else None
check('SSO 호출 1건: isencrypt=Y, 파라미터 4개, 값은 숫자뿐', rec and rec['isencrypt'] == 'Y' and rec['params'] == ['empip', 'empno', 'isencrypt', 'k'] and rec['digits_only'], f"({rec and rec['raw_query'][:60]}…)")
check('SSO 서버가 풀어 본 값: 사번·k·PC IP(XFF 첫 값)', rec and rec['decrypted'] == {'empno': '1000002', 'k': 'K-HONG-OK', 'empip': '10.20.30.40'}, f"({rec and rec['decrypted']})")
if tok:
    st2, me = api('GET', '/api/v1/auths/', token=tok)
    check('발급된 세션은 사번에 대응하는 계정(스냅샷 이메일 대소문자 무시)', st2 == 200 and me.get('email') == 'hong@example.com', f"({st2} {me.get('email') if isinstance(me, dict) else me})")
    c = claims(tok)
    check('토큰의 로그인 방식은 sso, SSO 응답값·k 는 들어 있지 않다', c.get('auth_method') == 'sso' and 'K-HONG-OK' not in json.dumps(c) and not any(key in c for key in ('return', 'k')), f"({sorted(c)})")
    check('단일 세션: SSO 로그인 뒤 이전 토큰은 401', api('GET', '/api/v1/auths/', token=old)[0] == 401)
    check('쿠키는 화면이 읽을 수 있게 HttpOnly 가 아니다(OAuth 콜백과 같다)', 'httponly' not in (h.get('Set-Cookie') or h.get('set-cookie') or '').lower())

# XFF 가 없으면 접속 주소
base = len(records())
get('/login?empno=1000002&k=K-HONG-OK')
rec = records()[base]
check('XFF 가 없으면 접속 주소를 보낸다', rec['decrypted']['empip'] not in ('', '10.20.30.40') and rec['decrypted']['empip'].count('.') == 3, f"({rec['decrypted']['empip']})")
base = len(records())
st, h, body = get('/login?empno=1000002&k=K-HONG-OK', {'X-Forwarded-For': 'not-an-ip, 10.9.9.9'})
check('XFF 첫 값이 주소 형식이 아니면 SSO 를 부르지 않고 실패한다', st == 302 and (h.get('Location') or '').startswith('/auth?error=') and len(records()) == base, f"({st} {h.get('Location')})")

# ---------- 실패
def failed(path, headers=None, msg=FAIL_MSG):
    st, h, body = get(path, headers)
    loc = h.get('Location') or ''
    return st == 302 and loc.startswith('/auth?error=') and urllib.parse.unquote(loc.split('error=')[1]) == msg and not token_of(h), f'({st} {urllib.parse.unquote(loc)})'

ok, d = failed('/login?empno=1000002&k=WRONG'); check('틀린 k → /auth?error= 로, 쿠키 없음', ok, d)
ok, d = failed('/login?empno=9999999&k=whatever'); check('없는 사번 → 실패', ok, d)
ok, d = failed('/login?empno=5555555&k=K-NOSNAPSHOT-OK', msg=NO_ACCOUNT_MSG); check('SSO 는 성공이지만 스냅샷에 사번이 없음 → 계정 없음 안내', ok, d)
ok, d = failed('/login?empno=1000004&k=K-NOACCOUNT-OK', msg=NO_ACCOUNT_MSG); check('SSO 는 성공이지만 그 이메일의 계정이 없음 → 계정 없음 안내', ok, d)
ok, d = failed('/login?empno=1000004&k=WRONG'); check('계정이 없는 사번이라도 SSO 가 실패하면 계정 유무를 알려 주지 않는다', ok, d)
log = server_log()
check('실패 원인이 서버 로그에 구분되어 남는다', all(s in log for s in ('sso rejected (False)', 'no email mapped to this employee number', 'no account for the mapped email')))

# ---------- 응답 형태별 (발송부 직접 호출)
U = 'http://host.docker.internal:18095'
check('EUC-KR 응답도 처리', sso({'SSO_URL': U + '/sso-euckr'}).startswith('True'), f"({sso({'SSO_URL': U + '/sso-euckr'})})")
for name, path in [('암호화하지 않은 True', '/sso-plain'), ('다른 날 키로 암호화한 True', '/sso-wrongkey'), ('HTML 오류 화면', '/sso-html'), ('HTTP 500', '/sso-500'), ('다른 주소로 넘김(302)', '/sso-redirect'), ('없는 경로(404)', '/nope')]:
    out = sso({'SSO_URL': U + path})
    check(f'{name} → 실패', out.startswith('False'), f'({out})')
out = sso({'SSO_URL': U + '/sso-slow', 'SSO_TIMEOUT': '2'})
check('응답이 늦으면 타임아웃으로 실패(2초 설정)', out.startswith('False') and float(out.split('|')[-1]) < 4.5, f'({out})')
out = sso({'SSO_URL': 'http://host.docker.internal:18999/sso'})
check('접속 불가 → 실패', out.startswith('False'), f'({out})')

# ---------- 로그에 k 가 남지 않는다
log = server_log()
enc_k = [r['raw_query'] for r in records()]
ks = ['K-HONG-OK', 'K-NOACCOUNT-OK', 'K-NOSNAPSHOT-OK', 'WRONG']
check('서버 로그에 k 평문이 없다(접근 로그 포함)', not any(k in log for k in ks) and 'k=***' in log, f"({[k for k in ks if k in log]})")
check('서버 로그에 암호화한 파라미터가 없다', not any(q.split('k=')[1].split('&')[0] in log for q in enc_k if 'k=' in q))
check('성공·실패 판정은 로그에 남는다', 'SSO login succeeded: empno=1000002' in log and 'ip=10.20.30.40 ip_source=xff' in log)

# ---------- 요청 한도
sts = [get('/login?empno=1000002&k=WRONG', {'X-Forwarded-For': '10.77.77.77'})[0] for _ in range(32)]
check('같은 IP 에서 1분에 30번을 넘으면 429', sts[:30] == [302] * 30 and sts[30] == 429, f'({sts[28:]})')

print(f'\n{sum(res)}/{len(res)} passed')
sys.exit(0 if all(res) else 1)
