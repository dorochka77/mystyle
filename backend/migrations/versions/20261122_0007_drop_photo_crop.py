"""Кадр 9:16 теперь только автоматический: убираем столбцы ручного сдвига.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = ("crop_x", "crop_y")


def upgrade() -> None:
    for name in COLUMNS:
        op.drop_column("photos", name)


def downgrade() -> None:
    for name in COLUMNS:
        op.add_column("photos", sa.Column(name, sa.Integer(), nullable=True))
