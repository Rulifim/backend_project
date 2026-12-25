from test_auth import register
from test_movies import add_movies


def test_favorites_belong_to_current_user(client):
    add_movies(client)
    alice = register(client).json()["access_token"]
    bob = client.post("/users/register", json={
        "username": "bob",
        "name": "Bob",
        "surname": "Example",
        "address": "Example street",
        "password": "a-long-password",
    }).json()["access_token"]
    alice_headers = {"Authorization": f"Bearer {alice}"}
    bob_headers = {"Authorization": f"Bearer {bob}"}

    assert client.get("/favorites").status_code == 401
    assert client.post("/favorites/1").status_code == 401
    assert client.delete("/favorites/1").status_code == 401
    assert client.post("/favorites/999", headers=alice_headers).status_code == 404
    for _ in range(2):
        assert client.post("/favorites/1", headers=alice_headers).status_code == 204
    assert client.get("/favorites", headers=bob_headers).json() == []
    assert client.delete("/favorites/1", headers=bob_headers).status_code == 204
    result = client.get("/favorites", headers=alice_headers)
    assert result.status_code == 200
    assert [movie["id"] for movie in result.json()] == [1]
    for _ in range(2):
        assert client.delete("/favorites/1", headers=alice_headers).status_code == 204
    assert client.get("/favorites", headers=alice_headers).json() == []
