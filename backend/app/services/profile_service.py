"""Profile database functions (one profile per user)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import UserProfile
from app.schemas.profile import ProfileUpdate


def get_profile(db: Session, user_id: int) -> UserProfile | None:
    return db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))


def upsert_profile(db: Session, user_id: int, payload: ProfileUpdate) -> UserProfile:
    """Creates the profile if it does not exist, otherwise updates it."""
    profile = get_profile(db, user_id)
    if profile is None:
        profile = UserProfile(user_id=user_id, preferences={})
        db.add(profile)
    data = payload.model_dump(exclude_unset=True)
    if data.get("preferences") is None:
        data.pop("preferences", None)
    for field, value in data.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


def delete_profile(db: Session, user_id: int) -> bool:
    profile = get_profile(db, user_id)
    if profile is None:
        return False
    db.delete(profile)
    db.commit()
    return True
