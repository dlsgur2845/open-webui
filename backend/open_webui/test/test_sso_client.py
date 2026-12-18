"""
utils/sso_client.py 단위 테스트. 서버를 띄우지 않고 이 파일만으로 돈다:

    python3 backend/open_webui/test/test_sso_client.py

(requests 가 깔린 파이썬이면 된다. 이미지 안에서는
 `docker run --rm --entrypoint python3 <이미지> /app/backend/open_webui/test/test_sso_client.py`)

검증의 1차 기준은 고정 벡터가 아니라 **차등 테스트**다 — 아래 _ref_* 는 상대 시스템 쪽에서 받은 참조
구현을 한 글자도 고치지 않고 옮긴 사본이고, 모듈의 결과가 이것과 전부 같아야 한다. 모듈을 손볼 일이
생겨도 이 사본은 건드리지 말 것.
"""

import importlib.util
import os
import random
import string
import sys
import unittest
from pathlib import Path
from unittest import mock

_MODULE_PATH = Path(__file__).resolve().parent.parent / 'utils' / 'sso_client.py'
_spec = importlib.util.spec_from_file_location('sso_client_under_test', _MODULE_PATH)
sso = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = sso  # dataclass 가 모듈을 찾을 수 있게 먼저 등록한다
_spec.loader.exec_module(sso)


# ---------------------------------------------------------------- 참조 구현 사본 (수정 금지)
def _ref_to_byte(i):
    if i < 0:
        i &= 0x7FFFFFFF
    return i % 256


def _ref_to_word(i):
    if i < 0:
        i &= 0x7FFFFFFF
    return i % 65536


def _ref_get_date_key(date_str=None):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    if date_str:
        return '00' + date_str
    return '00' + datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d')


def _ref_encrypt(s, inst_code=''):
    if not s:
        return ''
    if not inst_code.strip():
        inst_code = _ref_get_date_key()
    c1 = _ref_to_word(int(inst_code[0:5]))
    c2 = _ref_to_word(int(inst_code[5:10]))
    mykey = _ref_to_word(int(inst_code[2:4] + inst_code[8:10]))
    out = []
    for ch in s:
        cur = _ref_to_byte(ord(ch)) ^ (mykey >> 8)
        out.append(chr(cur))
        mykey = ((cur + mykey) * c1 + c2) % 65536
    return ''.join('%03d' % ord(c) for c in out)


def _ref_decrypt(s, inst_code=''):
    if not s:
        return None
    chars = [chr(int(s[i : i + 3])) for i in range(0, len(s), 3)]
    if not inst_code.strip():
        inst_code = _ref_get_date_key()
    c1 = _ref_to_word(int(inst_code[0:5]))
    c2 = _ref_to_word(int(inst_code[5:10]))
    mykey = _ref_to_word(int(inst_code[2:4] + inst_code[8:10]))
    out = []
    for ch in chars:
        b = _ref_to_byte(ord(ch))
        out.append(chr(b ^ (mykey >> 8)))
        mykey = ((b + mykey) * c1 + c2) % 65536
    return ''.join(out)


def _ref_make_inst_code(date_str=None):
    date_key = _ref_get_date_key(date_str)
    return _ref_encrypt(date_key, date_key)[:10]


# ----------------------------------------------------------------

# 날짜 20250115 기준. 참조 구현의 출력으로 확정한 값이다.
# (연동 문서 초안에는 뒤의 세 값이 049094133211243002243 / 084046217189 / 070078252158233 로 적혀 있었는데
#  참조 구현의 출력과 달랐다. 문서의 규칙대로 참조 구현을 기준으로 삼았다.)
DATE = '20250115'
DATE_KEY = '0020250115'
INST_CODE = '0550210440'
VECTORS = {
    '1234567': '034022140205173244037',
    'True': '071077090179',
    'False': '085013240123228',
}


def _random_dates(rng, n):
    return ['%04d%02d%02d' % (rng.randint(2020, 2099), rng.randint(1, 12), rng.randint(1, 28)) for _ in range(n)]


