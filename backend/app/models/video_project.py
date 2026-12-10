"""User-owned educational video storyboards and rendered media."""

from typing import Any

from sqlalchemy import BigInteger, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class VideoProject(TimestampMixin, Base):
    __tablename__ = "video_projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    topic: Mapped[str] = mapped_column(String(200))
    level: Mapped[str] = mapped_column(String(30))
    language: Mapped[str] = mapped_column(String(30))
    duration_seconds: Mapped[int]
    resolution: Mapped[str] = mapped_column(
        String(20), default="1280x720", server_default="1280x720"
    )
    media_format: Mapped[str] = mapped_column(
        String(20), default="webm", server_default="webm"
    )
    status: Mapped[str] = mapped_column(
        String(30), default="awaiting_render", server_default="awaiting_render"
    )
    storyboard: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    stored_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
