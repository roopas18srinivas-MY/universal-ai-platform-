"""Database operations for campus content."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.base import utc_now
from app.models.campus import (
    CampusAnnouncement,
    CampusDepartment,
    CampusEvent,
    CampusInfo,
)


def get_info(db: Session) -> CampusInfo | None:
    return db.get(CampusInfo, 1)


def upsert_info(db: Session, values: dict) -> CampusInfo:
    info = get_info(db)
    if info is None:
        info = CampusInfo(id=1, **values)
        db.add(info)
    else:
        for field, value in values.items():
            setattr(info, field, value)
    db.commit()
    db.refresh(info)
    return info


def list_departments(db: Session) -> list[CampusDepartment]:
    return list(
        db.scalars(select(CampusDepartment).order_by(CampusDepartment.name))
    )


def get_department(db: Session, department_id: int) -> CampusDepartment | None:
    return db.get(CampusDepartment, department_id)


def department_name_exists(
    db: Session, name: str, exclude_id: int | None = None
) -> bool:
    statement = select(CampusDepartment.id).where(
        func.lower(CampusDepartment.name) == name.casefold()
    )
    if exclude_id is not None:
        statement = statement.where(CampusDepartment.id != exclude_id)
    return db.scalar(statement) is not None


def create_department(db: Session, values: dict) -> CampusDepartment:
    department = CampusDepartment(**values)
    db.add(department)
    db.commit()
    db.refresh(department)
    return department


def update_department(
    db: Session, department: CampusDepartment, values: dict
) -> CampusDepartment:
    for field, value in values.items():
        setattr(department, field, value)
    db.commit()
    db.refresh(department)
    return department


def delete_department(db: Session, department: CampusDepartment) -> None:
    db.delete(department)
    db.commit()


def list_announcements(
    db: Session, include_unpublished: bool = False
) -> list[CampusAnnouncement]:
    statement = select(CampusAnnouncement)
    if not include_unpublished:
        statement = statement.where(CampusAnnouncement.is_published.is_(True))
    return list(db.scalars(statement.order_by(CampusAnnouncement.created_at.desc())))


def get_announcement(
    db: Session, announcement_id: int
) -> CampusAnnouncement | None:
    return db.get(CampusAnnouncement, announcement_id)


def create_announcement(
    db: Session, values: dict, user_id: int
) -> CampusAnnouncement:
    announcement = CampusAnnouncement(
        **values,
        created_by=user_id,
        published_at=utc_now() if values["is_published"] else None,
    )
    db.add(announcement)
    db.commit()
    db.refresh(announcement)
    return announcement


def update_announcement(
    db: Session, announcement: CampusAnnouncement, values: dict
) -> CampusAnnouncement:
    for field, value in values.items():
        setattr(announcement, field, value)
    if announcement.is_published and announcement.published_at is None:
        announcement.published_at = utc_now()
    elif not announcement.is_published:
        announcement.published_at = None
    db.commit()
    db.refresh(announcement)
    return announcement


def delete_announcement(db: Session, announcement: CampusAnnouncement) -> None:
    db.delete(announcement)
    db.commit()


def list_events(db: Session, include_unpublished: bool = False) -> list[CampusEvent]:
    statement = select(CampusEvent)
    if not include_unpublished:
        statement = statement.where(
            CampusEvent.is_published.is_(True),
            CampusEvent.starts_at >= utc_now(),
        )
    return list(db.scalars(statement.order_by(CampusEvent.starts_at)))


def get_event(db: Session, event_id: int) -> CampusEvent | None:
    return db.get(CampusEvent, event_id)


def create_event(db: Session, values: dict, user_id: int) -> CampusEvent:
    event = CampusEvent(**values, created_by=user_id)
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def update_event(db: Session, event: CampusEvent, values: dict) -> CampusEvent:
    for field, value in values.items():
        setattr(event, field, value)
    db.commit()
    db.refresh(event)
    return event


def delete_event(db: Session, event: CampusEvent) -> None:
    db.delete(event)
    db.commit()
