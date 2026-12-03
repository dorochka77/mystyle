"""Give every order a secret sharing link while preserving existing gift URLs.

Revision ID: 0025
Revises: 0024
"""

import secrets

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.alter_column("gift_token", new_column_name="share_token", existing_type=sa.String(64))
    bind = op.get_bind()
    orders = bind.execute(
        sa.text("SELECT id FROM orders WHERE share_token IS NULL"),
        execution_options={"stream_results": True},
    )
    for batch_rows in orders.partitions(1000):
        for row in batch_rows:
            bind.execute(
                sa.text("UPDATE orders SET share_token = :token WHERE id = :id"),
                {"id": row.id, "token": secrets.token_urlsafe(24)},
            )
    with op.batch_alter_table("orders") as batch:
        batch.alter_column("share_token", existing_type=sa.String(64), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.alter_column(
            "share_token", new_column_name="gift_token", existing_type=sa.String(64), nullable=True
        )
    # Непредсказуемые токены сохраняются; старые переданные ссылки не перевыпускаем.
