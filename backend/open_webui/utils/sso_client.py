"""
사내 SSO 연동 — 외부 시스템이 넘겨 준 (사번, k) 가 유효한 로그인인지 SSO 서버에 확인한다.

흐름 (routers/sso.py 의 GET /login 이 쓴다)
    1) 날짜(KST) 기반 키로 instCode 를 만든다.
    2) empno · k · empip(사용자 PC 의 IP) 를 instCode 로 암호화해 SSO 서버를 호출한다.
           GET {SSO_URL}?isencrypt=Y&empno=…&k=…&empip=…
    3) XML 응답의 <return> 을 **요청에 쓴 것과 같은 instCode** 로 복호화해 정확히 "True" 일 때만 성공이다.
       <msg> 는 판정에 쓰지 않는다(로그 참고용).

암호화는 상대 시스템이 정한 XOR 스트림 방식이다. 아래 encrypt / decrypt / make_inst_code 는 받은 참조
구현을 그대로 옮긴 것이며 **단일 기준**이다. 표준 암호로 바꾸거나 식을 정리하지 말 것 — 한 글자라도 달라지면
상대 서버가 풀지 못한다. 바꿔야 할 일이 생기면 test/test_sso_client.py 의 차등 테스트(참조 구현 사본과
결과 비교)가 깨지는지부터 본다.

이 모듈은 open_webui 의 다른 모듈을 import 하지 않는다(단위 테스트를 파일 하나만으로 돌릴 수 있게).

Environment:
    SSO_ENABLED  – SSO 로그인 사용 여부 (기본 false)
    SSO_URL      – SSO 호출 주소 전체(scheme://host:port/경로, 쿼리스트링 제외).
                   주소는 저장소 어디에도 적지 않고 배포 compose 에서만 넣는다.
                   SSO_ENABLED=true 인데 비어 있으면 기동하지 않는다(require_config).
    SSO_TIMEOUT  – 호출 타임아웃 초 (기본 10)
    TLS 인증서 검증은 전역 REQUESTS_VERIFY 를 따른다.
"""

from __future__ import annotations

import logging
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger(__name__)

SSO_ENABLED = os.getenv('SSO_ENABLED', 'false').strip().lower() == 'true'
SSO_URL = os.getenv('SSO_URL', '').strip()

try:
    SSO_TIMEOUT = float(os.getenv('SSO_TIMEOUT', '') or 10)
except ValueError:
    log.warning('SSO_TIMEOUT 값이 숫자가 아니라 기본값 10 을 쓴다')
    SSO_TIMEOUT = 10.0

REQUESTS_VERIFY = os.getenv('REQUESTS_VERIFY', 'True').lower() == 'true'

# 응답은 수십 바이트짜리 XML 이다. 그보다 훨씬 큰 것은 다른 페이지(오류 화면 등)가 온 것이다
MAX_RESPONSE_BYTES = 64 * 1024


def require_config() -> None:
    """SSO 를 켰는데 주소가 없으면 기동을 멈춘다(잘못된 설정으로 조용히 떠 있지 않게)."""
    if SSO_ENABLED and not SSO_URL:
        raise RuntimeError('SSO_ENABLED=true 이지만 SSO_URL 이 비어 있다. 배포 compose 에 SSO 호출 주소를 넣을 것.')


####################
# 암호화 — 참조 구현 그대로
####################


def to_byte(i):
    if i < 0:
        i &= 0x7FFFFFFF
    return i % 256


def to_word(i):
    if i < 0:
        i &= 0x7FFFFFFF
    return i % 65536


