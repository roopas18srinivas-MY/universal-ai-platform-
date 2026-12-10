"""Document record database functions. Every function is scoped to one user."""

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database.base import utc_now
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_graph import KnowledgeGraph
from app.schemas.document import DocumentCreate, DocumentUpdate


def create_document(db: Session, user_id: int, payload: DocumentCreate) -> Document:
    document = Document(user_id=user_id, **payload.model_dump())
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def get_document(db: Session, user_id: int, document_id: int) -> Document | None:
    return db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )


def list_documents(db: Session, user_id: int) -> list[Document]:
    stmt = select(Document).where(Document.user_id == user_id).order_by(Document.id)
    return list(db.scalars(stmt))


def update_document_status(
    db: Session, user_id: int, document_id: int, payload: DocumentUpdate
) -> Document | None:
    document = get_document(db, user_id, document_id)
    if document is None:
        return None
    document.status = payload.status
    db.commit()
    db.refresh(document)
    return document


def delete_document(db: Session, user_id: int, document_id: int) -> bool:
    document = get_document(db, user_id, document_id)
    if document is None:
        return False
    db.delete(document)
    db.commit()
    return True


def mark_processing(db: Session, document: Document) -> None:
    document.status = "processing"
    document.processing_error = None
    document.processed_at = None
    db.commit()


def replace_chunks(
    db: Session,
    document: Document,
    chunks: list[str],
    extracted_text: str | None = None,
) -> Document:
    """Saves the chunks (replacing any old ones) and marks the document processed."""
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    graph = db.scalar(
        select(KnowledgeGraph).where(KnowledgeGraph.document_id == document.id)
    )
    if graph is not None:
        db.delete(graph)
    db.add_all(
        DocumentChunk(document_id=document.id, chunk_index=i, content=text)
        for i, text in enumerate(chunks)
    )
    document.status = "processed"
    document.extracted_text = extracted_text
    document.processed_at = utc_now()
    document.processing_error = None
    db.commit()
    db.refresh(document)
    return document


def mark_failed(
    db: Session, document: Document, error_message: str | None = None
) -> None:
    """Marks the document as failed and removes any chunks from an earlier run."""
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    graph = db.scalar(
        select(KnowledgeGraph).where(KnowledgeGraph.document_id == document.id)
    )
    if graph is not None:
        db.delete(graph)
    document.status = "failed"
    document.extracted_text = None
    document.processed_at = None
    document.processing_error = error_message
    db.commit()


def get_extracted_text(db: Session, document: Document) -> str | None:
    if document.extracted_text is not None:
        return document.extracted_text
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_index)
        )
    )
    if not chunks:
        return None
    return "\n".join(chunk.content for chunk in chunks)


def count_chunks(db: Session, document_id: int) -> int:
    return db.scalar(
        select(func.count())
        .select_from(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
    ) or 0


def list_chunks(
    db: Session, document_id: int, skip: int = 0, limit: int = 50
) -> list[DocumentChunk]:
    stmt = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt))