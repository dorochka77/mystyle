"""Поля сценария для покупателя и то, что он в них ввёл.

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("scenarios", sa.Column("fields", sa.JSON()))
    op.add_column("orders", sa.Column("inputs", sa.JSON()))


def downgrade() -> None:
    op.drop_column("orders", "inputs")
    op.drop_column("scenarios", "fields")
