"""Template configuration and immutable checkout snapshot.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scenarios", sa.Column("revision", sa.Integer(), nullable=False, server_default="1")
    )
    op.alter_column("scenarios", "revision", server_default=None)
    op.add_column("scenarios", sa.Column("generation_config", sa.JSON(), nullable=True))
    op.add_column("orders", sa.Column("template_snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "template_snapshot")
    op.drop_column("scenarios", "generation_config")
    op.drop_column("scenarios", "revision")