class CryptoTest(unittest.TestCase):
    def test_vectors(self):
        self.assertEqual(sso.get_date_key(DATE), DATE_KEY)
        self.assertEqual(sso.make_inst_code(DATE), INST_CODE)
        for plain, cipher in VECTORS.items():
            self.assertEqual(sso.encrypt(plain, INST_CODE), cipher, plain)
            self.assertEqual(sso.decrypt(cipher, INST_CODE), plain, plain)

    def test_vectors_come_from_reference(self):
        # 위 상수는 참조 구현이 실제로 내는 값이어야 한다
        self.assertEqual(_ref_make_inst_code(DATE), INST_CODE)
        for plain, cipher in VECTORS.items():
            self.assertEqual(_ref_encrypt(plain, INST_CODE), cipher, plain)

    def test_result_shape(self):
        # 글자마다 3자리 숫자. 성공 응답("True")은 12자리, 실패 응답("False")은 15자리
        self.assertEqual(len(sso.encrypt('True', INST_CODE)), 12)
        self.assertEqual(len(sso.encrypt('False', INST_CODE)), 15)
        self.assertTrue(sso.encrypt('10.20.30.40', INST_CODE).isdigit())

    def test_differential_against_reference(self):
        rng = random.Random(20250115)
        alphabet = string.ascii_letters + string.digits + string.punctuation + ' '
        fixed = ['1234567', 'True', 'False', '0', 'a', '10.20.30.40', '::ffff:10.0.0.1', 'k' * 200, ' leading', 'trailing ']
        randoms = [''.join(rng.choice(alphabet) for _ in range(rng.randint(1, 64))) for _ in range(300)]
        checked = 0
        for date in [DATE] + _random_dates(rng, 40):
            self.assertEqual(sso.get_date_key(date), _ref_get_date_key(date))
            inst = sso.make_inst_code(date)
            self.assertEqual(inst, _ref_make_inst_code(date), date)
            for text in fixed + rng.sample(randoms, 20):
                cipher = sso.encrypt(text, inst)
                self.assertEqual(cipher, _ref_encrypt(text, inst), (date, text))
                self.assertEqual(sso.decrypt(cipher, inst), _ref_decrypt(cipher, inst), (date, text))
                checked += 1
        # 무작위 문자열 전부를 기준 날짜로도 한 번씩
        for text in randoms:
            self.assertEqual(sso.encrypt(text, INST_CODE), _ref_encrypt(text, INST_CODE), text)
            checked += 1
        self.assertGreaterEqual(checked, 100)

    def test_round_trip(self):
        rng = random.Random(7)
        alphabet = string.ascii_letters + string.digits + string.punctuation + ' '
        for date in [DATE] + _random_dates(rng, 20):
            inst = sso.make_inst_code(date)
            self.assertEqual(len(inst), 10)
            self.assertTrue(inst.isdigit())
            for _ in range(20):
                text = ''.join(rng.choice(alphabet) for _ in range(rng.randint(1, 80)))
                cipher = sso.encrypt(text, inst)
                self.assertEqual(len(cipher), len(text) * 3)
                self.assertTrue(cipher.isdigit())
                self.assertEqual(sso.decrypt(cipher, inst), text)

    def test_empty_inputs(self):
        self.assertEqual(sso.encrypt('', INST_CODE), _ref_encrypt('', INST_CODE))
        self.assertEqual(sso.encrypt('', INST_CODE), '')
        self.assertIsNone(sso.decrypt('', INST_CODE))

    def test_date_key_uses_korea_date(self):
        # 서버가 UTC 여도 한국 날짜를 쓴다: UTC 2025-01-14 15:30 = KST 2025-01-15 00:30
        from datetime import datetime, timezone
        from zoneinfo import ZoneInfo

        moment = datetime(2025, 1, 14, 15, 30, tzinfo=timezone.utc)

        class FakeDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return moment.astimezone(tz) if tz else moment.replace(tzinfo=None)

        with mock.patch('datetime.datetime', FakeDatetime):
            self.assertEqual(sso.get_date_key(), '0020250115')
            self.assertEqual(sso.make_inst_code(), INST_CODE)
        self.assertEqual(moment.astimezone(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d'), '20250115')


class JudgeTest(unittest.TestCase):
    def test_true_is_the_only_success(self):
        self.assertEqual(sso.judge_return(sso.encrypt('True', INST_CODE), INST_CODE), (True, 'ok'))

    def test_encrypted_false_fails(self):
        ok, reason = sso.judge_return(sso.encrypt('False', INST_CODE), INST_CODE)
        self.assertFalse(ok)
        self.assertIn('rejected', reason)

    def test_empty_fails(self):
        for value in ('', '   ', None):
            self.assertFalse(sso.judge_return(value, INST_CODE)[0], repr(value))

    def test_plain_text_fails(self):
        # 암호화하지 않은 값은 "True" 라도 성공이 아니다
        for value in ('False', 'True', 'true', 'TRUE', 'Y', '1'):
            ok, reason = sso.judge_return(value, INST_CODE)
            self.assertFalse(ok, value)

    def test_tampered_cipher_fails(self):
        good = sso.encrypt('True', INST_CODE)
        last = good[:-1] + str((int(good[-1]) + 1) % 10)
        self.assertFalse(sso.judge_return(last, INST_CODE)[0])
        for i in range(len(good)):
            changed = good[:i] + str((int(good[i]) + 1) % 10) + good[i + 1 :]
            self.assertFalse(sso.judge_return(changed, INST_CODE)[0], changed)

    def test_other_plaintexts_fail(self):
        for text in ('true', 'TRUE', 'True ', ' True', 'Tru', 'Truee', 'Yes', 'OK', '1'):
            self.assertFalse(sso.judge_return(sso.encrypt(text, INST_CODE), INST_CODE)[0], text)

    def test_wrong_length_or_non_digit_fails(self):
        good = sso.encrypt('True', INST_CODE)
        for value in (good[:-1], good + '1', good[:-1] + 'x', '-' + good[1:], good.replace('0', ' ', 1)):
            self.assertFalse(sso.judge_return(value, INST_CODE)[0], value)

    def test_other_days_key_fails(self):
        # 다른 날의 instCode 로 만든 "True" 는 오늘 키로 풀리지 않는다
        other = sso.make_inst_code('20250116')
        self.assertFalse(sso.judge_return(sso.encrypt('True', other), INST_CODE)[0])

    def test_surrounding_whitespace_is_tolerated(self):
        self.assertTrue(sso.judge_return('\n ' + sso.encrypt('True', INST_CODE) + ' \n', INST_CODE)[0])

    def test_decrypt_exception_fails(self):
        with mock.patch.object(sso, 'decrypt', side_effect=RuntimeError('boom')):
            ok, reason = sso.judge_return(sso.encrypt('True', INST_CODE), INST_CODE)
        self.assertFalse(ok)
        self.assertIn('decrypt error', reason)


class ParseTest(unittest.TestCase):
    OK = sso.encrypt('True', INST_CODE)

    def test_plain_xml(self):
        body = '<?xml version="1.0" encoding="utf-8"?><empinfo><return>%s</return><msg>성공</msg></empinfo>' % self.OK
        self.assertEqual(sso.parse_response(body), (self.OK, '성공'))

    def test_leading_blank_lines_before_declaration(self):
        # 상대 서버(JSP)는 선언부 앞에 빈 줄을 내보낸다
        body = '\r\n\r\n \n<?xml version="1.0" encoding="utf-8"?>\n<empinfo>\n<return>%s</return>\n<msg>ok</msg>\n</empinfo>\n\n' % self.OK
        self.assertEqual(sso.parse_response(body), (self.OK, 'ok'))

    def test_bom_and_no_declaration(self):
        self.assertEqual(sso.parse_response('\ufeff\n<empinfo><return> %s </return></empinfo>' % self.OK), (self.OK, ''))

    def test_euc_kr_body(self):
        text = '\n\n<?xml version="1.0" encoding="euc-kr"?><empinfo><return>%s</return><msg>[성공]로그인</msg></empinfo>' % self.OK
        raw = text.encode('euc-kr')
        with self.assertRaises(UnicodeDecodeError):
            raw.decode('utf-8')
        self.assertEqual(sso.parse_response(sso.decode_body(raw)), (self.OK, '[성공]로그인'))

    def test_utf8_body(self):
        raw = ('\n<empinfo><return>%s</return><msg>성공</msg></empinfo>' % self.OK).encode('utf-8')
        self.assertEqual(sso.parse_response(sso.decode_body(raw)), (self.OK, '성공'))

    def test_bad_bodies(self):
        for body in ('', '   \n', 'not xml', '<html><body>error</body></html>', '<empinfo><msg>x</msg></empinfo>', '<empinfo><return>1', '<!DOCTYPE x [<!ENTITY a "b">]><empinfo><return>&a;</return></empinfo>'):
            with self.assertRaises(ValueError, msg=body):
                sso.parse_response(body)


class FakeResponse:
    def __init__(self, status=200, body=b''):
        self.status_code = status
        self.raw = mock.Mock()
        self.raw.read = lambda n, decode_content=True: body[:n]

    def close(self):
        pass


class AuthenticateTest(unittest.TestCase):
    """authenticate(): 호출 형식, 같은 instCode 재사용, 실패 시 예외 없이 실패 반환."""

    def _xml(self, plain, inst=INST_CODE, prefix='\n\n'):
        return (prefix + '<?xml version="1.0" encoding="utf-8"?><empinfo><return>%s</return><msg>m</msg></empinfo>' % sso.encrypt(plain, inst)).encode('utf-8')

    def _call(self, response=None, error=None, **kwargs):
        import requests

        captured = {}

        def fake_get(url, **options):
            captured['url'] = url
            captured.update(options)
            if error:
                raise error
            return response

        with mock.patch.object(sso, 'SSO_URL', 'http://sso.invalid/check'), mock.patch.object(requests, 'get', fake_get):
            result = sso.authenticate('1234567', 'kvalue-ABC', '10.20.30.40', date_str=DATE, **kwargs)
        return result, captured

    def test_request_shape(self):
        result, sent = self._call(FakeResponse(body=self._xml('True')))
        self.assertTrue(result.ok)
        self.assertEqual(sent['url'], 'http://sso.invalid/check')
        params = sent['params']
        self.assertEqual(sorted(params), ['empip', 'empno', 'isencrypt', 'k'])
        self.assertEqual(params['isencrypt'], 'Y')
        self.assertEqual(sso.decrypt(params['empno'], INST_CODE), '1234567')
        self.assertEqual(sso.decrypt(params['k'], INST_CODE), 'kvalue-ABC')
        self.assertEqual(sso.decrypt(params['empip'], INST_CODE), '10.20.30.40')
        self.assertTrue(all(v.isdigit() for k, v in params.items() if k != 'isencrypt'))
        self.assertFalse(sent['allow_redirects'])
        self.assertEqual(sent['timeout'], sso.SSO_TIMEOUT)

    def test_false_and_garbage_fail(self):
        self.assertFalse(self._call(FakeResponse(body=self._xml('False')))[0].ok)
        self.assertFalse(self._call(FakeResponse(body=b'\n<empinfo><return>False</return></empinfo>'))[0].ok)
        self.assertFalse(self._call(FakeResponse(body=b'<html>error page</html>'))[0].ok)
        self.assertFalse(self._call(FakeResponse(body=b''))[0].ok)
        self.assertFalse(self._call(FakeResponse(status=500, body=self._xml('True')))[0].ok)
        self.assertFalse(self._call(FakeResponse(status=302, body=self._xml('True')))[0].ok)
        self.assertFalse(self._call(FakeResponse(body=b'x' * (sso.MAX_RESPONSE_BYTES + 10)))[0].ok)

    def test_response_encrypted_with_another_key_fails(self):
        other = sso.make_inst_code('20250116')
        self.assertFalse(self._call(FakeResponse(body=self._xml('True', inst=other)))[0].ok)

    def test_network_errors_do_not_raise_or_leak(self):
        import requests

        for error in (requests.Timeout('timed out'), requests.ConnectionError('http://sso.invalid/check?k=SECRETVALUE refused'), RuntimeError('SECRETVALUE')):
            result, _ = self._call(error=error)
            self.assertFalse(result.ok)
            self.assertNotIn('SECRETVALUE', result.reason)

    def test_inst_code_is_reused_across_midnight(self):
        # 요청은 1월 15일 키로 나갔고, 응답을 받는 순간 날짜가 16일로 바뀌어도 15일 키로 판정해야 한다
        import requests

        calls = []
        real = sso.make_inst_code

        def counting(date_str=None):
            calls.append(date_str)
            return real(DATE if len(calls) == 1 else '20250116')

        response = FakeResponse(body=self._xml('True'))
        with mock.patch.object(sso, 'SSO_URL', 'http://sso.invalid/check'), mock.patch.object(requests, 'get', lambda url, **o: response), mock.patch.object(sso, 'make_inst_code', counting):
            result = sso.authenticate('1234567', 'k', '10.20.30.40')
        self.assertTrue(result.ok)
        self.assertEqual(len(calls), 1)

    def test_missing_url_fails_closed(self):
        with mock.patch.object(sso, 'SSO_URL', ''):
            self.assertFalse(sso.authenticate('1', 'k', '10.0.0.1').ok)


class ConfigTest(unittest.TestCase):
    def test_enabled_without_url_refuses_to_start(self):
        with mock.patch.object(sso, 'SSO_ENABLED', True), mock.patch.object(sso, 'SSO_URL', ''):
            with self.assertRaises(RuntimeError):
                sso.require_config()
        with mock.patch.object(sso, 'SSO_ENABLED', True), mock.patch.object(sso, 'SSO_URL', 'http://sso.invalid/check'):
            sso.require_config()
        with mock.patch.object(sso, 'SSO_ENABLED', False), mock.patch.object(sso, 'SSO_URL', ''):
            sso.require_config()

    def test_no_address_in_source(self):
        # 호출 주소는 환경변수로만 받는다 — 소스에 주소·IP 가 들어가면 안 된다
        import re

        source = _MODULE_PATH.read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'https?://[A-Za-z0-9]', source))
        self.assertIsNone(re.search(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b', source))
        self.assertIn("os.getenv('SSO_URL'", source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
