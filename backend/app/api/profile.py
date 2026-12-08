"""Profile router: read and update the logged-in user's own profile."""

from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.profile import ProfileRead, ProfileUpdate
from app.services import profile_service

router = APIRouter(
    prefix="/api/profile",
    tags=["Profile"],
)


@router.get("/test")
async def profile_test():
    """Simple test endpoint to confirm this router is working."""
    return {"router": "profile", "status": "working"}


# Plain "def" routes: the database calls are blocking, so FastAPI runs them
# in a worker thread. The profile always belongs to the logged-in user; there is
# no user id in the URL, so nobody can reach another user's profile.
@router.get("/me", response_model=ProfileRead)
def read_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns your profile. A blank one is created the first time."""
    profile = profile_service.get_profile(db, current_user.id)
    if profile is None:
        try:
            profile = profile_service.upsert_profile(db, current_user.id, ProfileUpdate())
        except IntegrityError:
            # Two first requests arrived together; the other one created it.
            db.rollback()
            profile = profile_service.get_profile(db, current_user.id)
    return profile


@router.put("/me", response_model=ProfileRead)
def update_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Updates your profile. Only the fields you send are changed."""
    try:
        return profile_service.upsert_profile(db, current_user.id, payload)
    except IntegrityError:
        db.rollback()
        return profile_service.upsert_profile(db, current_user.id, payload)
