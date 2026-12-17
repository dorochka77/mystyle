"""Цена разбора 200 ₽, промокод по умолчанию 100 ₽.

Revision ID: 0052
Revises: 0051
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE products SET price_kopecks = 20000 WHERE slug = 'razbor'")
    op.alter_column(
        "promo_codes",
        "price_kopecks",
        existing_type=sa.Integer(),
        server_default="10000",
    )
    op.execute("UPDATE promo_codes SET price_kopecks = 10000 WHERE price_kopecks = 15000")


def downgrade() -> None:
    op.execute("UPDATE promo_codes SET price_kopecks = 15000 WHERE price_kopecks = 10000")
    op.alter_column(
        "promo_codes",
        "price_kopecks",
        existing_type=sa.Integer(),
        server_default="15000",
    )
    op.execute("UPDATE products SET price_kopecks = 30000 WHERE slug = 'razbor'")
