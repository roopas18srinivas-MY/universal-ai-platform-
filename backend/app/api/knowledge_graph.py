"""Generate and retrieve a document's source-grounded knowledge graph."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.knowledge_graph import (
    GenerateKnowledgeGraphRequest,
    KnowledgeGraphRead,
)
from app.services import document_service, knowledge_graph_service
from app.services.gemini_service import AIResponseError

router = APIRouter(
    prefix="/api/documents",
    tags=["Knowledge Graph"],
)


def _document_for_user(document_id: int, user_id: int, db: Session):
    document = document_service.get_document(db, user_id, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


@router.post(
    "/{document_id}/knowledge-graph",
    response_model=KnowledgeGraphRead,
)
def generate_my_document_graph(
    document_id: int,
    payload: GenerateKnowledgeGraphRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generates a graph once per document; set force=true to regenerate it."""
    document = _document_for_user(document_id, current_user.id, db)
    if document.status != "processed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Process this document before generating its knowledge graph.",
        )
    try:
        graph = knowledge_graph_service.generate_document_graph(
            db, document, force=payload.force if payload else False
        )
    except knowledge_graph_service.DocumentNotProcessedError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Process this document before generating its knowledge graph.",
        )
    except knowledge_graph_service.EmptyDocumentTextError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This processed document contains no readable text.",
        )
    except knowledge_graph_service.KnowledgeGraphOutputError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except AIResponseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return knowledge_graph_service.graph_to_read(graph)


@router.get(
    "/{document_id}/knowledge-graph",
    response_model=KnowledgeGraphRead,
)
def read_my_document_graph(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns the graph previously generated for one of your documents."""
    document = _document_for_user(document_id, current_user.id, db)
    if document.status != "processed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Process this document before retrieving its knowledge graph.",
        )
    graph = knowledge_graph_service.get_document_graph(db, document_id)
    if graph is None:
        raise HTTPException(
            status_code=404,
            detail="Knowledge graph has not been generated for this document.",
        )
    return knowledge_graph_service.graph_to_read(graph)
