# 메일 API 방식 검증 (호스트에서 실행, 파이썬 3.9). 컨테이너 owui-m1 이 3999 에 떠 있어야 한다.
import json, re, subprocess, sys, time, urllib.request, urllib.error

LOG = sys.argv[1]
B = 'http://localhost:3999'
P0, P1 = 'Vk7!pQz92m', 'Nw8#rTy41b'
res = []


def check(name, ok, detail=''):
    res.append(bool(ok))
    print(('PASS  ' if ok else 'FAIL  ') + name, detail)


def call(method, path, data=None, token=None):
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


def wait_records(n, timeout=8):
    end = time.time() + timeout
    while time.time() < end and len(records()) < n:
        time.sleep(0.3)
    return records()


def mailer(env, to='adm@example.com', subject='[시험] 한글 제목', secret='SECRET-424242'):
    args = ['docker', 'exec']
    for k, v in env.items():
        args += ['-e', f'{k}={v}']
    code = f'''
import asyncio, logging
logging.disable(logging.CRITICAL)
from open_webui.utils import mailer
print("transport", mailer.transport())
try:
    asyncio.run(mailer.send_mail({to!r}, {subject!r}, "본문 {secret}", html="<p>본문 <b>{secret}</b></p>", redact=[{secret!r}]))
    print("sent")
except Exception as e:
    print("ERR", type(e).__name__, str(e))
'''
    out = subprocess.run(args + ['owui-m1', 'python3', '-c', code], capture_output=True, text=True)
    return out.stdout.strip().splitlines()[-2:] if out.stdout.strip() else [out.stderr.strip()[-300:]]


def server_log():
    out = subprocess.run(['docker', 'logs', 'owui-m1'], capture_output=True, text=True)
    return out.stdout + out.stderr


# ---------- 준비
st, r = call('POST', '/api/v1/auths/signup', {'name': 'Admin', 'email': 'adm@example.com', 'password': P0})
admin = r['token']
for addr, name in [('hong@example.com', 'Gildong Hong'), ('gone@example.com', 'Left Company')]:
    call('POST', '/api/v1/auths/add', {'name': name, 'email': addr, 'password': P0, 'role': 'user'}, admin)
st, cfg = call('GET', '/api/config')
check('SMTP 설정 없이 MAIL_API_URL 만으로 기능이 켜진다', cfg['features'].get('enable_password_reset') is True)
check('메일 API 방식이면 입력은 사원번호', cfg['features'].get('password_reset_identifier') == 'employee_no', f"({cfg['features'].get('password_reset_identifier')})")

REQ, CONF = '/api/v1/auths/password/reset/request', '/api/v1/auths/password/reset/confirm'
OKBODY = {'status': True, 'expires_in': 600, 'resend_after': 60}

# ---------- 사원번호로 요청 → 메일 API → 임시 비밀번호로 변경 → 로그인 아이디 확인
base = len(records())
st, r = call('POST', REQ, {'employee_no': '1000001'})
got = wait_records(base + 1)
check('요청 응답', st == 200 and r == OKBODY, f'({r})')
m = got[base] if len(got) > base else None
check('API 호출 1건', m is not None and len(got) == base + 1)
if m:
    p = m['params']
    check('from·to 가 입력한 사원번호', p.get('from') == '1000001' and p.get('to') == '1000001', f"(from={p.get('from')} to={p.get('to')})")
    check('파라미터는 from/to/subject/body 4개뿐', sorted(p) == ['body', 'from', 'subject', 'to'], f'({sorted(p)})')
    check('form 방식 + UTF-8 문자셋 명시', m['source'] == 'form' and 'x-www-form-urlencoded' in m['content_type'] and 'utf-8' in m['content_type'].lower(), f"({m['content_type']})")
    check('제목 한글이 깨지지 않음', p.get('subject') == '[Open WebUI] 임시 비밀번호 안내', f"({p.get('subject')})")
    code = (re.search(r'>(\d{6})<', p.get('body', '')) or [None, None])[1]
    check('본문은 HTML 이고 임시 비밀번호와 안내가 들어 있음', bool(code) and p['body'].startswith('<div') and '10분' in p['body'] and '로그인할 수 없습니다' in p['body'], f"({p.get('body', '')[:50]}…)")
    check('본문에 로그인 아이디(이메일)는 없다', 'adm@example.com' not in p.get('body', ''))
    bad = f'{(int(code) + 1) % 1000000:06d}'
    st, r = call('POST', CONF, {'employee_no': '1000001', 'code': bad, 'new_password': P1})
    check('틀린 임시 비밀번호: 400, 아이디를 알려 주지 않음', st == 400 and 'adm@example.com' not in str(r) and '올바르지 않거나 만료' in str(r), f'({st} {r})')
    st, r = call('POST', CONF, {'employee_no': '1000001', 'code': code, 'new_password': 'short1!'})
    check('비밀번호 정책 오류에도 아이디는 나오지 않음', st == 400 and 'adm@example.com' not in str(r), f'({r})')
    st, r = call('POST', CONF, {'employee_no': '1000001', 'code': code, 'new_password': P1})
    check('맞는 임시 비밀번호: 변경되고 로그인 아이디를 알려 준다', st == 200 and r == {'status': True, 'email': 'adm@example.com'}, f'({st} {r})')
    check('알려 준 아이디와 새 비밀번호로 로그인', call('POST', '/api/v1/auths/signin', {'email': 'adm@example.com', 'password': P1})[0] == 200)
    st, r = call('POST', CONF, {'employee_no': '1000001', 'code': code, 'new_password': 'Zq5@mLx83v'})
    check('쓴 임시 비밀번호는 다시 못 씀', st == 400)

