"""Schemas for users. password_hash is accepted on create but never returned."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    email: str = Field(
        min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    username: str = Field(min_length=3, max_length=50)
    password_hash: str = Field(min_length=1, max_length=255)


class UserUpdate(BaseModel):
    email: str | None = Field(
        default=None, min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    username: str | None = Field(default=None, min_length=3, max_length=50)
    is_active: bool | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    username: str
    is_active: bool
    is_admin: bool
    created_at: datetime
    updated_at: datetime
