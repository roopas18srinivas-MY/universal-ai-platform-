"""Database operations for campus discussion rooms, members, messages and files."""

import shutil
import secrets

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.campus import (
    CampusRoom,
    CampusRoomEmailInvite,
    CampusRoomMember,
    CampusRoomMessage,
)
from app.models.user import User


def get_room(db: Session, room_id: int) -> CampusRoom | None:
    return db.get(CampusRoom, room_id)


def get_membership(db: Session, room_id: int, user_id: int) -> CampusRoomMember | None:
    return db.scalar(
        select(CampusRoomMember).where(
            CampusRoomMember.room_id == room_id, CampusRoomMember.user_id == user_id
        )
    )


def _joined_count(db: Session, room_id: int) -> int:
    return db.scalar(
        select(func.count())
        .select_from(CampusRoomMember)
        .where(CampusRoomMember.room_id == room_id, CampusRoomMember.status == "joined")
    ) or 0


def _summary(db: Session, room: CampusRoom, user_id: int, status: str) -> dict:
    return {
        "id": room.id,
        "name": room.name,
        "topic": room.topic,
        "is_owner": room.owner_id == user_id,
        "status": status,  # "joined" or "invited"
        "member_count": _joined_count(db, room.id),
    }


def claim_email_invites(db: Session, user: User) -> None:
    """Turn invitations sent to this user's email (before they registered) into real ones."""
    pending = list(
        db.scalars(
            select(CampusRoomEmailInvite).where(
                func.lower(CampusRoomEmailInvite.email) == user.email.lower()
            )
        )
    )
    for invite in pending:
        if db.get(CampusRoom, invite.room_id) and get_membership(db, invite.room_id, user.id) is None:
            db.add(CampusRoomMember(room_id=invite.room_id, user_id=user.id, status="invited"))
        db.delete(invite)
    if pending:
        db.commit()


def list_rooms(db: Session, user: User) -> list[dict]:
    claim_email_invites(db, user)
    rows = db.execute(
        select(CampusRoom, CampusRoomMember.status)
        .join(CampusRoomMember, CampusRoomMember.room_id == CampusRoom.id)
        .where(CampusRoomMember.user_id == user.id)
        .order_by(CampusRoom.id)
    ).all()
    return [_summary(db, room, user.id, status) for room, status in rows]


def create_room(db: Session, user: User, name: str, topic: str | None) -> dict:
    room = CampusRoom(name=name, topic=topic or None, owner_id=user.id)
    db.add(room)
    db.flush()
    db.add(CampusRoomMember(room_id=room.id, user_id=user.id, status="joined"))
    db.commit()
    db.refresh(room)
    return _summary(db, room, user.id, "joined")


def room_detail(db: Session, room: CampusRoom) -> dict:
    rows = db.execute(
        select(User.id, User.username, CampusRoomMember.status)
        .join(CampusRoomMember, CampusRoomMember.user_id == User.id)
        .where(CampusRoomMember.room_id == room.id)
        .order_by(CampusRoomMember.id)
    ).all()
    owner = db.get(User, room.owner_id)
    return {
        "id": room.id,
        "name": room.name,
        "topic": room.topic,
        "owner": owner.username if owner else None,
        "created_at": room.created_at,
        "members": [
            {"user_id": uid, "username": name, "status": st, "is_owner": uid == room.owner_id}
            for uid, name, st in rows
        ],
    }


def delete_room(db: Session, room: CampusRoom) -> None:
    # Delete children explicitly so it works even if SQLite ignores cascades.
    db.execute(delete(CampusRoomMessage).where(CampusRoomMessage.room_id == room.id))
    db.execute(delete(CampusRoomMember).where(CampusRoomMember.room_id == room.id))
    db.execute(delete(CampusRoomEmailInvite).where(CampusRoomEmailInvite.room_id == room.id))
    db.delete(room)
    db.commit()
    shutil.rmtree(settings.upload_dir / "rooms" / str(room.id), ignore_errors=True)


def invite_user(db: Session, room: CampusRoom, identifier: str):
    """Returns (kind, value): 'user' (User), 'exists' (User), 'email' (address) or 'not_found'."""
    key = identifier.strip().lower()
    target = db.scalar(
        select(User).where(or_(func.lower(User.username) == key, func.lower(User.email) == key))
    )
    if target is not None and target.is_active:
        if get_membership(db, room.id, target.id) is not None:
            return "exists", target
        db.add(CampusRoomMember(room_id=room.id, user_id=target.id, status="invited"))
        db.commit()
        return "user", target
    if "@" in key and "." in key.split("@")[-1]:
        already = db.scalar(
            select(CampusRoomEmailInvite.id).where(
                CampusRoomEmailInvite.room_id == room.id, CampusRoomEmailInvite.email == key
            )
        )
        if already is None:
            db.add(CampusRoomEmailInvite(room_id=room.id, email=key))
            db.commit()
        return "email", key
    return "not_found", None


def accept_invite(db: Session, member: CampusRoomMember) -> None:
    member.status = "joined"
    db.commit()


def leave_room(db: Session, member: CampusRoomMember) -> None:
    db.delete(member)
    db.commit()


def _message(m: CampusRoomMessage) -> dict:
    return {
        "id": m.id,
        "user_id": m.user_id,
        "sender": m.sender,
        "text": m.body,
        "is_ai": m.is_ai,
        "created_at": m.created_at,
        "file": {"name": m.file_name, "size": m.file_size} if m.file_name else None,
    }


def list_messages(db: Session, room_id: int, limit: int = 200) -> list[dict]:
    rows = list(
        db.scalars(
            select(CampusRoomMessage)
            .where(CampusRoomMessage.room_id == room_id)
            .order_by(CampusRoomMessage.id.desc())
            .limit(limit)
        )
    )
    rows.reverse()
    return [_message(m) for m in rows]


def get_message(db: Session, room_id: int, message_id: int) -> CampusRoomMessage | None:
    return db.scalar(
        select(CampusRoomMessage).where(
            CampusRoomMessage.id == message_id, CampusRoomMessage.room_id == room_id
        )
    )


def add_message(db: Session, room_id: int, user: User | None, text: str, is_ai: bool = False) -> dict:
    msg = CampusRoomMessage(
        room_id=room_id,
        user_id=user.id if user else None,
        sender="AI Assistant" if is_ai else user.username,
        is_ai=is_ai,
        body=text,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return _message(msg)


def add_file_message(
    db: Session, room_id: int, user: User, original_name: str, stored_name: str, size: int
) -> dict:
    msg = CampusRoomMessage(
        room_id=room_id,
        user_id=user.id,
        sender=user.username,
        is_ai=False,
        body="",
        file_name=original_name,
        file_stored=stored_name,
        file_size=size,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return _message(msg)



def ensure_code(db: Session, room: CampusRoom) -> str:
    if not room.invite_code:
        room.invite_code = secrets.token_urlsafe(12)
        db.commit()
    return room.invite_code


def reset_code(db: Session, room: CampusRoom) -> str:
    room.invite_code = secrets.token_urlsafe(12)
    db.commit()
    return room.invite_code

def join_by_code(db: Session, user: User, code: str) -> dict | None:
    room = db.scalar(select(CampusRoom).where(CampusRoom.invite_code == code.strip()))
    if room is None:
        return None
    member = get_membership(db, room.id, user.id)
    if member is None:
        member = CampusRoomMember(room_id=room.id, user_id=user.id, status="requested")
        db.add(member)
    elif member.status == "invited":
        member.status = "joined"  # the host already invited this person
    db.commit()
    return _summary(db, room, user.id, member.status)