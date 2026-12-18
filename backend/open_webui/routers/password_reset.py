"""
비밀번호 재설정 — 메일로 받은 임시 비밀번호(6자리 인증코드)로 본인 확인 후 새 비밀번호를 정한다.

본인은 사원번호 또는 이메일로 알린다(identifier_mode). 사원번호 방식은 로그인 아이디(이메일)를 잊은 사람도
쓸 수 있고, 변경이 끝나면 응답으로 아이디를 알려 준다. 화면과 메일에서는 이 코드를 '임시 비밀번호'라고 부르지만
로그인에는 쓸 수 없고 재설정 확인에만 쓴다.

흐름
    1) POST /api/v1/auths/password/reset/request  {email}
       계정이 있든 없든 같은 응답을 준다(계정 존재 여부를 알려 주지 않는다). 대상 계정이면
       6자리 코드를 만들어 해시만 보관하고 메일로 보낸다. 이 단계에서는 계정에 아무 변화가 없다.
    2) POST /api/v1/auths/password/reset/verify   {email 또는 employee_no, code}
       코드만 먼저 확인한다. 맞으면 로그인 아이디를 돌려준다(코드는 소모하지 않는다).
    3) POST /api/v1/auths/password/reset/confirm  {email 또는 employee_no, code, new_password}
       코드와 비밀번호 정책(utils/auth.py::validate_password)을 확인한 뒤 비밀번호를 바꾼다.
       업스트림의 비밀번호 변경과 같은 경로라 그 계정의 기존 세션은 전부 무효가 된다.
       자동 로그인은 하지 않는다.

임시 비밀번호를 보내는 방식을 쓰지 않은 이유: 요청 즉시 기존 비밀번호가 바뀌므로 남의
이메일만 입력해도 그 사람의 로그인을 막을 수 있고, 메일에 비밀번호가 평문으로 남는다.

대상 계정
    로컬 비밀번호로 로그인하는 계정만. OAuth 연동 계정과 LDAP 계정(비밀번호 칸이 해시가 아님)은
    제외한다 — 재설정하면 외부 인증을 우회하는 로컬 비밀번호가 생기기 때문이다.
    관리자 계정은 기본 포함(PASSWORD_RESET_ALLOW_ADMIN 으로 제외 가능).

코드 보관
    Redis 가 있으면 Redis, 없으면 프로세스 메모리(업스트림 RateLimiter 와 같은 방식).
    DB 테이블을 만들지 않았으므로 마이그레이션이 없다. 재기동하면 발급된 코드는 사라진다
    (다시 요청하면 된다). 워커·복제본이 여럿이면 Redis 가 필요하다 — 업스트림의 다중 워커
    요건과 같다.

시간 판정은 전부 서버에서 한다. 화면은 응답의 expires_in / resend_after 를 안내용으로만 쓴다.

Environment:
    PASSWORD_RESET_ENABLED          – 기능 사용 여부 (기본 false). 메일 발송 설정이 없으면 켜도 꺼진 것으로 본다
    PASSWORD_RESET_CODE_TTL         – 인증코드 유효 시간 초 (기본 600)
    PASSWORD_RESET_MAX_ATTEMPTS     – 코드 하나당 허용하는 입력 실패 횟수 (기본 5). 넘으면 코드 폐기
    PASSWORD_RESET_RESEND_INTERVAL  – 같은 계정에 코드를 다시 보내기까지의 최소 간격 초 (기본 60)
    PASSWORD_RESET_REQUEST_LIMIT    – 이메일 주소 하나당 15분 동안 받을 수 있는 요청 수 (기본 3). 변경에 성공하면 0 으로 되돌린다
    PASSWORD_RESET_ALLOW_ADMIN      – 관리자 계정도 재설정 허용 (기본 true)
    PASSWORD_RESET_MAIL_NAME        – 화면 안내에 쓰는 메일 이름 (비우면 '사내 메일'). 예: "<이름>로 임시 비밀번호를 보냈습니다"
    PASSWORD_RESET_IDENTIFIER       – 본인을 무엇으로 입력받나: auto(기본) | employee_no | email.
                                      auto 는 메일 API 방식이면 사원번호, 아니면 이메일이다
    메일 발송 설정(MAIL_API_* 또는 SMTP_*)은 utils/mailer.py 참조. 메일 API 방식은 받는 사람을
    사원번호로 지정하므로, 인사 스냅샷에서 사원번호를 찾을 수 없는 계정에는 메일이 가지 않는다.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from open_webui.config import ENABLE_PASSWORD_AUTH
from open_webui.constants import ERROR_MESSAGES
from open_webui.env import (
    REDIS_KEY_PREFIX,
    WEBUI_AUTH,
    WEBUI_AUTH_TRUSTED_EMAIL_HEADER,
    WEBUI_NAME,
    WEBUI_SECRET_KEY,
)
from open_webui.events import EVENTS, publish_event
from open_webui.internal.db import get_async_session
from open_webui.models.auths import Auths
from open_webui.models.users import Users
from open_webui.utils import mailer
from open_webui.utils.auth import get_password_hash, validate_password
from open_webui.utils.rate_limit import RateLimiter

log = logging.getLogger(__name__)


def _int_env(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.getenv(name, '') or default))
    except ValueError:
        log.warning('%s 값이 숫자가 아니라 기본값 %s 을(를) 쓴다', name, default)
        return default


PASSWORD_RESET_ENABLED = os.getenv('PASSWORD_RESET_ENABLED', 'false').lower() == 'true'
PASSWORD_RESET_CODE_TTL = _int_env('PASSWORD_RESET_CODE_TTL', 600, minimum=1)
PASSWORD_RESET_MAX_ATTEMPTS = _int_env('PASSWORD_RESET_MAX_ATTEMPTS', 5, minimum=1)
PASSWORD_RESET_RESEND_INTERVAL = _int_env('PASSWORD_RESET_RESEND_INTERVAL', 60)
PASSWORD_RESET_REQUEST_LIMIT = _int_env('PASSWORD_RESET_REQUEST_LIMIT', 3, minimum=1)
PASSWORD_RESET_ALLOW_ADMIN = os.getenv('PASSWORD_RESET_ALLOW_ADMIN', 'true').lower() == 'true'
PASSWORD_RESET_IDENTIFIER = os.getenv('PASSWORD_RESET_IDENTIFIER', 'auto').strip().lower() or 'auto'
# 화면 안내에 쓰는 메일 이름. 사내 메일 시스템의 이름은 저장소에 적지 않고 배포 compose 에서만 넣는다
PASSWORD_RESET_MAIL_NAME = os.getenv('PASSWORD_RESET_MAIL_NAME', '').strip()[:40]

CODE_LENGTH = 6
LIMIT_WINDOW = 15 * 60

# 이메일 주소 기준(계정 존재 여부와 무관하게 센다 — 응답 차이로 계정을 알아낼 수 없게)
request_limiter = RateLimiter(limit=PASSWORD_RESET_REQUEST_LIMIT, window=LIMIT_WINDOW)
confirm_limiter = RateLimiter(limit=10, window=LIMIT_WINDOW)
# IP 기준. 사용자들이 프록시 한 대 뒤에서 같은 IP 로 보일 수 있어 넉넉하게 둔다
ip_limiter = RateLimiter(limit=100, window=LIMIT_WINDOW)

if PASSWORD_RESET_ENABLED and not mailer.is_configured():
    log.warning('PASSWORD_RESET_ENABLED=true 이지만 메일 발송 설정(MAIL_API_URL, 또는 SMTP_HOST 와 발신 주소)이 없어 비밀번호 재설정을 끈다')


def is_enabled() -> bool:
    """재설정 기능이 실제로 쓸 수 있는 상태인지 (/api/config 의 features 로도 노출된다)."""
    return bool(
        PASSWORD_RESET_ENABLED
        and mailer.is_configured()
        and WEBUI_AUTH
        and ENABLE_PASSWORD_AUTH
        # 신뢰 헤더 인증은 비밀번호를 프록시가 관리한다
        and not WEBUI_AUTH_TRUSTED_EMAIL_HEADER
    )


def identifier_mode() -> str:
    """본인을 무엇으로 입력받는지: 'employee_no' | 'email' (/api/config 의 features 로도 노출된다).

    사원번호 방식은 로그인 아이디(이메일)를 잊은 사람도 쓸 수 있다. 사원번호로 직원 스냅샷에서 이메일을 찾고,
    그 이메일의 계정에 임시 비밀번호를 보낸 뒤, 확인이 끝나면 아이디를 알려 준다. 스냅샷이 있어야 하므로
    기본(auto)은 메일 API 방식일 때만 사원번호다.
    """
    if PASSWORD_RESET_IDENTIFIER in ('employee_no', 'email'):
        return PASSWORD_RESET_IDENTIFIER
    return 'employee_no' if mailer.transport() == 'api' else 'email'


def _identify(email: str | None, employee_no: str | None) -> tuple[str, str]:
    """입력값 → (한도·로그에 쓰는 식별자, 계정을 찾을 이메일). 이메일을 구하지 못하면 빈 문자열."""
    if identifier_mode() == 'employee_no':
        number = (employee_no or '').strip()[:64]
        if not number:
            return '', ''
        try:
            found = mailer.employee_email(number) or ''
        except Exception as e:
            log.error('Password reset: 사원번호로 이메일을 찾지 못했다 cause=%s: %s', type(e).__name__, e)
            found = ''
        return number.lower(), found.strip().lower()
    address = (email or '').strip().lower()[:254]
    return address, address


def _log_id(identifier: str) -> str:
    """로그에 남길 식별자. 사원번호는 그대로, 이메일은 앞부분만."""
    return identifier if identifier_mode() == 'employee_no' else _mask_email(identifier)


####################
# 코드 보관
####################


class _CodeStore:
    """사용자별 코드 1건. 값: {'hash', 'expires_at', 'created_at', 'attempts'}"""

    def __init__(self):
        self._memory: dict[str, dict] = {}

    @staticmethod
    def _key(user_id: str) -> str:
        return f'{REDIS_KEY_PREFIX}:auth:password_reset:{user_id}'

    async def put(self, redis, user_id: str, entry: dict) -> None:
        if redis is not None:
            try:
                ttl = max(1, entry['expires_at'] - int(time.time()))
                await redis.set(self._key(user_id), json.dumps(entry), ex=ttl)
                await redis.delete(f'{self._key(user_id)}:attempts')
                return
            except Exception:
                log.exception('Password reset: Redis 저장 실패, 프로세스 메모리에 보관한다')
        now = int(time.time())
        for stale in [k for k, v in self._memory.items() if v['expires_at'] <= now]:
            del self._memory[stale]
        self._memory[user_id] = {**entry, 'attempts': 0}

    async def get(self, redis, user_id: str) -> dict | None:
        entry = None
        if redis is not None:
            try:
                raw = await redis.get(self._key(user_id))
                if raw:
                    entry = json.loads(raw)
                    entry['attempts'] = int(await redis.get(f'{self._key(user_id)}:attempts') or 0)
            except Exception:
                log.exception('Password reset: Redis 조회 실패')
        if entry is None:
            entry = self._memory.get(user_id)
        if entry and entry['expires_at'] <= int(time.time()):
            await self.delete(redis, user_id)
            return None
        return entry

    async def add_attempt(self, redis, user_id: str) -> int:
        """실패 횟수를 1 올리고 올린 뒤의 값을 돌려준다. 비교보다 먼저 호출해 동시 요청으로 한도를 넘지 못하게 한다."""
        if redis is not None:
            try:
                key = f'{self._key(user_id)}:attempts'
                count = int(await redis.incr(key))
                await redis.expire(key, PASSWORD_RESET_CODE_TTL)
                return count
            except Exception:
                log.exception('Password reset: Redis 갱신 실패')
        entry = self._memory.get(user_id)
        if entry is None:
            return PASSWORD_RESET_MAX_ATTEMPTS + 1
        entry['attempts'] = entry.get('attempts', 0) + 1
        return entry['attempts']

    async def clear_attempts(self, redis, user_id: str) -> None:
        """맞는 코드를 넣었으면 실패 횟수를 0 으로 되돌린다 (확인 → 비밀번호 설정 두 단계에서 같은 코드를 다시 쓴다)."""
        if redis is not None:
            try:
                await redis.delete(f'{self._key(user_id)}:attempts')
            except Exception:
                log.exception('Password reset: Redis 갱신 실패')
        entry = self._memory.get(user_id)
        if entry is not None:
            entry['attempts'] = 0

    async def delete(self, redis, user_id: str) -> None:
        if redis is not None:
            try:
                await redis.delete(self._key(user_id), f'{self._key(user_id)}:attempts')
            except Exception:
                log.exception('Password reset: Redis 삭제 실패')
        self._memory.pop(user_id, None)


code_store = _CodeStore()
# 발송 태스크가 끝나기 전에 가비지 컬렉션되지 않도록 참조를 잡아 둔다
_mail_tasks: set[asyncio.Task] = set()


def _hash_code(user_id: str, code: str) -> str:
    return hmac.new(str(WEBUI_SECRET_KEY).encode(), f'{user_id}:{code}'.encode(), hashlib.sha256).hexdigest()


def _mask_email(email: str) -> str:
    """로그용. 주소 전체를 남기지 않는다."""
    local, _, domain = email.partition('@')
    return f'{local[:2]}***@{domain}' if domain else f'{email[:2]}***'


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else 'unknown'


async def _find_eligible_account(email: str, db: AsyncSession):
    """재설정 대상이면 (user, auth), 아니면 None. 이유는 호출한 쪽에 알려 주지 않는다."""
    user = await Users.get_user_by_email(email, db=db)
    if not user:
        return None
    if user.role == 'admin' and not PASSWORD_RESET_ALLOW_ADMIN:
        return None
    if user.oauth:
        return None
    # 보관(archive)된 계정은 로그인이 막힌 계정이다 (0.14.1: auth.active 가 user.archived_at 으로 바뀌었다)
    if user.archived_at:
        return None
    auth = await Auths.get_auth_by_id(user.id, db=db)
    if not auth:
        return None
    # 로컬 비밀번호 해시(bcrypt `$2…`, argon2 `$argon2…`)가 아니면 LDAP 등 외부 인증 계정이다
    if not (auth.password or '').startswith('$'):
        return None
    return user, auth


async def _send_code_mail(user_id: str, email: str, code: str) -> None:
    minutes = max(1, round(PASSWORD_RESET_CODE_TTL / 60))
    subject = f'[{WEBUI_NAME}] 임시 비밀번호 안내'
    usage = (
        f'{minutes}분 안에 비밀번호 재설정 화면에 입력하고 새 비밀번호를 정해 주세요. '
        '이 번호로는 로그인할 수 없습니다.'
    )
    notice = '본인이 요청하지 않았다면 이 메일을 무시하셔도 됩니다. 임시 비밀번호를 입력하기 전에는 비밀번호가 바뀌지 않습니다.'
    text = f'임시 비밀번호: {code}\n\n{usage}\n\n{notice}\n'
    # 메일 API 는 HTML 본문을 받는다. 메일 프로그램마다 지원 범위가 달라 인라인 스타일만 쓴다
    html = (
        '<div style="font-family:\'Malgun Gothic\',\'Apple SD Gothic Neo\',sans-serif;font-size:14px;line-height:1.7;color:#222">'
        '<p style="margin:0 0 8px">비밀번호 재설정에 쓸 임시 비밀번호입니다.</p>'
        f'<p style="margin:0 0 16px;font-size:26px;font-weight:bold;letter-spacing:6px">{code}</p>'
        f'<p style="margin:0 0 8px">{usage}</p>'
        f'<p style="margin:0;color:#777">{notice}</p>'
        '</div>'
    )
    try:
        await mailer.send_mail(email, subject, text, html=html, redact=[code])
        log.info('Password reset mail sent: user=%s via=%s', user_id, mailer.transport())
    except Exception as e:
        # 코드는 로그에 남기지 않는다. 원인(접속 거부, 릴레이 거부, 인증 실패, 인증서 오류, 사원번호 없음 등)을 한 줄로 남긴다
        log.error('Password reset mail failed: user=%s cause=%s: %s', user_id, type(e).__name__, e)


####################
# API
####################

router = APIRouter()


class PasswordResetRequestForm(BaseModel):
    # identifier_mode() 에 따라 둘 중 하나만 쓴다
    email: str | None = None
    employee_no: str | None = None


class PasswordResetVerifyForm(BaseModel):
    email: str | None = None
    employee_no: str | None = None
    code: str


class PasswordResetConfirmForm(BaseModel):
    email: str | None = None
    employee_no: str | None = None
    code: str
    new_password: str


def _require_enabled():
    if not is_enabled():
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=ERROR_MESSAGES.PASSWORD_RESET_DISABLED)


async def _clear_limit(limiter: RateLimiter, redis, key: str) -> None:
    """한도 계수를 지운다. 업스트림 RateLimiter 에는 초기화 기능이 없어(파일을 고치지 않으려고) 내부 구조를 직접 다룬다."""
    for counts in limiter._memory_store.values():
        counts.pop(key, None)
    if redis is not None:
        try:
            now = limiter._current_bucket()
            await redis.delete(*[limiter._bucket_key(key, now - i) for i in range(limiter.num_buckets + 1)])
        except Exception:
            log.exception('Password reset: Redis 한도 초기화 실패')


async def _check_limits(request: Request, limiter: RateLimiter, identifier: str):
    redis = request.app.state.redis
    # 두 한도를 모두 세고 나서 판정한다 (한쪽이 걸려도 다른 쪽 계수는 올라가야 한다)
    by_ip = await ip_limiter.is_limited(redis, f'password_reset:ip:{_client_ip(request)}')
    by_id = await limiter.is_limited(redis, f'password_reset:id:{identifier}')
    if by_ip or by_id:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=ERROR_MESSAGES.RATE_LIMIT_EXCEEDED)


@router.post('/reset/request')
async def request_password_reset(
    request: Request,
    form_data: PasswordResetRequestForm,
    db: AsyncSession = Depends(get_async_session),
):
    _require_enabled()
    identifier, email = _identify(form_data.email, form_data.employee_no)
    await _check_limits(request, request_limiter, identifier)

    # 계정 유무와 무관하게 같은 응답을 돌려준다 (사원번호에 맞는 이메일·계정이 없어도 같다)
    response = {
        'status': True,
        'expires_in': PASSWORD_RESET_CODE_TTL,
        'resend_after': PASSWORD_RESET_RESEND_INTERVAL,
    }

    account = await _find_eligible_account(email, db) if email else None
    if not account:
        log.info(
            'Password reset requested for unknown or ineligible account: id=%s ip=%s', _log_id(identifier), _client_ip(request)
        )
        return response
    user, _ = account

    redis = request.app.state.redis
    now = int(time.time())
    existing = await code_store.get(redis, user.id)
    if existing and now - existing['created_at'] < PASSWORD_RESET_RESEND_INTERVAL:
        # 재발송 간격 안의 요청은 새 코드를 만들지 않는다 (이미 보낸 코드가 그대로 유효)
        log.info('Password reset resend suppressed: user=%s ip=%s', user.id, _client_ip(request))
        return response

    code = f'{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}'
    await code_store.put(
        redis,
        user.id,
        {'hash': _hash_code(user.id, code), 'expires_at': now + PASSWORD_RESET_CODE_TTL, 'created_at': now},
    )
    log.info('Password reset code issued: user=%s id=%s ip=%s', user.id, _log_id(identifier), _client_ip(request))

    # 발송은 응답과 분리한다 — 메일 서버 응답 시간으로 계정 유무가 드러나지 않게
    task = asyncio.create_task(_send_code_mail(user.id, user.email, code))
    _mail_tasks.add(task)
    task.add_done_callback(_mail_tasks.discard)
    return response


def _invalid_code() -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail=ERROR_MESSAGES.PASSWORD_RESET_INVALID_CODE)


async def _check_code(request: Request, email: str, code: str, db: AsyncSession):
    """코드가 맞으면 (user, auth, entry). 계정이 없든, 발급된 코드가 없든, 틀렸든 같은 오류를 낸다."""
    redis = request.app.state.redis
    account = await _find_eligible_account(email, db) if email else None
    if not account:
        raise _invalid_code()
    user, auth = account

    entry = await code_store.get(redis, user.id)
    if not entry:
        raise _invalid_code()

    attempts = await code_store.add_attempt(redis, user.id)
    if attempts > PASSWORD_RESET_MAX_ATTEMPTS:
        await code_store.delete(redis, user.id)
        log.warning('Password reset code discarded after too many attempts: user=%s ip=%s', user.id, _client_ip(request))
        raise _invalid_code()

    if not hmac.compare_digest(entry['hash'], _hash_code(user.id, code.strip())):
        log.warning(
            'Password reset wrong code: user=%s attempt=%s/%s ip=%s',
            user.id,
            attempts,
            PASSWORD_RESET_MAX_ATTEMPTS,
            _client_ip(request),
        )
        raise _invalid_code()

    # 맞혔으면 실패 횟수를 되돌린다 — 확인 단계에서 맞힌 뒤 비밀번호 설정 단계에서 같은 코드를 다시 보내기 때문
    await code_store.clear_attempts(redis, user.id)
    return user, auth, entry


@router.post('/reset/verify')
async def verify_password_reset(
    request: Request,
    form_data: PasswordResetVerifyForm,
    db: AsyncSession = Depends(get_async_session),
):
    """임시 비밀번호만 먼저 확인한다. 맞으면 로그인 아이디를 알려 주고, 화면은 그때 새 비밀번호 입력란을 보여 준다.

    코드는 소모하지 않는다(비밀번호를 바꿀 때 /reset/confirm 이 같은 코드를 다시 확인하고 그때 지운다).
    아이디만 잊은 사람은 여기서 아이디를 보고 돌아가도 된다.
    """
    _require_enabled()
    identifier, email = _identify(form_data.email, form_data.employee_no)
    await _check_limits(request, confirm_limiter, identifier)

    user, _, entry = await _check_code(request, email, form_data.code, db)
    log.info('Password reset code verified: user=%s id=%s ip=%s', user.id, _log_id(identifier), _client_ip(request))
    return {'status': True, 'email': user.email, 'expires_in': max(0, entry['expires_at'] - int(time.time()))}


@router.post('/reset/confirm')
async def confirm_password_reset(
    request: Request,
    form_data: PasswordResetConfirmForm,
    db: AsyncSession = Depends(get_async_session),
):
    _require_enabled()
    identifier, email = _identify(form_data.email, form_data.employee_no)
    await _check_limits(request, confirm_limiter, identifier)

    invalid = _invalid_code()
    redis = request.app.state.redis

    # 비밀번호 정책은 계정을 찾기 전에, 입력값만으로 먼저 본다. 계정을 찾은 뒤에 보면 "정책 오류가
    # 나오면 있는 계정, 코드 오류가 나오면 없는 계정"으로 계정 유무가 드러난다. 코드를 소모하기
    # 전이라 정책에 걸려도 같은 코드로 다시 시도할 수 있다.
    try:
        # 이메일로 입력받는 방식이면 그 주소의 아이디 부분이 비밀번호에 들었는지도 여기서 본다.
        # 사원번호 방식은 찾아낸 이메일을 쓰면 계정 유무가 드러나므로 일반 규칙만 본다.
        validate_password(form_data.new_password, {'email': email} if identifier_mode() == 'email' else None)
    except Exception as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    user, auth, _ = await _check_code(request, email, form_data.code, db)

    # 코드가 맞았으니 본인이다. 이름이 들어간 비밀번호 같은 계정 정보 기반 규칙은 여기서 본다
    # (코드는 아직 지우지 않았으므로 비밀번호만 고쳐 다시 보내면 된다).
    try:
        validate_password(form_data.new_password, {'email': user.email, 'name': user.name})
    except Exception as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    # 코드는 한 번만 쓴다. 비밀번호를 바꾸기 전에 먼저 지운다
    await code_store.delete(redis, user.id)

    hashed = await get_password_hash(form_data.new_password)
    try:
        # 업스트림 경로 그대로: session_stamp 가 바뀌어 이 계정의 기존 토큰이 전부 무효가 된다
        success = await Auths.update_user_password_by_id(user.id, hashed, current_auth=auth, db=db)
    except ValueError:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=ERROR_MESSAGES.PASSWORD_RESET_INVALID_CODE) from None
    if not success:
        raise invalid

    await Auths.update_user_token_jti_by_id(user.id, None, db=db)

    from open_webui.socket.main import disconnect_user_sessions

    await disconnect_user_sessions(user.id)
    await publish_event(
        request,
        EVENTS.AUTH_PASSWORD_CHANGED,
        actor=user,
        subject_id=user.id,
        subject_type='user',
    )
    # 본인 확인이 끝났으므로 이 주소의 요청·확인 횟수를 처음으로 되돌린다
    # (바꾼 직후 다시 잊어도 15분을 기다리지 않게). IP 기준 한도는 여러 사람이 같이 쓰므로 그대로 둔다.
    for limiter in (request_limiter, confirm_limiter):
        await _clear_limit(limiter, redis, f'password_reset:id:{identifier}')
    log.info('Password reset completed: user=%s id=%s ip=%s', user.id, _log_id(identifier), _client_ip(request))
    # 본인 확인이 끝났으므로 로그인 아이디를 알려 준다 (아이디를 잊고 사원번호로 들어온 사람을 위해)
    return {'status': True, 'email': user.email}
