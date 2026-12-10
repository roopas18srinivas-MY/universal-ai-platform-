"""add campus content and administrator flag

Revision ID: a16b6f501f2a
Revises: e95a90b62c14
Create Date: 2026-12-10 18:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a16b6f501f2a"
down_revision: Union[str, Sequence[str], None] = "e95a90b62c14"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_admin",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    op.create_table(
        "campus_info",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("contact_email", sa.String(length=255), nullable=True),
        sa.Column("resources", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campus_info")),
    )
    op.create_table(
        "campus_departments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("contact_email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campus_departments")),
    )
    with op.batch_alter_table("campus_departments") as batch_op:
        batch_op.create_index(
            batch_op.f("ix_campus_departments_name"), ["name"], unique=True
        )

    op.create_table(
        "campus_announcements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_campus_announcements_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campus_announcements")),
    )
    with op.batch_alter_table("campus_announcements") as batch_op:
        batch_op.create_index(
            batch_op.f("ix_campus_announcements_is_published"),
            ["is_published"],
            unique=False,
        )

    op.create_table(
        "campus_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("registration_url", sa.String(length=500), nullable=True),
        sa.Column("is_published", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_campus_events_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campus_events")),
    )
    with op.batch_alter_table("campus_events") as batch_op:
        batch_op.create_index(
            batch_op.f("ix_campus_events_is_published"),
            ["is_published"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("campus_events") as batch_op:
        batch_op.drop_index(batch_op.f("ix_campus_events_is_published"))
    op.drop_table("campus_events")

    with op.batch_alter_table("campus_announcements") as batch_op:
        batch_op.drop_index(batch_op.f("ix_campus_announcements_is_published"))
    op.drop_table("campus_announcements")

    with op.batch_alter_table("campus_departments") as batch_op:
        batch_op.drop_index(batch_op.f("ix_campus_departments_name"))
    op.drop_table("campus_departments")
    op.drop_table("campus_info")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("is_admin")
