"""Persistent serialization point for provider capacity reservations.

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("provider_gates", sa.Column("provider", sa.String(32), primary_key=True))


def downgrade() -> None:
    op.drop_table("provider_gates")
