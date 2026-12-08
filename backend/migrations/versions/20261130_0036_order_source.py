"""Источник заказа: покупка или проверка из админки без оплаты через Robokassa.

Revision ID: 0036
Revises: 0035
"""

import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("source", sa.String(16), nullable=False, server_default="customer"),
    )


def downgrade() -> None:
    op.drop_column("orders", "source")
