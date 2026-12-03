"""Remove unused prototype duration/price options.

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("video_options")


def downgrade() -> None:
    # Только схема: старые неиспользуемые тарифы не восстанавливаются выдуманными ценами.
    op.create_table(
        "video_options",
        sa.Column("duration_s", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("price_kopecks", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("duration_s > 0", name="ck_video_options_duration_positive"),
        sa.CheckConstraint("price_kopecks > 0", name="ck_video_options_price_positive"),
    )
