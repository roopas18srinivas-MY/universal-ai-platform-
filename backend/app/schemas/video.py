"""Request and response models for browser-rendered educational videos."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class VideoCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    topic: str = Field(min_length=3, max_length=200)
    level: Literal["Beginner", "Intermediate", "Advanced"]
    language: Literal["English", "Hindi", "Kannada", "Telugu", "Tamil"]
    duration_seconds: Literal[60, 120, 180]


class StoryboardSlide(BaseModel):
    title: str
    narration: str


class VideoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    level: str
    language: str
    duration_seconds: int
    resolution: str
    media_format: str
    status: str
    storyboard: list[StoryboardSlide]
    size_bytes: int | None
    created_at: datetime
    updated_at: datetime
