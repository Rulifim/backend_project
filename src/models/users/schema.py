from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CreateUser(BaseModel):
    username: str = Field(min_length=1, max_length=128, pattern=r"^\S+$")
    name: str = Field(min_length=1, max_length=255)
    surname: str = Field(min_length=1, max_length=255)
    address: str = Field(min_length=1, max_length=1024)
    password: str = Field(min_length=8, max_length=1024)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    name: str
    surname: str
    address: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
