"""
사내 SSO 자동 로그인 — GET /login?empno={사번}&k={값}

외부 시스템이 사용자를 이 주소로 보낸다. 서버는 (사번, k, 사용자 PC 의 IP)를 SSO 서버에 확인하고
(utils/sso_client.py), 맞으면 사번에 대응하는 계정으로 로그인시킨 뒤 로그인 화면(/auth)으로 돌려보낸다.
세션을 넘기는 방식은 업스트림의 OAuth 콜백(utils/oauth.py::handle_callback)과 같다 — `token` 쿠키를
심어 /auth 로 보내면 화면이 그 토큰을 받아 메인으로 간다. 실패하면 /auth?error=… 로 보내 화면이 안내한다.
새 인증 체계를 만들지 않는다: 세션 발급은 create_signin_response 를 그대로 쓴다(단일 세션·MFA·감사 이벤트 포함).

사번 → 계정
    사번으로 직원 스냅샷에서 이메일을 찾고(utils/mailer.py::employee_email, 비밀번호 찾기와 같은 조회),
    그 이메일의 계정으로 로그인한다. 계정이 없으면 만들지 않는다 — SSO 로 본인 확인은 끝났으므로
    "등록된 계정이 없다, 회원가입하라"고 안내하며 로그인 화면을 보여 준다.

사용자 PC 의 IP
    X-Forwarded-For 의 첫 값, 없으면 접속 주소. 프록시 뒤에 있으면 프록시가 이 헤더를 넘겨야 한다 —
    안 넘기면 프록시 자신의 주소가 SSO 서버로 가서 거절된다.

로그
    사번·IP·판정 결과는 남기고, k 와 암호화한 값은 남기지 않는다. uvicorn 접근 로그에 찍히는
    `/login?…&k=…` 의 k 값도 가린다(_RedactLoginQuery).

설정은 utils/sso_client.py 상단 참조(SSO_ENABLED, SSO_URL, SSO_TIMEOUT). 꺼져 있으면 이 경로 자체를 등록하지 않는다.
"""

import asyncio
import ipaddress
import logging
import re
import urllib.parse

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import RedirectResponse

from open_webui.constants import ERROR_MESSAGES
from open_webui.env import AUDIT_UVICORN_LOGGER_NAMES, WEBUI_AUTH_COOKIE_SAME_SITE, WEBUI_AUTH_COOKIE_SECURE
from open_webui.internal.db import get_async_session
from open_webui.models.auths import Auths
from open_webui.models.config import Config
from open_webui.models.users import Users
from open_webui.utils import mailer, sso_client
from open_webui.utils.auth import create_signin_response
from open_webui.utils.misc import parse_duration
from open_webui.utils.rate_limit import RateLimiter

log = logging.getLogger(__name__)

# SSO 를 켰는데 주소가 없으면 여기서 기동이 멈춘다
sso_client.require_config()

router = APIRouter()

# 인증 없이 열려 있고 호출마다 SSO 서버로 요청이 나가므로 IP 기준으로 묶는다
ip_limiter = RateLimiter(limit=30, window=60)

NO_ACCOUNT = ERROR_MESSAGES.SSO_ACCOUNT_NOT_FOUND

MAX_EMPNO_LENGTH = 64
MAX_K_LENGTH = 1024


####################
# 접근 로그에서 k 가리기
####################

_K_PARAM = re.compile(r'([?&]k=)[^&\s]*', re.IGNORECASE)


class _RedactLoginQuery(logging.Filter):
    """uvicorn 접근 로그의 `GET /login?empno=…&k=…` 에서 k 값을 가린다."""

    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn 접근 로그의 인자: (접속 주소, 메서드, 쿼리 포함 경로, HTTP 버전, 상태 코드)
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and args[2].startswith('/login'):
            record.args = (*args[:2], _K_PARAM.sub(r'\1***', args[2]), *args[3:])
        return True


for _name in {'uvicorn.access', *AUDIT_UVICORN_LOGGER_NAMES}:
    _logger = logging.getLogger(_name.strip())
    if not any(isinstance(f, _RedactLoginQuery) for f in _logger.filters):
        _logger.addFilter(_RedactLoginQuery())


####################
# 도우미
####################


def _valid_ip(value: str) -> str:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return ''


def client_ip(request: Request) -> tuple[str, str]:
    """사용자 PC 의 IP 와 그 출처('xff' | 'remote'). X-Forwarded-For 의 첫 값이 우선이다."""
    forwarded = request.headers.get('x-forwarded-for', '')
    first = _valid_ip(forwarded.split(',')[0]) if forwarded else ''
    if first:
        return first, 'xff'
    # 헤더가 없거나 주소 형식이 아니면 접속 주소를 쓴다
    return _valid_ip(request.client.host if request.client else ''), 'remote'


