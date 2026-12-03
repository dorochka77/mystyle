"""Карточка сценария: описание, длительность, своя цена, обложка, архив; снимок промпта в заказе.

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scenarios", sa.Column("description", sa.String(300), nullable=False, server_default="")
    )
    op.add_column(
        "scenarios", sa.Column("duration_s", sa.Integer(), nullable=False, server_default="10")
    )
    op.add_column("scenarios", sa.Column("price_kopecks", sa.Integer()))
    op.add_column("scenarios", sa.Column("cover_s3_key", sa.String(200)))
    op.add_column("scenarios", sa.Column("archived_at", sa.DateTime(timezone=True)))
    # Существующие сценарии продолжают продаваться как раньше: 10 с по цене варианта 10 с.
    op.execute(
        "UPDATE scenarios SET price_kopecks = COALESCE("
        "(SELECT price_kopecks FROM video_options WHERE duration_s = 10), 39000)"
    )
    op.add_column("orders", sa.Column("prompt", sa.Text()))
    op.execute(
        "UPDATE orders SET prompt = "
        "(SELECT prompt FROM scenarios WHERE scenarios.id = orders.scenario_id)"
    )


def downgrade() -> None:
    op.drop_column("orders", "prompt")
    op.drop_column("scenarios", "archived_at")
    op.drop_column("scenarios", "cover_s3_key")
    op.drop_column("scenarios", "price_kopecks")
    op.drop_column("scenarios", "duration_s")
    op.drop_column("scenarios", "description")
