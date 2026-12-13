"""Validated API schemas for campus information."""

from datetime import date, datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CampusInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


def _http_url_or_none(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://.")
    return value


class CampusResource(CampusInput):
    label: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=500)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        result = _http_url_or_none(value)
        if result is None:
            raise ValueError("Resource URL is required.")
        return result


class CampusInfoUpsert(CampusInput):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=5000)
    address: str | None = Field(default=None, max_length=500)
    website_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=255)
    resources: list[CampusResource] = Field(default_factory=list, max_length=30)

    @field_validator("website_url")
    @classmethod
    def validate_website_url(cls, value: str | None) -> str | None:
        return _http_url_or_none(value)


class CampusInfoRead(CampusInfoUpsert):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class DepartmentCreate(CampusInput):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    location: str | None = Field(default=None, max_length=255)
    website_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=255)

    @field_validator("website_url")
    @classmethod
    def validate_website_url(cls, value: str | None) -> str | None:
        return _http_url_or_none(value)


class DepartmentUpdate(CampusInput):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    location: str | None = Field(default=None, max_length=255)
    website_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=255)

    @field_validator("website_url")
    @classmethod
    def validate_website_url(cls, value: str | None) -> str | None:
        return _http_url_or_none(value)


class DepartmentRead(DepartmentCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class AnnouncementCreate(CampusInput):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=12000)
    category: str = Field(default="General", min_length=1, max_length=60)
    is_published: bool = False


class AnnouncementUpdate(CampusInput):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=12000)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    is_published: bool | None = None


class AnnouncementRead(AnnouncementCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EventCreate(CampusInput):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=12000)
    location: str | None = Field(default=None, max_length=255)
    starts_at: datetime
    ends_at: datetime | None = None
    registration_url: str | None = Field(default=None, max_length=500)
    is_published: bool = False

    @field_validator("registration_url")
    @classmethod
    def validate_registration_url(cls, value: str | None) -> str | None:
        return _http_url_or_none(value)

    @model_validator(mode="after")
    def validate_event_times(self):
        if self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("Event end time must be after its start time.")
        return self


class EventUpdate(CampusInput):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=12000)
    location: str | None = Field(default=None, max_length=255)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    registration_url: str | None = Field(default=None, max_length=500)
    is_published: bool | None = None

    @field_validator("registration_url")
    @classmethod
    def validate_registration_url(cls, value: str | None) -> str | None:
        return _http_url_or_none(value)


class EventRead(EventCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


WorkCategory = Literal[
    "Assignment", "Submission", "Exam", "Important date", "Personal", "Other"
]
WorkPriority = Literal["Low", "Medium", "High"]


class WorkCreate(CampusInput):
    title: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=5000)
    category: WorkCategory = "Assignment"
    due_date: date | None = None
    priority: WorkPriority = "Medium"


class WorkUpdate(CampusInput):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=5000)
    category: WorkCategory | None = None
    due_date: date | None = None
    priority: WorkPriority | None = None
    is_done: bool | None = None


class WorkRead(WorkCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_done: bool
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime



class RoomCreate(CampusInput):
    name: str = Field(min_length=3, max_length=80)
    topic: str | None = Field(default=None, max_length=80)


class RoomInvite(CampusInput):
    identifier: str = Field(min_length=1, max_length=255)


class RoomMessageCreate(CampusInput):
    text: str = Field(min_length=1, max_length=4000)



class RoomJoin(CampusInput):
    code: str = Field(min_length=6, max_length=64)