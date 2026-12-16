"""Цена разбора 300 ₽, промокод по умолчанию 150 ₽.

Revision ID: 0050
Revises: 0049
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE products SET price_kopecks = 30000 WHERE slug = 'razbor'")
    op.alter_column(
        "promo_codes",
        "price_kopecks",
        existing_type=sa.Integer(),
        server_default="15000",
    )
    op.execute("UPDATE promo_codes SET price_kopecks = 15000 WHERE price_kopecks = 14900")


def downgrade() -> None:
    op.execute("UPDATE promo_codes SET price_kopecks = 14900 WHERE price_kopecks = 15000")
    op.alter_column(
        "promo_codes",
        "price_kopecks",
        existing_type=sa.Integer(),
        server_default="14900",
    )
    op.execute("UPDATE products SET price_kopecks = 29900 WHERE slug = 'razbor'")