def _is_plain_ascii(value: str) -> bool:
    # 암호화가 한 글자 = 한 바이트를 전제로 한다
    return all(0x20 <= ord(ch) <= 0x7E for ch in value)


def _fail(reason: str, *, message: str = ERROR_MESSAGES.SSO_LOGIN_FAILED, **fields) -> RedirectResponse:
    """로그에는 원인을, 사용자에게는 정해진 문구만. 로그인 화면이 ?error= 를 읽어 안내한다."""
    details = ' '.join(f'{key}={value}' for key, value in fields.items())
    log.warning('SSO login failed: %s %s', reason, details)
    response = RedirectResponse(
        url=f'/auth?error={urllib.parse.quote(message)}', status_code=status.HTTP_302_FOUND
    )
    response.headers['Cache-Control'] = 'no-store'
    return response


####################
# API
####################


@router.get('/login')
async def sso_login(
    request: Request,
    empno: str | None = None,
    k: str | None = None,
    db: AsyncSession = Depends(get_async_session),
):
    empno = (empno or '').strip()
    k = (k or '').strip()
    if not empno or not k:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail='empno and k are required')
    if len(empno) > MAX_EMPNO_LENGTH or len(k) > MAX_K_LENGTH or not _is_plain_ascii(empno) or not _is_plain_ascii(k):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail='invalid empno or k')

    ip, ip_source = client_ip(request)
    if await ip_limiter.is_limited(request.app.state.redis, f'sso_login:ip:{ip or "unknown"}'):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=ERROR_MESSAGES.RATE_LIMIT_EXCEEDED)
    if not ip:
        return _fail('client ip unavailable', empno=empno)

    # SSO 서버 호출은 블로킹이라 스레드로 돌린다. authenticate 는 예외를 올리지 않는다
    result = await asyncio.to_thread(sso_client.authenticate, empno, k, ip)
    if not result.ok:
        return _fail(result.reason, empno=empno, ip=ip, ip_source=ip_source, msg=repr(result.msg))

    # 사번 → 직원 스냅샷의 이메일 → 계정.
    # 여기부터는 SSO 가 본인임을 확인한 뒤라, 계정이 없으면 그 사실을 알려 회원가입으로 이끈다
    try:
        email = (mailer.employee_email(empno) or '').strip().lower()
    except Exception as e:
        return _fail(f'employee snapshot unavailable ({type(e).__name__}: {e})', empno=empno)
    if not email:
        return _fail('no email mapped to this employee number', message=NO_ACCOUNT, empno=empno)

    user = await Users.get_user_by_email(email, db=db)
    if not user:
        return _fail('no account for the mapped email', message=NO_ACCOUNT, empno=empno)
    # 보관(archive)된 계정은 로그인이 막힌 계정이다 (0.14.1: auth.active 가 user.archived_at 으로 바뀌었다)
    auth = await Auths.get_auth_by_id(user.id, db=db)
    if not auth or user.archived_at:
        return _fail('account is not active', empno=empno, user=user.id)

    try:
        session = await create_signin_response(request, user, db=db, source='sso', auth=auth)
    except HTTPException as e:
        return _fail(f'session not issued ({e.status_code}: {e.detail})', empno=empno, user=user.id)

    # 여기부터는 OAuth 콜백과 같은 방식으로 세션을 화면에 넘긴다
    response = RedirectResponse(url='/auth', status_code=status.HTTP_302_FOUND)
    response.headers['Cache-Control'] = 'no-store'

    if session.get('next_step'):
        response.delete_cookie('token')
        if session['next_step'] == 'pending':
            response.headers['location'] = '/auth?pending=1'
        else:
            from open_webui.routers.mfa import CHALLENGE_COOKIE

            response.set_cookie(
                CHALLENGE_COOKIE,
                session['challenge_token'],
                max_age=300,
                httponly=True,
                path='/api/v1/auths/mfa',
                secure=WEBUI_AUTH_COOKIE_SECURE,
                samesite=WEBUI_AUTH_COOKIE_SAME_SITE,
            )
            response.headers['location'] = '/auth?mfa=1'
        log.info('SSO login needs %s: empno=%s user=%s ip=%s', session['next_step'], empno, user.id, ip)
        return response

    expires_delta = parse_duration(await Config.get('auth.jwt_expiry'))
    response.set_cookie(
        'token',
        session['token'],
        # 로그인 화면의 스크립트가 이 쿠키를 읽어 세션을 시작한다(OAuth 콜백과 같다)
        httponly=False,
        samesite=WEBUI_AUTH_COOKIE_SAME_SITE,
        secure=WEBUI_AUTH_COOKIE_SECURE,
        **({'max_age': int(expires_delta.total_seconds())} if expires_delta else {}),
    )
    log.info('SSO login succeeded: empno=%s user=%s ip=%s ip_source=%s', empno, user.id, ip, ip_source)
    return response
