"""Authenticated campus information and administrator content routes."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.campus import CampusAnnouncement, CampusDepartment, CampusEvent
from app.models.user import User
from app.schemas.campus import (
    AnnouncementCreate,
    AnnouncementRead,
    AnnouncementUpdate,
    CampusInfoRead,
    CampusInfoUpsert,
    DepartmentCreate,
    DepartmentRead,
    DepartmentUpdate,
    EventCreate,
    EventRead,
    EventUpdate,
)
from app.services import campus_service

router = APIRouter(prefix="/api/campus", tags=["Campus"])


def _require_admin(user: User) -> None:
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )


def _not_found(kind: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{kind} not found.")


def _nonempty_update(values: dict) -> None:
    if not values:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")


@router.get("/test")
async def campus_test():
    return {"router": "campus", "status": "working"}


@router.get("/protected-test")
async def campus_protected_test(current_user: User = Depends(get_current_user)):
    return {
        "router": "campus",
        "status": "working",
        "authenticated_as": current_user.username,
    }


@router.get("/info", response_model=CampusInfoRead | None)
def read_campus_info(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_service.get_info(db)


@router.get("/departments", response_model=list[DepartmentRead])
def read_departments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_service.list_departments(db)


@router.get("/announcements", response_model=list[AnnouncementRead])
def read_announcements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_service.list_announcements(db, current_user.is_admin)


@router.get("/announcements/{announcement_id}", response_model=AnnouncementRead)
def read_announcement(
    announcement_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    announcement = campus_service.get_announcement(db, announcement_id)
    if announcement is None or (
        not announcement.is_published and not current_user.is_admin
    ):
        raise _not_found("Announcement")
    return announcement


@router.get("/events", response_model=list[EventRead])
def read_events(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_service.list_events(db, current_user.is_admin)


@router.get("/events/{event_id}", response_model=EventRead)
def read_event(
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = campus_service.get_event(db, event_id)
    if event is None or (not event.is_published and not current_user.is_admin):
        raise _not_found("Event")
    return event


@router.put("/admin/info", response_model=CampusInfoRead)
def save_campus_info(
    payload: CampusInfoUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    return campus_service.upsert_info(db, payload.model_dump())


@router.post(
    "/admin/departments",
    response_model=DepartmentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_department(
    payload: DepartmentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    if campus_service.department_name_exists(db, payload.name):
        raise HTTPException(status_code=409, detail="Department already exists.")
    try:
        return campus_service.create_department(db, payload.model_dump())
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Department already exists.")


@router.put("/admin/departments/{department_id}", response_model=DepartmentRead)
def update_department(
    department_id: int,
    payload: DepartmentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    department = campus_service.get_department(db, department_id)
    if department is None:
        raise _not_found("Department")
    values = payload.model_dump(exclude_unset=True)
    _nonempty_update(values)
    if "name" in values and campus_service.department_name_exists(
        db, values["name"], department.id
    ):
        raise HTTPException(status_code=409, detail="Department already exists.")
    merged = {
        "name": department.name,
        "description": department.description,
        "location": department.location,
        "website_url": department.website_url,
        "contact_email": department.contact_email,
    }
    merged.update(values)
    checked = DepartmentCreate.model_validate(merged)
    try:
        return campus_service.update_department(
            db, department, checked.model_dump()
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Department already exists.")


@router.delete(
    "/admin/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_department(
    department_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    department = campus_service.get_department(db, department_id)
    if department is None:
        raise _not_found("Department")
    campus_service.delete_department(db, department)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/admin/announcements",
    response_model=AnnouncementRead,
    status_code=status.HTTP_201_CREATED,
)
def create_announcement(
    payload: AnnouncementCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    return campus_service.create_announcement(
        db, payload.model_dump(), current_user.id
    )


@router.put(
    "/admin/announcements/{announcement_id}",
    response_model=AnnouncementRead,
)
def update_announcement(
    announcement_id: int,
    payload: AnnouncementUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    announcement = campus_service.get_announcement(db, announcement_id)
    if announcement is None:
        raise _not_found("Announcement")
    values = payload.model_dump(exclude_unset=True)
    _nonempty_update(values)
    merged = {
        "title": announcement.title,
        "body": announcement.body,
        "category": announcement.category,
        "is_published": announcement.is_published,
    }
    merged.update(values)
    checked = AnnouncementCreate.model_validate(merged)
    return campus_service.update_announcement(
        db, announcement, checked.model_dump()
    )


@router.delete(
    "/admin/announcements/{announcement_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_announcement(
    announcement_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    announcement = campus_service.get_announcement(db, announcement_id)
    if announcement is None:
        raise _not_found("Announcement")
    campus_service.delete_announcement(db, announcement)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/admin/events",
    response_model=EventRead,
    status_code=status.HTTP_201_CREATED,
)
def create_event(
    payload: EventCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    return campus_service.create_event(db, payload.model_dump(), current_user.id)


@router.put("/admin/events/{event_id}", response_model=EventRead)
def update_event(
    event_id: int,
    payload: EventUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    event = campus_service.get_event(db, event_id)
    if event is None:
        raise _not_found("Event")
    values = payload.model_dump(exclude_unset=True)
    _nonempty_update(values)
    merged = {
        "title": event.title,
        "description": event.description,
        "location": event.location,
        "starts_at": event.starts_at,
        "ends_at": event.ends_at,
        "registration_url": event.registration_url,
        "is_published": event.is_published,
    }
    merged.update(values)
    checked = EventCreate.model_validate(merged)
    return campus_service.update_event(db, event, checked.model_dump())


@router.delete("/admin/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin(current_user)
    event = campus_service.get_event(db, event_id)
    if event is None:
        raise _not_found("Event")
    campus_service.delete_event(db, event)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
