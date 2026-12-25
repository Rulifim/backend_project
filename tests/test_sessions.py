from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from sqlalchemy import select
from test_auth import register

from src.models.sessions import UserSession


def bearer(response):
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def cookies(client):
    refresh = client.cookies["refresh_token"]
    csrf = client.cookies["csrf_token"]
    return {
        "Cookie": f"refresh_token={refresh}; csrf_token={csrf}",
        "X-CSRF-Token": csrf,
    }


def login(client):
    response = client.post(
        "/auth/login", data={"username": "alice", "password": "a-long-password"}
    )
    assert response.status_code == 200
    return bearer(response)


def test_refresh_rotates_credentials_and_rejects_reuse(client):
    response = register(client, path="/auth/register")
    assert response.status_code == 201
    assert "refresh_token" not in response.json()
    refresh = client.cookies["refresh_token"]
    cookie = next(
        value for value in response.headers.get_list("set-cookie")
        if value.startswith("refresh_token=")
    )
    assert "httponly" in cookie.lower()
    assert "samesite=" in cookie.lower()

    async def stored_hash():
        async with client.sessions() as db:
            return await db.scalar(select(UserSession.refresh_hash))

    assert client.portal.call(stored_hash) == sha256(refresh.encode()).hexdigest()
    old = cookies(client)
    result = client.post("/auth/refresh", headers=old)
    assert result.status_code == 200
    assert bearer(result) != bearer(response)
    assert client.cookies["refresh_token"] != refresh
    assert client.cookies["csrf_token"] != old["X-CSRF-Token"]
    current = cookies(client)
    assert client.post("/auth/refresh", headers=old).status_code == 401
    assert client.get("/auth/me", headers=bearer(result)).status_code == 200
    assert client.post("/auth/refresh", headers=current).status_code == 200


@pytest.mark.parametrize("path", ["/auth/refresh", "/auth/logout", "/auth/logout-all"])
def test_cookie_actions_require_csrf_and_same_origin(client, path):
    assert client.post(path).status_code == 401
    access = bearer(register(client))
    assert client.post(path).status_code == 403
    assert client.post(path, headers={"X-CSRF-Token": "invalid"}).status_code == 403
    headers = cookies(client)
    headers["Origin"] = "https://other.example"
    assert client.post(path, headers=headers).status_code == 403
    assert client.get("/auth/me", headers=access).status_code == 200


def test_logout_revokes_only_current_device(client):
    first = bearer(register(client))
    second = login(client)
    old = cookies(client)
    assert client.post("/auth/logout", headers=old).status_code == 204
    assert "refresh_token" not in client.cookies
    assert client.get("/users/get", headers=second).status_code == 401
    assert client.post("/auth/refresh", headers=old).status_code == 401
    assert client.get("/auth/me", headers=first).status_code == 200


def test_logout_all_keeps_other_users_signed_in(client):
    bob = bearer(register(client, username="bob"))
    first = bearer(register(client))
    old = cookies(client)
    second = login(client)
    assert client.post("/auth/logout-all", headers=cookies(client)).status_code == 204
    assert client.get("/auth/me", headers=first).status_code == 401
    assert client.get("/auth/me", headers=second).status_code == 401
    assert client.post("/auth/refresh", headers=old).status_code == 401
    assert client.get("/auth/me", headers=bob).status_code == 200


def test_expired_session_blocks_access_and_refresh(client):
    access = bearer(register(client))

    async def expire():
        async with client.sessions() as db:
            session = await db.scalar(select(UserSession))
            session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await db.commit()

    client.portal.call(expire)
    assert client.get("/auth/me", headers=access).status_code == 401
    assert client.post("/auth/refresh", headers=cookies(client)).status_code == 401
