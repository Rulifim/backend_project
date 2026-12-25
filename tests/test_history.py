from test_auth import register
from test_movies import add_movies


def test_history_requires_login(client):
    assert client.get("/history").status_code == 401
    assert client.post("/history/1").status_code == 401


def test_history_is_private_and_keeps_repeated_views(client):
    add_movies(client)
    token = register(client).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/history/999", headers=headers).status_code == 404
    assert client.get("/history", headers=headers).json() == []

    for movie_id in [1, 1, 2]:
        response = client.post(f"/history/{movie_id}", headers=headers)
        assert response.status_code == 204

    history = client.get("/history", headers=headers).json()
    assert [view["movie"]["id"] for view in history] == [2, 1, 1]
    assert history[1]["id"] != history[2]["id"]
    assert history[0]["watched_at"]

    other_token = register(client, username="bob").json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}
    assert client.get("/history", headers=other_headers).json() == []
