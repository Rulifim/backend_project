from datetime import UTC, datetime

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import config
from src.db import get_session
from src.models.sessions import UserSession
from src.models.users import User

from .utils import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


def credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    claims = decode_access_token(token)
    if claims is None:
        raise credentials_exception()
    user_id, session_id = claims
    statement = (
        select(User)
        .join(UserSession)
        .where(
            User.id == user_id,
            UserSession.id == session_id,
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    user = await session.scalar(statement)
    if user is None:
        raise credentials_exception()
    return user


async def get_admin(user: User = Depends(get_current_user)) -> User:
    if user.id not in config.auth_config.ADMIN_USER_IDS:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user
