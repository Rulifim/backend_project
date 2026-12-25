from src.models.movies import Movie


def add_movies(client):
    async def save():
        async with client.sessions() as session:
            session.add_all([
                Movie(title="Solaris", description="Space drama", genre="drama", year=1972),
                Movie(title="SOLAR trip", description="A trip", genre="comedy", year=2020),
                Movie(title="100% fun", description="Comedy", genre="comedy", year=2021),
            ])
            await session.commit()
    client.portal.call(save)


def test_movie_list_search_and_genre(client):
    assert client.get("/movies").json() == []
    add_movies(client)
    assert len(client.get("/movies").json()) == 3
    result = client.get("/movies", params={"search": "solar"})
    assert result.status_code == 200
    assert [movie["title"] for movie in result.json()] == ["Solaris", "SOLAR trip"]
    result = client.get("/movies", params={"search": "solar", "genre": "drama"})
    assert [movie["title"] for movie in result.json()] == ["Solaris"]
    assert len(client.get("/movies", params={"genre": "comedy"}).json()) == 2
    assert client.get("/movies", params={"search": "missing"}).json() == []
    assert len(client.get("/movies", params={"search": "%"}).json()) == 1


def test_movie_details_and_missing_movie(client):
    add_movies(client)
    response = client.get("/movies/1")
    assert response.status_code == 200
    assert response.json() == {
        "id": 1, "title": "Solaris", "description": "Space drama",
        "genre": "drama", "year": 1972,
    }
    assert client.get("/movies/999").status_code == 404
    assert client.get("/movies/invalid").status_code == 422


def test_movie_search_parameters_have_length_limit(client):
    response = client.get("/movies", params={"search": "a" * 256})
    assert response.status_code == 422

    response = client.get("/movies", params={"genre": "a" * 101})
    assert response.status_code == 422
