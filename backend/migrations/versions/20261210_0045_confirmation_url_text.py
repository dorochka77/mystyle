"""Ссылка на оплату Robokassa длиннее 500 символов: чек и адреса возврата.

Revision ID: 0045
Revises: 0044
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "payment_attempts",
        "confirmation_url",
        existing_type=sa.String(500),
        type_=sa.Text(),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "payment_attempts",
        "confirmation_url",
        existing_type=sa.Text(),
        type_=sa.String(500),
        existing_nullable=True,
    )
