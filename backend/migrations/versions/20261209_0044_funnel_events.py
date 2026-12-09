"""Счётчик воронки: сайт, страница загрузки фото, загрузка фото.

Revision ID: 0044
Revises: 0043
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "funnel_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("visitor_hash", sa.String(64), nullable=False),
        sa.Column("step", sa.String(32), nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("visitor_hash", "step", "day", name="uq_funnel_visitor_step_day"),
    )
    op.create_index("ix_funnel_events_visitor_hash", "funnel_events", ["visitor_hash"])
    op.create_index("ix_funnel_events_created_at", "funnel_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_funnel_events_created_at", table_name="funnel_events")
    op.drop_index("ix_funnel_events_visitor_hash", table_name="funnel_events")
    op.drop_table("funnel_events")
