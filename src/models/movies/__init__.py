from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from src.db import Base


class Movie(Base):
    __tablename__ = "movies"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str]
    genre: Mapped[str] = mapped_column(String(100))
    year: Mapped[int]
