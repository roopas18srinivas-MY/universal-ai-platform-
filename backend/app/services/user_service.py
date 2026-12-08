"""User database functions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


class DuplicateUserError(ValueError):
    """Raised when an email or username is already taken."""


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username.strip()))


def list_users(db: Session, skip: int = 0, limit: int = 50) -> list[User]:
    stmt = select(User).order_by(User.id).offset(skip).limit(limit)
    return list(db.scalars(stmt))


def create_user(db: Session, payload: UserCreate) -> User:
    email = payload.email.strip().lower()
    username = payload.username.strip()
    if get_user_by_email(db, email):
        raise DuplicateUserError("Email is already registered.")
    if get_user_by_username(db, username):
        raise DuplicateUserError("Username is already taken.")
    user = User(email=email, username=username, password_hash=payload.password_hash)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, payload: UserUpdate) -> User | None:
    user = db.get(User, user_id)
    if user is None:
        return None
    data = payload.model_dump(exclude_unset=True)
    if "email" in data and data["email"] is not None:
        data["email"] = data["email"].strip().lower()
        other = get_user_by_email(db, data["email"])
        if other and other.id != user_id:
            raise DuplicateUserError("Email is already registered.")
    if "username" in data and data["username"] is not None:
        data["username"] = data["username"].strip()
        other = get_user_by_username(db, data["username"])
        if other and other.id != user_id:
            raise DuplicateUserError("Username is already taken.")
    for field, value in data.items():
        if value is not None:
            setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: int) -> bool:
    user = db.get(User, user_id)
    if user is None:
        return False
    db.delete(user)
    db.commit()
    return True
