"""Письмо «ролик готов» с повтором после сбоя почты.

Revision ID: 0030
Revises: 0029
"""

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("generations", sa.Column("ready_mail_status", sa.String(16), nullable=True))
    op.add_column(
        "generations",
        sa.Column("ready_mail_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_generations_ready_mail_status", "generations", ["ready_mail_status"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_generations_ready_mail_status", table_name="generations")
    op.drop_column("generations", "ready_mail_attempts")
    op.drop_column("generations", "ready_mail_status")
