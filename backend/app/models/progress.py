"""progress_records table."""

from typing import TYPE_CHECKING

from sqlalchemy import Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class ProgressRecord(TimestampMixin, Base):
    __tablename__ = "progress_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    topic: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(30), default="not_started")
    score: Mapped[float | None] = mapped_column(Float)

    user: Mapped["User"] = relationship(back_populates="progress_records")