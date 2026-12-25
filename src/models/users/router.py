import hashlib
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_session
from src.models.sessions import UserSession
from src.models.sessions.service import (
    check_csrf,
    check_origin,
    clear_cookies,
    issue_tokens,
    start_session,
)
from src.models.users import User

from .get_user import credentials_exception, get_current_user
from .schema import CreateUser, TokenResponse, UserResponse
from .utils import check_password, hash_password, password_hash

app = APIRouter(prefix="/users", tags=["users"])
auth_router = APIRouter(prefix="/auth", tags=["auth"])
dummy_password_hash = password_hash.hash(secrets.token_urlsafe(32))


@auth_router.post("/register", response_model=TokenResponse, status_code=201)
@app.post(
    "/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED
)
async def register(
    user_data: CreateUser,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    check_origin(request)
    query = select(User.id).where(User.username == user_data.username)
    existing = await session.scalar(query)
    if existing is not None:
        raise HTTPException(status_code=409, detail="Username is already registered")
    data = user_data.model_dump()
    data["password"] = await hash_password(user_data.password)
    user = User(**data)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409, detail="Username is already registered"
        ) from None
    return await start_session(request, response, session, user.id)


@auth_router.post("/login", response_model=TokenResponse)
@app.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    response: Response,
    form: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    check_origin(request)
    if len(form.username) > 128 or len(form.password) > 1024:
        raise credentials_exception()
    query = select(User).where(User.username == form.username)
    user = await session.scalar(query)

    stored_password = dummy_password_hash
    if user is not None:
        stored_password = user.password
    valid = await check_password(form.password, stored_password)
    if user is None or not valid:
        raise credentials_exception()
    return await start_session(request, response, session, user.id)


@auth_router.get("/me", response_model=UserResponse)
@app.get("/get", response_model=UserResponse)
async def get_user(user: User = Depends(get_current_user)) -> User:
    return user


@auth_router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    request: Request,
    response: Response,
    refresh_hash: str = Depends(check_csrf),
    session: AsyncSession = Depends(get_session),
):
    refresh = secrets.token_urlsafe(32)
    statement = (
        update(UserSession)
        .where(
            UserSession.refresh_hash == refresh_hash,
            UserSession.expires_at > datetime.now(UTC),
        )
        .values(refresh_hash=hashlib.sha256(refresh.encode()).hexdigest())
        .returning(UserSession)
    )
    login = await session.scalar(statement)
    if login is None:
        raise credentials_exception()
    result = issue_tokens(request, response, login, refresh)
    await session.commit()
    return result


@auth_router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    refresh_hash: str = Depends(check_csrf),
    session: AsyncSession = Depends(get_session),
):
    statement = delete(UserSession).where(
        UserSession.refresh_hash == refresh_hash,
        UserSession.expires_at > datetime.now(UTC),
    )
    if await session.scalar(statement.returning(UserSession.id)) is None:
        raise credentials_exception()
    await session.commit()
    clear_cookies(request, response)


@auth_router.post("/logout-all", status_code=204)
async def logout_all(
    request: Request,
    response: Response,
    refresh_hash: str = Depends(check_csrf),
    session: AsyncSession = Depends(get_session),
):
    statement = select(UserSession.user_id).where(
        UserSession.refresh_hash == refresh_hash,
        UserSession.expires_at > datetime.now(UTC),
    )
    user_id = await session.scalar(statement)
    if user_id is None:
        raise credentials_exception()
    await session.execute(delete(UserSession).where(UserSession.user_id == user_id))
    await session.commit()
    clear_cookies(request, response)
