"""video options: 10 s and 15 s with their own prices

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OPTIONS = [(10, 25000, 1), (15, 30000, 2)]  # секунды, копейки, порядок


def upgrade() -> None:
    table = op.create_table(
        "video_options",
        sa.Column("duration_s", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("price_kopecks", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("duration_s > 0", name="ck_video_options_duration_positive"),
        sa.CheckConstraint("price_kopecks > 0", name="ck_video_options_price_positive"),
    )
    op.bulk_insert(
        table,
        [
            {"duration_s": d, "price_kopecks": p, "sort_order": o, "is_active": True}
            for d, p, o in OPTIONS
        ],
    )
    op.drop_column("scenarios", "price_kopecks")
    op.drop_column("scenarios", "duration_s")


def downgrade() -> None:
    op.add_column(
        "scenarios",
        sa.Column("duration_s", sa.Integer(), nullable=False, server_default="5"),
    )
    op.add_column(
        "scenarios",
        sa.Column("price_kopecks", sa.Integer(), nullable=False, server_default="25000"),
    )
    op.create_check_constraint("ck_scenarios_price_positive", "scenarios", "price_kopecks > 0")
    op.create_check_constraint("ck_scenarios_duration_positive", "scenarios", "duration_s > 0")
    op.drop_table("video_options")
