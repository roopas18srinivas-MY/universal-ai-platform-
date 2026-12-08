"""Campus router (placeholder - real campus features come later)."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.user import User

router = APIRouter(
    prefix="/api/campus",
    tags=["Campus"],
)


@router.get("/test")
async def campus_test():
    """Simple test endpoint to confirm this router is working."""
    return {"router": "campus", "status": "working"}


@router.get("/protected-test")
async def campus_protected_test(current_user: User = Depends(get_current_user)):
    """Requires a valid Bearer token. Confirms login protection works here."""
    return {
        "router": "campus",
        "status": "working",
        "authenticated_as": current_user.username,
    }
