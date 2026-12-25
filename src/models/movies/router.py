from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_session

from . import Movie
from .schema import MovieResponse

app = APIRouter(prefix="/movies", tags=["movies"])


@app.get("", response_model=list[MovieResponse])
async def get_movies(
    search: str | None = Query(default=None, max_length=255),
    genre: str | None = Query(default=None, max_length=100),
    session: AsyncSession = Depends(get_session),
):
    query = select(Movie).order_by(Movie.id)
    if search:
        title = search.replace("/", "//").replace("%", "/%").replace("_", "/_")
        query = query.where(Movie.title.ilike(f"%{title}%", escape="/"))
    if genre:
        query = query.where(Movie.genre == genre)
    result = await session.scalars(query)
    return result.all()


@app.get("/{movie_id}", response_model=MovieResponse)
async def get_movie(movie_id: int, session: AsyncSession = Depends(get_session)):
    movie = await session.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return movie
