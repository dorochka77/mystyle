"""Новые цены: 10 с — 390 ₽, 15 с — 490 ₽ (решение владельца 22.11.2026, ролик в 1080p).

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Уже созданные заказы хранят свою цену и не меняются.
    op.execute("UPDATE video_options SET price_kopecks = 39000 WHERE duration_s = 10")
    op.execute("UPDATE video_options SET price_kopecks = 49000 WHERE duration_s = 15")


def downgrade() -> None:
    op.execute("UPDATE video_options SET price_kopecks = 25000 WHERE duration_s = 10")
    op.execute("UPDATE video_options SET price_kopecks = 30000 WHERE duration_s = 15")
