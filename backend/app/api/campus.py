"""Authenticated campus information and administrator content routes."""

from fastapi import APIRouter, Depends, HTTPException, Response,  UploadFile, status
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
from app.schemas.campus import WorkCreate, WorkRead, WorkUpdate
from app.schemas.campus import RoomCreate, RoomInvite, RoomJoin, RoomMessageCreate
from app.services import campus_work_service
from app.services import campus_room_service

import re
import uuid
from pathlib import Path

from fastapi.responses import FileResponse

from app.core.config import settings
from app.services import email_service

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



@router.get("/work", response_model=list[WorkRead])
def read_work(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_work_service.list_work(db, current_user.id)


@router.post("/work", response_model=WorkRead, status_code=status.HTTP_201_CREATED)
def create_work(
    payload: WorkCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_work_service.create_work(db, current_user.id, payload.model_dump())


@router.put("/work/{work_id}", response_model=WorkRead)
def update_work(
    work_id: int,
    payload: WorkUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = campus_work_service.get_work(db, current_user.id, work_id)
    if item is None:
        raise _not_found("Work item")
    values = payload.model_dump(exclude_unset=True)
    _nonempty_update(values)
    return campus_work_service.update_work(db, item, values)


@router.delete("/work/{work_id}")
def delete_work(
    work_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = campus_work_service.get_work(db, current_user.id, work_id)
    if item is None:
        raise _not_found("Work item")
    campus_work_service.delete_work(db, item)
    return {"deleted": True}



def _room_for(db: Session, room_id: int, user: User, need_joined: bool = True):
    """Returns (room, membership). Non-members get 404 so rooms stay private."""
    room = campus_room_service.get_room(db, room_id)
    member = campus_room_service.get_membership(db, room_id, user.id) if room else None
    if room is None or member is None:
        raise _not_found("Room")
    if need_joined and member.status != "joined":
        raise HTTPException(status_code=403, detail="Accept the invitation first.")
    return room, member


@router.get("/rooms")
def read_rooms(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_room_service.list_rooms(db, current_user)


@router.post("/rooms", status_code=status.HTTP_201_CREATED)
def create_room(
    payload: RoomCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return campus_room_service.create_room(db, current_user, payload.name, payload.topic)


@router.get("/rooms/{room_id}")
def read_room_details(
    room_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, _ = _room_for(db, room_id, current_user)
    return campus_room_service.room_detail(db, room)


@router.delete("/rooms/{room_id}")
def delete_room(
    room_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, _ = _room_for(db, room_id, current_user)
    if room.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room owner can delete it.")
    campus_room_service.delete_room(db, room)
    return {"deleted": True}


def _invite_link(db: Session, room) -> str:
    code = campus_room_service.ensure_code(db, room)
    return settings.frontend_url.rstrip("/") + "/campus.html?join=" + code


@router.post("/rooms/join")
def join_room_by_link(
    payload: RoomJoin,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    summary = campus_room_service.join_by_code(db, current_user, payload.code)
    if summary is None:
        raise HTTPException(status_code=404, detail="This invite link is not valid any more.")
    return summary


@router.get("/rooms/{room_id}/invite-link")
def read_invite_link(
    room_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, _ = _room_for(db, room_id, current_user)
    if room.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room owner can share the link.")
    return {"link": _invite_link(db, room)}


@router.post("/rooms/{room_id}/invite-link/reset")
def reset_invite_link(
    room_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, _ = _room_for(db, room_id, current_user)
    if room.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room owner can reset the link.")
    campus_room_service.reset_code(db, room)
    return {"link": _invite_link(db, room)}


@router.post("/rooms/{room_id}/invite")
def invite_to_room(
    room_id: int,
    payload: RoomInvite,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, _ = _room_for(db, room_id, current_user)
    if room.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room owner can invite people.")
    kind, target = campus_room_service.invite_user(db, room, payload.identifier)
    if kind == "not_found":
        raise HTTPException(
            status_code=404,
            detail="No user with that username. Type their email address, or use Copy invite link.",
        )
    if kind == "exists":
        raise HTTPException(status_code=409, detail=target.username + " is already in this room.")
    email = target.email if kind == "user" else target
    name = target.username if kind == "user" else target
    link = _invite_link(db, room)
    error = email_service.send_invite(email, current_user.username, room.name, link)
    if error is None:
        message = "Invitation emailed to " + email + "."
    else:
        message = name + " was invited, but the email was not sent (" + error + "). Send them the link yourself."
    return {"message": message, "email_sent": error is None, "link": link}

@router.post("/rooms/{room_id}/accept")
def accept_room_invite(
    room_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, member = _room_for(db, room_id, current_user, need_joined=False)
    campus_room_service.accept_invite(db, member)
    return {"status": "joined"}


@router.post("/rooms/{room_id}/leave")
def leave_room(
    room_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, member = _room_for(db, room_id, current_user, need_joined=False)
    if room.owner_id == current_user.id:
        raise HTTPException(status_code=400, detail="Owners can delete the room instead of leaving it.")
    campus_room_service.leave_room(db, member)
    return {"left": True}


@router.get("/rooms/{room_id}/messages")
def read_room_messages(
    room_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _room_for(db, room_id, current_user)
    return campus_room_service.list_messages(db, room_id)


@router.post("/rooms/{room_id}/messages", status_code=status.HTTP_201_CREATED)
def post_room_message(
    room_id: int,
    payload: RoomMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _room_for(db, room_id, current_user)
    return campus_room_service.add_message(db, room_id, current_user, payload.text)

@router.post("/rooms/{room_id}/ai-messages", status_code=status.HTTP_201_CREATED)
def post_room_ai_message(
    room_id: int,
    payload: RoomMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _room_for(db, room_id, current_user)
    return campus_room_service.add_message(
        db, room_id, None, payload.text, is_ai=True
    )

def _room_files_dir(room_id: int) -> Path:
    # Same folder that campus_room_service.delete_room() cleans up.
    return Path(settings.upload_dir) / "rooms" / str(room_id)


@router.post("/rooms/{room_id}/files", status_code=status.HTTP_201_CREATED)
def upload_room_file(
    room_id: int,
    file: UploadFile,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Attach a file to a room. Only joined members can upload."""
    _room_for(db, room_id, current_user)

    original = Path((file.filename or "file").replace("\\", "/")).name.strip()[:200] or "file"
    extension = Path(original).suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,10}", extension):
        extension = ""
    stored = uuid.uuid4().hex + extension

    folder = _room_files_dir(room_id)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / stored
    limit = settings.max_upload_size_bytes
    size = 0
    try:
        with target.open("wb") as out:
            while True:
                chunk = file.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File is too large. The limit is {settings.max_upload_size_mb} MB.",
                    )
                out.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    if size == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="The file is empty.")

    return campus_room_service.add_file_message(
        db, room_id, current_user, original, stored, size
    )


@router.get("/rooms/{room_id}/messages/{message_id}/file")
def download_room_file(
    room_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download a file shared in a room. Only joined members can download."""
    _room_for(db, room_id, current_user)
    message = campus_room_service.get_message(db, room_id, message_id)
    if message is None or not message.file_stored:
        raise _not_found("File")
    path = _room_files_dir(room_id) / Path(message.file_stored).name
    if not path.is_file():
        raise _not_found("File")
    return FileResponse(
        path,
        filename=message.file_name or "download",
        media_type="application/octet-stream",
    )

@router.post("/rooms/{room_id}/members/{user_id}/approve")
def approve_join_request(
    room_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, _ = _room_for(db, room_id, current_user)
    if room.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room owner can accept requests.")
    member = campus_room_service.get_membership(db, room_id, user_id)
    if member is None or member.status != "requested":
        raise _not_found("Join request")
    campus_room_service.accept_invite(db, member)
    return {"status": "joined"}


@router.post("/rooms/{room_id}/members/{user_id}/reject")
def reject_join_request(
    room_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room, _ = _room_for(db, room_id, current_user)
    if room.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room owner can reject requests.")
    member = campus_room_service.get_membership(db, room_id, user_id)
    if member is None or member.status != "requested":
        raise _not_found("Join request")
    campus_room_service.leave_room(db, member)
    return {"status": "rejected"}