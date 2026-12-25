from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_session
from src.models.movies import Movie
from src.models.movies.schema import MovieResponse
from src.models.users import User
from src.models.users.get_user import get_current_user

from . import Favorite

router = APIRouter(prefix="/favorites", tags=["favorites"])


@router.get("", response_model=list[MovieResponse])
async def get_favorites(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    statement = (
        select(Movie)
        .join(Favorite, Favorite.movie_id == Movie.id)
        .where(Favorite.user_id == user.id)
        .order_by(Movie.id)
    )
    result = await session.scalars(statement)
    return result.all()


@router.post("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def add_favorite(
    movie_id: int,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    user_id = user.id
    movie = await session.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found"
        )

    favorite = Favorite(user_id=user_id, movie_id=movie_id)
    try:
        session.add(favorite)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await session.get(Favorite, (user_id, movie_id))
        if existing is not None:
            return

        movie = await session.get(Movie, movie_id)
        if movie is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found"
            ) from None
        raise


@router.delete("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_favorite(
    movie_id: int,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    statement = delete(Favorite).where(
        Favorite.user_id == user.id, Favorite.movie_id == movie_id
    )
    await session.execute(statement)
    await session.commit()
