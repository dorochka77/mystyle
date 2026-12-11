"""Перегенерация образа: счётчик бесплатных перерисовок и очередь картинок.

Revision ID: 0046
Revises: 0045
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "order_reports",
        sa.Column("regenerations_used", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("order_reports", sa.Column("regen_queue", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("order_reports", "regen_queue")
    op.drop_column("order_reports", "regenerations_used")
