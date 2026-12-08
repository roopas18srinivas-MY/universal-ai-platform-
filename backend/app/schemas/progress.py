"""Schemas for progress records."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProgressCreate(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    status: str = Field(default="not_started", max_length=30)
    score: float | None = Field(default=None, ge=0, le=100)


class ProgressUpdate(BaseModel):
    status: str | None = Field(default=None, max_length=30)
    score: float | None = Field(default=None, ge=0, le=100)


class ProgressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    topic: str
    status: str
    score: float | None
    created_at: datetime
    updated_at: datetime
