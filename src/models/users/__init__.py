from sqlalchemy.orm import Mapped, mapped_column

from src.db import Base


class User(Base):
 __tablename__ = 'users'
 id:Mapped[int] = mapped_column(primary_key= True)

 username:Mapped[str] = mapped_column(unique=True, index=True)

 name:Mapped[str]
 surname:Mapped[str]
 address:Mapped[str]

 password:Mapped[str]
