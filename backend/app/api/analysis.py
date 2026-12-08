"""Analysis router (placeholder - real analysis features come later)."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.user import User

router = APIRouter(
    prefix="/api/analysis",
    tags=["Analysis"],
)


@router.get("/test")
async def analysis_test():
    """Simple test endpoint to confirm this router is working."""
    return {"router": "analysis", "status": "working"}


@router.get("/protected-test")
async def analysis_protected_test(current_user: User = Depends(get_current_user)):
    """Requires a valid Bearer token. Confirms login protection works here."""
    return {
        "router": "analysis",
        "status": "working",
        "authenticated_as": current_user.username,
    }
