"""Доплата «Образ в других цветах»: купленные наборы оттенков в отчёте разбора.

Revision ID: 0047
Revises: 0046
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("order_reports", sa.Column("color_sets", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("order_reports", "color_sets")
