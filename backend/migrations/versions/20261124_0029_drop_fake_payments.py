"""Пробная платёжка в БД больше не нужна: подделки провайдера живут только в тестах.

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("fake_payments")


def downgrade() -> None:
    op.create_table(
        "fake_payments",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("idempotence_key", sa.String(64), nullable=False, unique=True),
        sa.Column("amount_kopecks", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(128), nullable=False),
        sa.Column("return_url", sa.String(500), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