# 스냅샷의 이메일 대소문자가 계정과 달라도 찾는다
base = len(records())
call('POST', REQ, {'employee_no': '1000002'})
got = wait_records(base + 1)
check('스냅샷 이메일 대소문자가 달라도 계정을 찾는다', len(got) > base and got[base]['params'].get('to') == '1000002')

# 없는 사원번호 / 사용 중지 직원 / 이메일은 있지만 계정이 없는 직원 — 응답은 모두 같고 메일은 안 나간다
base = len(records())
cases = {'없는 사원번호': '9999999', '사용 중지(useYn=N) 직원': '1000003', '계정이 없는 직원': '1000004'}
out = {k: call('POST', REQ, {'employee_no': v}) for k, v in cases.items()}
time.sleep(2.5)
check('없는 사원번호·사용 중지·계정 없음: 응답이 정상 요청과 같다', all(v == (200, OKBODY) for v in out.values()), f'({out})')
check('…그리고 메일 API 호출 없음', len(records()) == base)
a = call('POST', CONF, {'employee_no': '9999999', 'code': '123456', 'new_password': P1})
b = call('POST', CONF, {'employee_no': '1000002', 'code': '000000', 'new_password': P1})
check('확인 단계: 없는 사원번호와 틀린 번호의 응답이 같다', a[0] == 400 and a == b, f'({a[1]})')
a = call('POST', CONF, {'employee_no': '9999999', 'code': '123456', 'new_password': 'short1!'})
b = call('POST', CONF, {'employee_no': '1000002', 'code': '000000', 'new_password': 'short1!'})
check('확인 단계: 약한 비밀번호 응답도 사원번호 유무와 무관', a[0] == 400 and a == b, f'({a[1]})')
sts = [call('POST', REQ, {'employee_no': '8888888'})[0] for _ in range(4)]
check('요청 한도: 없는 사원번호도 4번째에 429', sts == [200, 200, 200, 429], f'({sts})')
st, r = call('POST', REQ, {'email': 'adm@example.com'})
time.sleep(1.5)
check('사원번호 방식에서 이메일로 요청하면 응답은 같고 아무 일도 없다', (st, r) == (200, OKBODY) and len(records()) == base)
log = server_log()
check('로그에 사원번호가 남는다', 'id=1000001' in log and 'unknown or ineligible account: id=9999999' in log)

# ---------- 확인 단계(verify): 임시 비밀번호만 먼저 확인하고 아이디를 받는다
VER = '/api/v1/auths/password/reset/verify'
code2 = (re.search(r'>(\d{6})<', [m for m in records() if m['params'].get('to') == '1000002'][-1]['params']['body']) or [None, None])[1]
bad2 = f'{(int(code2) + 1) % 1000000:06d}'
wrongs = [call('POST', VER, {'employee_no': '1000002', 'code': bad2}) for _ in range(3)]
check('확인: 틀린 번호 3번 모두 400, 아이디 없음', all(w[0] == 400 and 'hong@' not in str(w[1]) for w in wrongs), f'({wrongs[0]})')
u = call('POST', VER, {'employee_no': '9999999', 'code': bad2})
check('확인: 없는 사원번호 응답이 틀린 번호 응답과 같다', u == wrongs[0])
st, r = call('POST', VER, {'employee_no': '1000002', 'code': code2})
check('확인: 맞으면 로그인 아이디와 남은 시간', st == 200 and r.get('status') is True and r.get('email') == 'hong@example.com' and 0 < r.get('expires_in', 0) <= 600, f'({st} {r})')
st, r = call('POST', CONF, {'employee_no': '1000002', 'code': code2, 'new_password': P1})
check('확인 뒤 같은 번호로 비밀번호 변경 (실패 4번이 있었어도 맞힌 뒤에는 횟수가 되돌아간다)', st == 200 and r == {'status': True, 'email': 'hong@example.com'}, f'({st} {r})')
st, r = call('POST', VER, {'employee_no': '1000002', 'code': code2})
check('변경에 쓴 번호는 확인도 다시 안 된다', st == 400)
log = server_log()
check('로그: 확인 성공이 사원번호와 함께 남는다', 'Password reset code verified' in log and 'id=1000002' in log)

