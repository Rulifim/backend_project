from datetime import datetime

from pydantic import BaseModel

from src.models.movies.schema import MovieResponse


class HistoryResponse(BaseModel):
    id: int
    movie: MovieResponse
    watched_at: datetime
