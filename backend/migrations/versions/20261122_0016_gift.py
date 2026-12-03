"""Подарочный ролик: ссылка-открытка, имя дарителя, пожелание.

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("gift_token", sa.String(64)))
    op.create_unique_constraint("uq_orders_gift_token", "orders", ["gift_token"])
    op.add_column("orders", sa.Column("gift_from", sa.String(60)))
    op.add_column("orders", sa.Column("gift_message", sa.String(200)))


def downgrade() -> None:
    op.drop_column("orders", "gift_message")
    op.drop_column("orders", "gift_from")
    op.drop_constraint("uq_orders_gift_token", "orders")
    op.drop_column("orders", "gift_token")
