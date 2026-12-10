"""Persistence and safe browser-rendered video storage."""

import os
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.core.config import settings
from app.models.video_project import VideoProject

MAX_RENDER_BYTES = 50 * 1024 * 1024
_WEBM_MAGIC = b"\x1aE\xdf\xa3"


class VideoUploadError(Exception):
    """A rendered video is invalid or exceeds the supported size."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def build_storyboard(topic: str, level: str) -> list[dict[str, str]]:
    return [
        {
            "title": f"Introduction: {topic}",
            "narration": f"This {level.lower()} lesson introduces {topic}.",
        },
        {
            "title": "Key ideas",
            "narration": (
                f"Use this slide to explain the main ideas about {topic} "
                "using verified course materials."
            ),
        },
        {
            "title": "Review",
            "narration": (
                f"Review what you learned about {topic} and consult trusted "
                "sources for further study."
            ),
        },
    ]


def create_project(db: Session, user_id: int, values: dict) -> VideoProject:
    project = VideoProject(
        user_id=user_id,
        **values,
        resolution="1280x720",
        media_format="webm",
        status="awaiting_render",
        storyboard=build_storyboard(
            values["topic"], values["level"]
        ),
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def list_projects(db: Session, user_id: int) -> list[VideoProject]:
    statement = (
        select(VideoProject)
        .where(VideoProject.user_id == user_id)
        .order_by(VideoProject.created_at.desc())
    )
    return list(db.scalars(statement))


def get_project(
    db: Session, user_id: int, project_id: int
) -> VideoProject | None:
    statement = select(VideoProject).where(
        VideoProject.id == project_id,
        VideoProject.user_id == user_id,
    )
    return db.scalar(statement)


def render_directory() -> Path:
    return settings.upload_dir / "videos"


def resolve_render_path(project: VideoProject) -> Path | None:
    if not project.stored_filename:
        return None
    directory = render_directory().resolve()
    path = (directory / project.stored_filename).resolve()
    if path.parent != directory:
        return None
    return path


def save_render(db: Session, project: VideoProject, upload: UploadFile) -> int:
    content_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
    original_name = Path(upload.filename or "").name
    if content_type != "video/webm" or Path(original_name).suffix.lower() != ".webm":
        raise VideoUploadError("Upload a rendered .webm video.", 415)

    directory = render_directory()
    directory.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}.webm"
    temporary_path = directory / f"{uuid.uuid4().hex}.part"
    target_path = directory / stored_filename
    size = 0
    prefix = bytearray()

    try:
        with temporary_path.open("xb") as destination:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_RENDER_BYTES:
                    raise VideoUploadError("Rendered video exceeds the 50 MB limit.", 413)
                if len(prefix) < len(_WEBM_MAGIC):
                    prefix.extend(chunk[: len(_WEBM_MAGIC) - len(prefix)])
                destination.write(chunk)
        if size == 0:
            raise VideoUploadError("Rendered video is empty.")
        if bytes(prefix) != _WEBM_MAGIC:
            raise VideoUploadError("The uploaded file is not a valid WebM video.")
        os.replace(temporary_path, target_path)
    except VideoUploadError:
        temporary_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        temporary_path.unlink(missing_ok=True)
        raise VideoUploadError("Video storage is unavailable.", 500) from exc

    old_path = resolve_render_path(project)
    project.stored_filename = stored_filename
    project.size_bytes = size
    project.status = "ready"
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        target_path.unlink(missing_ok=True)
        raise
    if old_path is not None and old_path != target_path:
        old_path.unlink(missing_ok=True)
    db.refresh(project)
    return size


def delete_project(db: Session, project: VideoProject) -> None:
    render_path = resolve_render_path(project)
    db.delete(project)
    db.commit()
    if render_path is not None:
        render_path.unlink(missing_ok=True)
