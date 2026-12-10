"""Schemas for uploaded document records (file details only)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    stored_path: str = Field(min_length=1, max_length=500)
    content_type: str | None = Field(default=None, max_length=100)
    size_bytes: int = Field(default=0, ge=0)


class DocumentUpdate(BaseModel):
    status: str = Field(min_length=1, max_length=30)


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    filename: str
    stored_path: str
    content_type: str | None
    size_bytes: int
    status: str
    processed_at: datetime | None
    processing_error: str | None
    created_at: datetime
    updated_at: datetime


class DocumentPublic(BaseModel):
    """What the API returns. Leaves out stored_path (the server's folder layout)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    content_type: str | None
    size_bytes: int
    status: str
    processed_at: datetime | None
    processing_error: str | None
    created_at: datetime
    updated_at: datetime


class ChunkRead(BaseModel):
    """One piece of a processed document's text."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    chunk_index: int
    content: str


class ProcessResult(BaseModel):
    """Returned after a document has been processed."""

    document: DocumentPublic
    chunk_count: int
    character_count: int


class ExtractedTextRead(BaseModel):
    document_id: int
    text: str
    character_count: int