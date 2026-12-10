"""User-owned educational video storyboard and rendered-media APIs."""

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.video_project import VideoProject
from app.models.user import User
from app.schemas.video import VideoCreate, VideoRead
from app.services import video_service

router = APIRouter(prefix="/api/video", tags=["Video"])


def _get_my_project(db: Session, user: User, project_id: int) -> VideoProject:
    project = video_service.get_project(db, user.id, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Video project not found.")
    return project


@router.get("/test")
async def video_test():
    return {"router": "video", "status": "working"}


@router.get("/protected-test")
async def video_protected_test(current_user: User = Depends(get_current_user)):
    return {
        "router": "video",
        "status": "working",
        "authenticated_as": current_user.username,
    }


@router.post(
    "/projects",
    response_model=VideoRead,
    status_code=status.HTTP_201_CREATED,
)
def create_video_project(
    payload: VideoCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return video_service.create_project(
        db, current_user.id, payload.model_dump()
    )


@router.get("/projects", response_model=list[VideoRead])
def list_video_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return video_service.list_projects(db, current_user.id)


@router.get("/projects/{project_id}", response_model=VideoRead)
def read_video_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_my_project(db, current_user, project_id)


@router.put("/projects/{project_id}/render", response_model=VideoRead)
def upload_video_render(
    project_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_my_project(db, current_user, project_id)
    try:
        video_service.save_render(db, project, file)
    except video_service.VideoUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    finally:
        file.file.close()
    return project


@router.get("/projects/{project_id}/content")
def read_video_content(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_my_project(db, current_user, project_id)
    path = video_service.resolve_render_path(project)
    if project.status != "ready" or path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Rendered video is not available.")
    return FileResponse(
        path,
        media_type="video/webm",
        filename="educational-video.webm",
    )


@router.delete(
    "/projects/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_video_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_my_project(db, current_user, project_id)
    video_service.delete_project(db, project)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
