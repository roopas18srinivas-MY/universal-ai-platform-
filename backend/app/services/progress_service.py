"""Progress record database functions. Every function is scoped to one user."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.progress import ProgressRecord
from app.schemas.progress import ProgressCreate, ProgressUpdate


def create_progress(db: Session, user_id: int, payload: ProgressCreate) -> ProgressRecord:
    record = ProgressRecord(user_id=user_id, **payload.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_progress(db: Session, user_id: int, record_id: int) -> ProgressRecord | None:
    return db.scalar(
        select(ProgressRecord).where(
            ProgressRecord.id == record_id, ProgressRecord.user_id == user_id
        )
    )


def list_progress(db: Session, user_id: int) -> list[ProgressRecord]:
    stmt = (
        select(ProgressRecord)
        .where(ProgressRecord.user_id == user_id)
        .order_by(ProgressRecord.id)
    )
    return list(db.scalars(stmt))


def update_progress(
    db: Session, user_id: int, record_id: int, payload: ProgressUpdate
) -> ProgressRecord | None:
    record = get_progress(db, user_id, record_id)
    if record is None:
        return None
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    db.commit()
    db.refresh(record)
    return record


def delete_progress(db: Session, user_id: int, record_id: int) -> bool:
    record = get_progress(db, user_id, record_id)
    if record is None:
        return False
    db.delete(record)
    db.commit()
    return True