def get_date_key(date_str=None):
    """dateKey = "00" + yyyyMMdd (KST). 서버 타임존이 UTC 여도 한국 날짜로 계산한다."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    if date_str:
        return '00' + date_str
    return '00' + datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d')


def encrypt(s, inst_code=''):
    if not s:
        return ''
    if not inst_code.strip():
        inst_code = get_date_key()
    c1 = to_word(int(inst_code[0:5]))
    c2 = to_word(int(inst_code[5:10]))
    mykey = to_word(int(inst_code[2:4] + inst_code[8:10]))
    out = []
    for ch in s:
        cur = to_byte(ord(ch)) ^ (mykey >> 8)
        out.append(chr(cur))
        mykey = ((cur + mykey) * c1 + c2) % 65536
    return ''.join('%03d' % ord(c) for c in out)


def decrypt(s, inst_code=''):
    if not s:
        return None
    chars = [chr(int(s[i : i + 3])) for i in range(0, len(s), 3)]
    if not inst_code.strip():
        inst_code = get_date_key()
    c1 = to_word(int(inst_code[0:5]))
    c2 = to_word(int(inst_code[5:10]))
    mykey = to_word(int(inst_code[2:4] + inst_code[8:10]))
    out = []
    for ch in chars:
        b = to_byte(ord(ch))
        out.append(chr(b ^ (mykey >> 8)))
        mykey = ((b + mykey) * c1 + c2) % 65536
    return ''.join(out)


def make_inst_code(date_str=None):
    date_key = get_date_key(date_str)
    return encrypt(date_key, date_key)[:10]


####################
# 응답 판정
####################


def is_cipher(s):
    return s.isdigit() and len(s) % 3 == 0


def judge_return(return_val, inst_code):
    """<return> 값으로 성공 여부를 판정한다. (성공 여부, 이유) — 정확히 "True" 로 풀릴 때만 성공이다.

    평문이 오거나, 비어 있거나, 풀리지 않거나, "False" 이거나, 그 밖의 값이면 전부 실패다.
    """
    v = (return_val or '').strip()
    if not v:
        return False, 'return is empty'
    if not is_cipher(v):
        return False, 'not a cipher: %r' % v
    try:
        plain = decrypt(v, inst_code)
    except Exception as e:
        return False, 'decrypt error: %s' % e
    if plain == 'True':
        return True, 'ok'
    if plain == 'False':
        return False, 'sso rejected (False)'
    return False, 'unexpected decrypt result: %r' % plain


def decode_body(raw: bytes) -> str:
    """응답 바이트 → 문자열. utf-8 을 먼저 보고, 아니면 euc-kr 계열(cp949)로 푼다."""
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        try:
            return raw.decode('cp949')
        except UnicodeDecodeError:
            return raw.decode('utf-8', errors='replace')


def parse_response(body: str) -> tuple[str, str]:
    """XML 응답에서 (<return>, <msg>) 를 꺼낸다. 형식이 아니면 ValueError.

    상대 서버(JSP)가 XML 선언 앞에 빈 줄을 내보내므로 앞뒤 공백을 걷어 내고 파싱한다 — 그대로 넣으면
    "XML or text declaration not at start of entity" 오류가 난다.
    """
    text = (body or '').lstrip('\ufeff').strip()
    if not text:
        raise ValueError('empty body')
    # 엔티티 선언이 든 XML 은 받지 않는다(이 응답에 있을 이유가 없고, 표준 파서의 엔티티 확장 문제를 피한다)
    if '<!DOCTYPE' in text or '<!ENTITY' in text:
        raise ValueError('unexpected DOCTYPE/ENTITY')
    # 이미 문자열로 풀었으므로 선언부(encoding="…")는 떼고 넘긴다
    text = re.sub(r'^<\?xml[^>]*\?>', '', text).strip()
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError('xml parse error: %s' % e) from None
    node = root if root.tag == 'return' else root.find('.//return')
    if node is None:
        raise ValueError('no <return> element')
    msg = root.find('.//msg')
    return (node.text or '').strip(), ((msg.text or '').strip() if msg is not None else '')


####################
# 호출
####################


@dataclass
class SsoResult:
    ok: bool
    reason: str
    # 상대 서버가 보낸 안내 문구. 판정에는 쓰지 않고 로그에만 남긴다
    msg: str = ''


def build_params(empno: str, k: str, empip: str, inst_code: str) -> dict:
    """SSO 호출 파라미터. 세 값을 같은 instCode 로 암호화한다(결과는 숫자뿐이지만 URL 인코딩은 호출부가 적용한다)."""
    return {
        'isencrypt': 'Y',
        'empno': encrypt(empno, inst_code),
        'k': encrypt(k, inst_code),
        'empip': encrypt(empip, inst_code),
    }


def authenticate(empno: str, k: str, empip: str, *, date_str: Optional[str] = None) -> SsoResult:
    """SSO 서버에 물어 (사번, k, PC IP) 조합이 유효한지 확인한다. 예외를 올리지 않는다 — 어떤 오류든 실패다.

    블로킹 호출이다(호출하는 쪽에서 스레드로 돌린다). k 와 암호화한 값은 로그에 남기지 않는다.
    """
    import requests

    if not SSO_URL:
        return SsoResult(False, 'SSO_URL is not set')

    # instCode 는 한 번만 만들어 요청과 응답 판정에 같이 쓴다 — 응답을 받을 때 다시 만들면
    # 자정을 넘기는 순간 날짜 키가 바뀌어 정상 응답도 풀리지 않는다.
    inst_code = make_inst_code(date_str)

    try:
        response = requests.get(
            SSO_URL,
            params=build_params(empno, k, empip, inst_code),
            timeout=SSO_TIMEOUT,
            verify=REQUESTS_VERIFY,
            # 다른 주소로 넘기면 따라가지 않는다(k 가 실린 요청을 다른 곳으로 다시 보내지 않게)
            allow_redirects=False,
            stream=True,
        )
        raw = response.raw.read(MAX_RESPONSE_BYTES + 1, decode_content=True)
        response.close()
    except requests.RequestException as e:
        # requests 의 예외 문구에는 쿼리스트링(암호화된 k 포함)이 들어가므로 종류만 남긴다
        return SsoResult(False, 'request failed: %s' % type(e).__name__)
    except Exception as e:
        return SsoResult(False, 'request error: %s' % type(e).__name__)

    if response.status_code != 200:
        return SsoResult(False, 'http status %s' % response.status_code)
    if len(raw) > MAX_RESPONSE_BYTES:
        return SsoResult(False, 'response too large')

    try:
        return_val, msg = parse_response(decode_body(raw))
    except ValueError as e:
        return SsoResult(False, 'bad response: %s' % e)

    ok, reason = judge_return(return_val, inst_code)
    return SsoResult(ok, reason, msg)
