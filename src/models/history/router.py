from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_session
from src.models.movies import Movie
from src.models.users import User
from src.models.users.get_user import get_current_user

from . import WatchHistory
from .schema import HistoryResponse

router = APIRouter(prefix="/history", tags=["history"])


@router.post("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def add_history(
    movie_id: int,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    movie = await session.get(Movie, movie_id)

    if movie is None:
        raise HTTPException(status_code=404, detail="Фильм не найден")

    view = WatchHistory(user_id=user.id, movie_id=movie.id)
    session.add(view)
    await session.commit()


@router.get("", response_model=list[HistoryResponse])
async def get_history(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    statement = (
        select(WatchHistory, Movie)
        .join(Movie, Movie.id == WatchHistory.movie_id)
        .where(WatchHistory.user_id == user.id)
        .order_by(WatchHistory.watched_at.desc(), WatchHistory.id.desc())
    )
    result = await session.execute(statement)
    return [
        {"id": view.id, "movie": movie, "watched_at": view.watched_at}
        for view, movie in result
    ]
