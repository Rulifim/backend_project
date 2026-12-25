import json
from datetime import UTC, datetime, timedelta

import jwt
from jwcrypto import jwe, jwk
from jwcrypto.common import JWException
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from starlette.concurrency import run_in_threadpool

from src.config import config

password_hash = PasswordHash.recommended()
encryption_key = jwk.JWK(
    kty="oct", k=config.auth_config.ENCRYPTION_KEY.get_secret_value().rstrip("=")
)


async def hash_password(password: str) -> str:
    return await run_in_threadpool(password_hash.hash, password)


async def check_password(password: str, hashed_password: str) -> bool:
    try:
        return await run_in_threadpool(password_hash.verify, password, hashed_password)
    except (UnknownHashError, ValueError):
        return False


def create_access_token(user_id: int, session_id: str) -> str:
    now = datetime.now(UTC)
    settings = config.auth_config
    payload = {
        "sub": str(user_id),
        "sid": session_id,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "token_type": "access",
    }
    signed_token = jwt.encode(
        payload, settings.SECRET_KEY.get_secret_value(), algorithm=settings.ALGORITHM
    )
    encrypted = jwe.JWE(
        signed_token.encode("utf-8"),
        protected=json.dumps({"alg": "dir", "enc": "A256GCM", "cty": "JWT"}),
        algs=["dir", "A256GCM"],
    )
    encrypted.add_recipient(encryption_key)
    return encrypted.serialize(compact=True)


def decode_access_token(token: str) -> tuple[int, str] | None:
    if len(token) > 8192 or token.count(".") != 4:
        return None
    try:
        encrypted = jwe.JWE(algs=["dir", "A256GCM"])
        encrypted.deserialize(token, key=encryption_key)
        if encrypted.jose_header.get("cty") != "JWT":
            return None
        settings = config.auth_config
        payload = jwt.decode(
            encrypted.payload,
            settings.SECRET_KEY.get_secret_value(),
            algorithms=[settings.ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={
                "require": ["sub", "sid", "iat", "exp", "iss", "aud", "token_type"]
            },
        )
        subject = payload["sub"]
        if payload["token_type"] != "access":
            return None
        if (
            not isinstance(subject, str)
            or not subject.isascii()
            or not subject.isdecimal()
        ):
            return None
        session_id = payload["sid"]
        if not isinstance(session_id, str) or len(session_id) != 32:
            return None
        if any(c not in "0123456789abcdef" for c in session_id):
            return None
        user_id = int(subject)
        if user_id <= 0:
            return None
        return user_id, session_id
    except (jwt.InvalidTokenError, JWException, ValueError, TypeError, KeyError):
        return None
