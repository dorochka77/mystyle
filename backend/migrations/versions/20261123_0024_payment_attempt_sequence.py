"""Order payment attempts independently of timestamp precision or UUID order.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payment_attempts", sa.Column("sequence", sa.Integer(), nullable=True))
    # Исторический порядок при одинаковом created_at неизвестен. Незавершённый
    # заказ с неоднозначной последней попыткой требует ручной сверки, а не нового POST.
    op.execute("""
        UPDATE orders SET status = 'needs_review'
        WHERE status = 'awaiting_payment' AND id IN (
            SELECT p.order_id FROM payment_attempts p
            WHERE p.created_at = (
                SELECT MAX(q.created_at) FROM payment_attempts q WHERE q.order_id = p.order_id
            )
            GROUP BY p.order_id, p.created_at HAVING COUNT(*) > 1
        )
    """)
    op.execute("""
        WITH ranked AS (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY created_at, id) AS number
            FROM payment_attempts
        )
        UPDATE payment_attempts
        SET sequence = (SELECT number FROM ranked WHERE ranked.id = payment_attempts.id)
    """)
    with op.batch_alter_table("payment_attempts") as batch:
        batch.alter_column(
            "sequence", existing_type=sa.Integer(), nullable=False, server_default="1"
        )
        batch.create_unique_constraint("uq_payment_attempt_sequence", ["order_id", "sequence"])


def downgrade() -> None:
    with op.batch_alter_table("payment_attempts") as batch:
        batch.drop_constraint("uq_payment_attempt_sequence", type_="unique")
        batch.drop_column("sequence")
    # needs_review не снимается автоматически: результат сверки нельзя угадать.
