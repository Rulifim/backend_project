import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Header, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import config
from src.models.users.get_user import credentials_exception
from src.models.users.schema import TokenResponse
from src.models.users.utils import create_access_token

from . import UserSession


def check_origin(request: Request):
    origin = request.headers.get("origin")
    if origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}":
        raise HTTPException(status_code=403, detail="Invalid origin")


def csrf_token(refresh: str) -> str:
    key = config.auth_config.SECRET_KEY.get_secret_value().encode()
    return hmac.digest(key, refresh.encode(), "sha256").hex()


def check_csrf(
    request: Request, x_csrf_token: str | None = Header(default=None)
) -> str:
    check_origin(request)
    refresh = request.cookies.get("refresh_token", "")
    if not refresh or len(refresh) > 128:
        raise credentials_exception()
    expected = csrf_token(refresh).encode()
    cookie = request.cookies.get("csrf_token", "")
    if not hmac.compare_digest(cookie.encode(), expected) or not hmac.compare_digest(
        (x_csrf_token or "").encode(), expected
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    return hashlib.sha256(refresh.encode()).hexdigest()


def clear_cookies(request: Request, response: Response):
    secure = config.auth_config.COOKIE_SECURE or request.url.scheme == "https"
    response.delete_cookie("refresh_token", path="/auth", secure=secure, httponly=True)
    response.delete_cookie("csrf_token", path="/", secure=secure)
    response.headers["Cache-Control"] = "no-store"


def issue_tokens(
    request: Request, response: Response, login: UserSession, refresh: str
) -> TokenResponse:
    settings = config.auth_config
    expires_at = login.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    remaining = max(0, int((expires_at - datetime.now(UTC)).total_seconds()))
    secure = settings.COOKIE_SECURE or request.url.scheme == "https"
    csrf = csrf_token(refresh)
    response.set_cookie(
        "refresh_token",
        refresh,
        max_age=remaining,
        path="/auth",
        secure=secure,
        httponly=True,
        samesite="lax",
    )
    response.set_cookie(
        "csrf_token",
        csrf,
        max_age=remaining,
        secure=secure,
        samesite="lax",
    )
    response.headers["X-CSRF-Token"] = csrf
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=create_access_token(login.user_id, login.id),
        expires_in=min(settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, remaining),
    )


async def start_session(
    request: Request, response: Response, session: AsyncSession, user_id: int
) -> TokenResponse:
    refresh = secrets.token_urlsafe(32)
    lifetime = timedelta(days=config.auth_config.REFRESH_TOKEN_EXPIRE_DAYS)
    login = UserSession(
        id=secrets.token_hex(16),
        user_id=user_id,
        refresh_hash=hashlib.sha256(refresh.encode()).hexdigest(),
        expires_at=datetime.now(UTC) + lifetime,
    )
    session.add(login)
    result = issue_tokens(request, response, login, refresh)
    await session.commit()
    return result
