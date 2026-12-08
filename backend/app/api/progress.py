"""Progress router: the logged-in user's own progress records."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.progress import ProgressCreate, ProgressRead, ProgressUpdate
from app.services import progress_service

router = APIRouter(
    prefix="/api/progress",
    tags=["Progress"],
)


@router.get("/test")
async def progress_test():
    """Simple test endpoint to confirm this router is working."""
    return {"router": "progress", "status": "working"}


def _not_found() -> HTTPException:
    # Same answer for "does not exist" and "belongs to someone else",
    # so record ids cannot be probed.
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="Progress record not found."
    )


# Plain "def" routes: the database calls are blocking, so FastAPI runs them
# in a worker thread. Every route is scoped to the logged-in user.
@router.post("", response_model=ProgressRead, status_code=status.HTTP_201_CREATED)
def create_my_progress(
    payload: ProgressCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Creates a progress record for you."""
    return progress_service.create_progress(db, current_user.id, payload)


@router.get("", response_model=list[ProgressRead])
def list_my_progress(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lists your progress records."""
    return progress_service.list_progress(db, current_user.id)


@router.get("/{record_id}", response_model=ProgressRead)
def read_my_progress(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns one of your progress records."""
    record = progress_service.get_progress(db, current_user.id, record_id)
    if record is None:
        raise _not_found()
    return record


@router.put("/{record_id}", response_model=ProgressRead)
def update_my_progress(
    record_id: int,
    payload: ProgressUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Updates status and/or score. Fields you leave out are not changed."""
    if "status" in payload.model_fields_set and payload.status is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="status cannot be null.",
        )
    record = progress_service.update_progress(db, current_user.id, record_id, payload)
    if record is None:
        raise _not_found()
    return record


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_progress(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes one of your progress records."""
    if not progress_service.delete_progress(db, current_user.id, record_id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
