"""Documents router: upload, list, download and delete the user's own files."""

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.document import ChunkRead, DocumentCreate, DocumentPublic, ProcessResult
from app.services import document_service
from app.utils.text_extraction import (
    SUPPORTED_EXTENSIONS,
    ExtractionError,
    chunk_text,
    extract_text,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"],
)

CHUNK_SIZE = 1024 * 1024  # files are read 1 MB at a time

# The first bytes a real file of each type must start with.
_SIGNATURES = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "docx": (b"PK\x03\x04",),
    "xlsx": (b"PK\x03\x04",),
}

# Content types come from the extension, never from what the client claims.
_CONTENT_TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "txt": "text/plain",
    "csv": "text/csv",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@router.get("/test")
async def documents_test():
    """Simple test endpoint to confirm this router is working."""
    return {"router": "documents", "status": "working"}


def _not_found(message: str = "Document not found.") -> HTTPException:
    # Same answer for "does not exist" and "belongs to someone else".
    return HTTPException(status_code=404, detail=message)


def _clean_filename(raw: str | None) -> str:
    """Keeps only the last part of the name and drops control characters."""
    name = (raw or "").replace("\\", "/").split("/")[-1].strip()
    name = "".join(ch for ch in name if ch.isprintable())
    if len(name) > 255:
        suffix = Path(name).suffix
        name = name[: 255 - len(suffix)] + suffix
    return name or "file"


def _signature_ok(ext: str, first_bytes: bytes) -> bool:
    signatures = _SIGNATURES.get(ext)
    if signatures is not None:
        return first_bytes.startswith(signatures)
    if ext in ("txt", "csv"):
        return b"\x00" not in first_bytes  # binary data is not a text file
    return True


def _resolve_inside_uploads(stored_path: str) -> Path | None:
    """Returns the real file path, or None if it would leave the uploads folder."""
    base = settings.upload_dir.resolve()
    candidate = (base / stored_path).resolve()
    if candidate == base or base not in candidate.parents:
        return None
    return candidate


# Plain "def" routes: file and database work is blocking, so FastAPI runs them
# in a worker thread. Every route is scoped to the logged-in user.
@router.post("", response_model=DocumentPublic, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Uploads a file. The allowed types and the size limit come from settings."""
    original_name = _clean_filename(file.filename)
    ext = Path(original_name).suffix.lower().lstrip(".")
    if ext not in settings.allowed_extensions_list:
        raise HTTPException(
            status_code=400,
            detail="File type not allowed. Allowed types: "
            + ", ".join(settings.allowed_extensions_list),
        )

    # Stored under a random name, so the uploaded name is never used as a path.
    relative_path = f"{current_user.id}/{uuid.uuid4().hex}.{ext}"
    destination = settings.upload_dir / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)

    max_bytes = settings.max_upload_size_bytes
    size = 0
    first_chunk = True
    try:
        with open(destination, "wb") as out:
            while True:
                chunk = file.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                if first_chunk:
                    first_chunk = False
                    if not _signature_ok(ext, chunk):
                        raise HTTPException(
                            status_code=400,
                            detail="File content does not match its file type.",
                        )
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File is too large. Maximum size is {settings.max_upload_size_mb} MB.",
                    )
                out.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="File is empty.")
        return document_service.create_document(
            db,
            current_user.id,
            DocumentCreate(
                filename=original_name,
                stored_path=relative_path,
                content_type=_CONTENT_TYPES.get(ext),
                size_bytes=size,
            ),
        )
    except BaseException:
        # Never leave a half-written or unrecorded file behind.
        destination.unlink(missing_ok=True)
        raise


@router.get("", response_model=list[DocumentPublic])
def list_my_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lists your documents."""
    return document_service.list_documents(db, current_user.id)


@router.get("/{document_id}", response_model=DocumentPublic)
def read_my_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns the details of one of your documents."""
    document = document_service.get_document(db, current_user.id, document_id)
    if document is None:
        raise _not_found()
    return document


@router.get("/{document_id}/download")
def download_my_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Downloads one of your files (always sent as an attachment)."""
    document = document_service.get_document(db, current_user.id, document_id)
    if document is None:
        raise _not_found()
    path = _resolve_inside_uploads(document.stored_path)
    if path is None or not path.is_file():
        raise _not_found("File not found on the server.")
    return FileResponse(
        path,
        filename=document.filename,
        media_type=document.content_type or "application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/{document_id}/process", response_model=ProcessResult)
def process_my_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Reads the text of one of your documents and stores it as chunks.

    Safe to call again: the old chunks are replaced by the new ones.
    """
    document = document_service.get_document(db, current_user.id, document_id)
    if document is None:
        raise _not_found()
    path = _resolve_inside_uploads(document.stored_path)
    if path is None or not path.is_file():
        raise _not_found("File not found on the server.")

    ext = path.suffix.lower().lstrip(".")
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Cannot process .%s files. Supported types: %s"
            % (ext, ", ".join(SUPPORTED_EXTENSIONS)),
        )

    try:
        text = extract_text(path, ext)
    except ExtractionError as exc:
        document_service.mark_failed(db, document)
        raise HTTPException(status_code=422, detail=str(exc))

    chunks = chunk_text(text, settings.rag_chunk_size, settings.rag_chunk_overlap)
    document = document_service.replace_chunks(db, document, chunks)
    return ProcessResult(
        document=document, chunk_count=len(chunks), character_count=len(text)
    )


@router.get("/{document_id}/chunks", response_model=list[ChunkRead])
def read_my_document_chunks(
    document_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns the text chunks of one of your processed documents."""
    document = document_service.get_document(db, current_user.id, document_id)
    if document is None:
        raise _not_found()
    if document.status != "processed":
        raise HTTPException(
            status_code=409,
            detail="This document has not been processed yet. "
            "Call POST /api/documents/{id}/process first.",
        )
    return document_service.list_chunks(db, document.id, skip, limit)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes the record and the file."""
    document = document_service.get_document(db, current_user.id, document_id)
    if document is None:
        raise _not_found()
    path = _resolve_inside_uploads(document.stored_path)
    document_service.delete_document(db, current_user.id, document_id)
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete file %s", path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)