"""Database operations for each user's personal campus work tracker."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.base import utc_now
from app.models.campus import CampusWork

# Only these fields can be cleared by sending null; other fields ignore null.
CLEARABLE = {"notes", "due_date"}


def list_work(db: Session, user_id: int) -> list[CampusWork]:
    """Pending items first, then by nearest due date; undated items last."""
    statement = (
        select(CampusWork)
        .where(CampusWork.user_id == user_id)
        .order_by(
            CampusWork.is_done,
            CampusWork.due_date.is_(None),
            CampusWork.due_date,
            CampusWork.id,
        )
    )
    return list(db.scalars(statement))


def get_work(db: Session, user_id: int, work_id: int) -> CampusWork | None:
    """Returns the item only if it belongs to this user."""
    return db.scalar(
        select(CampusWork).where(
            CampusWork.id == work_id, CampusWork.user_id == user_id
        )
    )


def create_work(db: Session, user_id: int, values: dict) -> CampusWork:
    item = CampusWork(**values, user_id=user_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_work(db: Session, item: CampusWork, values: dict) -> CampusWork:
    for field, value in values.items():
        if value is None and field not in CLEARABLE:
            continue
        setattr(item, field, value)
    if values.get("is_done") is not None:
        item.completed_at = utc_now() if item.is_done else None
    db.commit()
    db.refresh(item)
    return item


def delete_work(db: Session, item: CampusWork) -> None:
    db.delete(item)
    db.commit()