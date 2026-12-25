import base64
import datetime
import json
import os
import secrets

import jwt
import pytest
from fastapi.testclient import TestClient
from jwcrypto import jwe, jwk
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ.update(
    ENV_FILE=".env.does-not-exist",
    DATABASE_URL="sqlite+aiosqlite://",
    REDIS_URL="",
    COOKIE_SECURE="false",
    MAINTENANCE_MODE="false",
    BLOCKED_IPS="[]",
    RATE_LIMIT_REQUESTS="100",
    RATE_LIMIT_SECONDS="60",
    SECRET_KEY=secrets.token_urlsafe(48),
    ENCRYPTION_KEY=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
    ALGORITHM="HS256",
    ADMIN_USER_IDS="[]",
    ACCESS_TOKEN_EXPIRE_MINUTES="30",
    JWT_ISSUER="test-issuer",
    JWT_AUDIENCE="test-audience",
)

from src.config import AuthConfig, config
from src.db import Base, get_session
from src.main import app
from src.models.users import User
from src.models.users.utils import (
    check_password,
    create_access_token,
    decode_access_token,
    encryption_key,
)
from src.monitoring import request_monitor


@pytest.fixture
def client():
    request_monitor.reset()
    with TestClient(app) as client:
        engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
        sessions = async_sessionmaker(engine, expire_on_commit=False)

        async def setup():
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        async def override_session():
            async with sessions() as session:
                yield session

        client.portal.call(setup)
        app.dependency_overrides[get_session] = override_session
        client.sessions = sessions
        try:
            yield client
        finally:
            app.dependency_overrides.clear()
            client.portal.call(engine.dispose)


def register(client, username="alice", path="/users/register"):
    return client.post(
        path,
        json={
            "username": username,
            "name": "Alice",
            "surname": "Example",
            "address": "Example street",
            "password": "a-long-password",
        },
    )


def test_registration_login_profile_and_password_storage(client):
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 1800
    assert len(body["access_token"].split(".")) == 5
    profile = client.get("/users/get", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert profile.status_code == 200
    assert profile.json()["username"] == "alice"
    assert "password" not in profile.json()

    async def stored_password():
        async with client.sessions() as session:
            user = await session.scalar(select(User))
            assert user.password != "a-long-password"
            assert await check_password("a-long-password", user.password)

    client.portal.call(stored_password)
    login = client.post("/users/login", data={"username": "alice", "password": "a-long-password"})
    assert login.status_code == 200
    assert client.get("/users/get", headers={"Authorization": f"Bearer {login.json()['access_token']}"}).status_code == 200


def test_duplicate_and_invalid_passwords(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 409
    for username in ["alice", "unknown"]:
        response = client.post("/users/login", data={"username": username, "password": "incorrect"})
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_missing_invalid_and_query_tokens(client):
    token = register(client).json()["access_token"]
    assert client.get("/users/get").status_code == 401
    assert client.get("/users/get", params={"token": token}).status_code == 401
    parts = token.split(".")
    parts[3] = ("A" if parts[3][0] != "A" else "B") + parts[3][1:]
    for invalid in ["invalid", ".".join(parts), token + "x", "x" * 9000]:
        response = client.get("/users/get", headers={"Authorization": f"Bearer {invalid}"})
        assert response.status_code == 401
    missing_user_token = create_access_token(999, "a" * 32)
    assert client.get("/users/get", headers={"Authorization": f"Bearer {missing_user_token}"}).status_code == 401


def wrap_signed_token(payload, signing_key=None, key=None, algorithm="HS256"):
    signed = jwt.encode(
        payload,
        signing_key or config.auth_config.SECRET_KEY.get_secret_value(),
        algorithm=algorithm,
    )
    encrypted = jwe.JWE(
        signed.encode(),
        protected=json.dumps({"alg": "dir", "enc": "A256GCM", "cty": "JWT"}),
        algs=["dir", "A256GCM"],
    )
    encrypted.add_recipient(key or encryption_key)
    return encrypted.serialize(compact=True)


@pytest.mark.parametrize("case", ["expired", "future", "issuer", "audience", "signature", "encryption", "subject", "type", "missing", "algorithm", "missing_sid", "invalid_sid"])
def test_invalid_encrypted_claims(case):
    now = datetime.datetime.now(datetime.UTC)
    payload = {
        "sub": "1", "iat": now, "exp": now + datetime.timedelta(minutes=30),
        "iss": config.auth_config.JWT_ISSUER, "aud": config.auth_config.JWT_AUDIENCE,
        "token_type": "access", "sid": "a" * 32,
    }
    kwargs = {}
    if case == "expired":
        payload["exp"] = now - datetime.timedelta(seconds=1)
    elif case == "future":
        payload["iat"] = now + datetime.timedelta(minutes=10)
    elif case == "issuer":
        payload["iss"] = "other"
    elif case == "audience":
        payload["aud"] = "other"
    elif case == "signature":
        kwargs["signing_key"] = secrets.token_urlsafe(48)
    elif case == "encryption":
        kwargs["key"] = jwk.JWK.generate(kty="oct", size=256)
    elif case == "subject":
        payload["sub"] = "not-an-id"
    elif case == "type":
        payload["token_type"] = "refresh"
    elif case == "missing":
        del payload["exp"]
    elif case == "missing_sid":
        del payload["sid"]
    elif case == "invalid_sid":
        payload["sid"] = "z" * 32
    elif case == "algorithm":
        kwargs["algorithm"] = "HS384"
    assert decode_access_token(wrap_signed_token(payload, **kwargs)) is None


def test_database_reset_requires_admin(client):
    assert client.get("/create/db").status_code == 405
    assert client.post("/create/db").status_code == 401
    token = register(client).json()["access_token"]
    assert client.post("/create/db", headers={"Authorization": f"Bearer {token}"}).status_code == 403


def test_short_registration_password(client):
    response = client.post("/users/register", json={
        "username": "bob", "name": "B", "surname": "E", "address": "x", "password": "short",
    })
    assert response.status_code == 422


def test_unencrypted_signed_token_is_rejected():
    token = jwt.encode(
        {"sub": "1"}, config.auth_config.SECRET_KEY.get_secret_value(), algorithm="HS256"
    )
    assert decode_access_token(token) is None


@pytest.mark.parametrize("overrides", [
    {"SECRET_KEY": "short"},
    {"ENCRYPTION_KEY": "not-base64"},
    {"ENCRYPTION_KEY": base64.urlsafe_b64encode(b"too short").decode()},
    {"ALGORITHM": "none"},
    {"ACCESS_TOKEN_EXPIRE_MINUTES": 0},
])
def test_invalid_security_configuration(overrides):
    with pytest.raises(ValidationError):
        AuthConfig(**overrides)
