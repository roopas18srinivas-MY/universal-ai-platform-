"""add user-owned video projects

Revision ID: b7d14f8a309c
Revises: a16b6f501f2a
Create Date: 2026-12-10 18:40:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7d14f8a309c"
down_revision: Union[str, Sequence[str], None] = "a16b6f501f2a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "video_projects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=False),
        sa.Column("level", sa.String(length=30), nullable=False),
        sa.Column("language", sa.String(length=30), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column(
            "resolution",
            sa.String(length=20),
            nullable=False,
            server_default="1280x720",
        ),
        sa.Column(
            "media_format",
            sa.String(length=20),
            nullable=False,
            server_default="webm",
        ),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="awaiting_render",
        ),
        sa.Column("storyboard", sa.JSON(), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_video_projects_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_video_projects")),
    )
    with op.batch_alter_table("video_projects") as batch_op:
        batch_op.create_index(
            batch_op.f("ix_video_projects_user_id"), ["user_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("video_projects") as batch_op:
        batch_op.drop_index(batch_op.f("ix_video_projects_user_id"))
    op.drop_table("video_projects")