# ---------- 발송부 직접 호출: 설정별 동작
U = 'http://host.docker.internal:18090'
base = len(records()); out = mailer({'MAIL_API_FROM': '9000000'}); got = wait_records(base + 1)
check('MAIL_API_FROM: 보내는 사람을 고정 사원번호로', out[-1] == 'sent' and got[base]['params'].get('from') == '9000000' and got[base]['params'].get('to') == '1000001', f'({out})')

base = len(records()); out = mailer({'MAIL_API_FORMAT': 'json'}); got = wait_records(base + 1)
check('json 방식: 값이 같고 한글이 그대로', out[-1] == 'sent' and got[base]['source'] == 'json' and got[base]['params'].get('subject') == '[시험] 한글 제목' and 'charset=UTF-8' in got[base]['content_type'], f"({out} {got[base]['content_type'] if len(got) > base else ''})")

base = len(records()); out = mailer({'MAIL_API_FORMAT': 'query'}); got = wait_records(base + 1)
check('query 방식: 값이 같고 한글이 그대로', out[-1] == 'sent' and got[base]['source'] == 'query' and got[base]['params'].get('subject') == '[시험] 한글 제목' and '본문' in got[base]['params'].get('body', ''), f'({out})')

base = len(records()); out = mailer({'MAIL_API_HEADER_NAME': 'X-Probe', 'MAIL_API_HEADER_VALUE': 'probe-value'}); got = wait_records(base + 1)
check('추가 헤더 전달', out[-1] == 'sent' and got[base]['header'] == 'probe-value')

out = mailer({'MAIL_API_URL': U + '/mail-500'})
check('HTTP 500: 실패로 처리, 응답에 되돌아온 값은 가려짐', out[-1].startswith('ERR MailError') and 'HTTP 500' in out[-1] and 'SECRET-424242' not in out[-1] and '******' in out[-1], f'({out[-1][:120]})')

out = mailer({'MAIL_API_URL': U + '/mail-200fail'})
check('200 + 본문 실패: 성공 표시를 안 정하면 성공으로 본다', out[-1] == 'sent', f'({out})')
out = mailer({'MAIL_API_URL': U + '/mail-200fail', 'MAIL_API_SUCCESS_TEXT': 'SUCCESS'})
check('200 + 본문 실패: MAIL_API_SUCCESS_TEXT 를 정하면 실패로 본다', out[-1].startswith('ERR MailError') and '성공 표시' in out[-1] and 'SECRET-424242' not in out[-1], f'({out[-1][:110]})')
out = mailer({'MAIL_API_SUCCESS_TEXT': 'SUCCESS'})
check('정상 응답은 성공 표시가 있어 통과', out[-1] == 'sent', f'({out})')

out = mailer({'MAIL_API_URL': 'http://host.docker.internal:18999/mail', 'MAIL_API_FORMAT': 'query'})
check('접속 거부: 실패 문구에 본문·코드가 남지 않음', out[-1].startswith('ERR MailError') and 'SECRET-424242' not in out[-1], f'({out[-1][:130]})')

out = mailer({'MAIL_API_EMP_FILE': '/nope/emp.json'})
check('직원 스냅샷 파일이 없으면 원인을 알려 준다', out[-1].startswith('ERR MailError') and '스냅샷 파일이 없다' in out[-1], f'({out[-1][:90]})')

base = len(records()); out = mailer({'MAIL_API_EMP_FILE': '/app/backend/data/hr/alt.json', 'MAIL_API_EMP_EMAIL_FIELD': 'mail', 'MAIL_API_EMP_NO_FIELD': 'id'}); got = wait_records(base + 1)
check('필드 이름·파일 경로를 바꿔도 동작', out[-1] == 'sent' and got[base]['params'].get('to') == '7777777', f'({out})')

out = mailer({'SMTP_HOST': 'mail.invalid', 'SMTP_FROM': 'a@example.com'})
check('MAIL_API_URL 과 SMTP 가 모두 있으면 API 를 쓴다', out[0] == 'transport api', f'({out})')
out = mailer({'MAIL_API_URL': '', 'SMTP_HOST': 'mail.invalid', 'SMTP_FROM': 'a@example.com'})
check('MAIL_API_URL 이 없고 SMTP 가 있으면 SMTP', out[0] == 'transport smtp', f'({out})')
out = mailer({'MAIL_API_URL': ''})
check('둘 다 없으면 발송 불가', out[0] == 'transport None' and out[-1].startswith('ERR MailError'), f'({out})')

# ---------- 코드가 서버 로그에 남았는가
codes = {c for c in (re.search(r'>(\d{6})<', m['params'].get('body', '')) for m in records() if m['path'] == '/mail') if c}
codes = {c.group(1) for c in codes}
log = server_log()
check('발급된 코드가 서버 로그에 없다', codes and not [c for c in codes if c in log], f'(코드 {len(codes)}개)')
print('  로그 예:', [l.split(' - ', 1)[-1][:150] for l in log.splitlines() if 'Mail API accepted' in l or 'mail sent' in l][:2])

print(f'\n{sum(res)}/{len(res)} passed')
sys.exit(0 if all(res) else 1)
