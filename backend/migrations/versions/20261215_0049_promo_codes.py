"""Промокоды разбора и бесплатный доступ из админки. Цена разбора 299 ₽.

Revision ID: 0049
Revises: 0048
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "promo_codes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("price_kopecks", sa.Integer(), nullable=False, server_default="14900"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("price_kopecks > 0", name="ck_promo_codes_price"),
    )
    op.add_column("orders", sa.Column("promo_code", sa.String(32), nullable=True))
    op.create_index("ix_orders_promo_code", "orders", ["promo_code"])
    op.add_column(
        "users",
        sa.Column("free_access", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE products SET price_kopecks = 29900 WHERE slug = 'razbor'")


def downgrade() -> None:
    op.execute("UPDATE products SET price_kopecks = 19900 WHERE slug = 'razbor'")
    op.drop_column("users", "free_access")
    op.drop_index("ix_orders_promo_code", table_name="orders")
    op.drop_column("orders", "promo_code")
    op.drop_table("promo_codes")
