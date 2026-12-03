"""Загруженные фото.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "photos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("draft_token_hash", sa.String(64), nullable=False),
        sa.Column("s3_key", sa.String(200), nullable=False, unique=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="uploaded"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("width > 0 AND height > 0", name="ck_photos_dims_positive"),
        sa.CheckConstraint("size_bytes > 0", name="ck_photos_size_positive"),
    )
    op.create_index("ix_photos_draft_token_hash", "photos", ["draft_token_hash"])
    op.create_index("ix_photos_expires_at", "photos", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_photos_expires_at", table_name="photos")
    op.drop_index("ix_photos_draft_token_hash", table_name="photos")
    op.drop_table("photos")
