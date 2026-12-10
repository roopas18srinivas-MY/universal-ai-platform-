"""add persisted document knowledge graphs

Revision ID: c8d92c3f91a0
Revises: b4e1a9c7d205
Create Date: 2026-12-10 16:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8d92c3f91a0"
down_revision: Union[str, Sequence[str], None] = "b4e1a9c7d205"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "knowledge_graphs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_knowledge_graphs_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_graphs")),
        sa.UniqueConstraint(
            "document_id", name=op.f("uq_knowledge_graphs_document_id")
        ),
    )
    op.create_table(
        "knowledge_graph_nodes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("graph_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("normalized_label", sa.String(length=255), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("properties", sa.JSON(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["graph_id"],
            ["knowledge_graphs.id"],
            name=op.f("fk_knowledge_graph_nodes_graph_id_knowledge_graphs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_graph_nodes")),
        sa.UniqueConstraint(
            "graph_id",
            "normalized_label",
            name=op.f("uq_knowledge_graph_nodes_label"),
        ),
    )
    op.create_table(
        "knowledge_graph_edges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("graph_id", sa.Integer(), nullable=False),
        sa.Column("source_node_id", sa.Integer(), nullable=False),
        sa.Column("target_node_id", sa.Integer(), nullable=False),
        sa.Column("relationship_type", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["graph_id"],
            ["knowledge_graphs.id"],
            name=op.f("fk_knowledge_graph_edges_graph_id_knowledge_graphs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_node_id"],
            ["knowledge_graph_nodes.id"],
            name=op.f("fk_knowledge_graph_edges_source_node_id_knowledge_graph_nodes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_node_id"],
            ["knowledge_graph_nodes.id"],
            name=op.f("fk_knowledge_graph_edges_target_node_id_knowledge_graph_nodes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_graph_edges")),
        sa.UniqueConstraint(
            "graph_id",
            "source_node_id",
            "target_node_id",
            "relationship_type",
            name=op.f("uq_knowledge_graph_edges_relation"),
        ),
    )


def downgrade() -> None:
    op.drop_table("knowledge_graph_edges")
    op.drop_table("knowledge_graph_nodes")
    op.drop_table("knowledge_graphs")
