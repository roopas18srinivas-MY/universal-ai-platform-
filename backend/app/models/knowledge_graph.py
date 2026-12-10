"""Persisted knowledge graphs and their document-backed nodes and edges."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, utc_now

if TYPE_CHECKING:
    from app.models.document import Document


class KnowledgeGraph(Base):
    __tablename__ = "knowledge_graphs"
    __table_args__ = (
        UniqueConstraint("document_id", name="uq_knowledge_graphs_document_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )

    document: Mapped["Document"] = relationship(back_populates="knowledge_graph")
    nodes: Mapped[list["KnowledgeGraphNode"]] = relationship(
        back_populates="graph",
        cascade="all, delete-orphan",
        order_by="KnowledgeGraphNode.id",
    )
    edges: Mapped[list["KnowledgeGraphEdge"]] = relationship(
        back_populates="graph",
        cascade="all, delete-orphan",
        order_by="KnowledgeGraphEdge.id",
    )


class KnowledgeGraphNode(Base):
    __tablename__ = "knowledge_graph_nodes"
    __table_args__ = (
        UniqueConstraint(
            "graph_id", "normalized_label", name="uq_knowledge_graph_nodes_label"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    graph_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_graphs.id", ondelete="CASCADE")
    )
    label: Mapped[str] = mapped_column(String(255))
    normalized_label: Mapped[str] = mapped_column(String(255))
    entity_type: Mapped[str] = mapped_column(String(80))
    properties: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    source_text: Mapped[str] = mapped_column(Text)

    graph: Mapped["KnowledgeGraph"] = relationship(back_populates="nodes")


class KnowledgeGraphEdge(Base):
    __tablename__ = "knowledge_graph_edges"
    __table_args__ = (
        UniqueConstraint(
            "graph_id",
            "source_node_id",
            "target_node_id",
            "relationship_type",
            name="uq_knowledge_graph_edges_relation",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    graph_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_graphs.id", ondelete="CASCADE")
    )
    source_node_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_graph_nodes.id", ondelete="CASCADE")
    )
    target_node_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_graph_nodes.id", ondelete="CASCADE")
    )
    relationship_type: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    source_text: Mapped[str] = mapped_column(Text)

    graph: Mapped["KnowledgeGraph"] = relationship(back_populates="edges")
