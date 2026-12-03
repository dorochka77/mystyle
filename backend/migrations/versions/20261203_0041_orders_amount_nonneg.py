"""Сумма заказа может быть нулевой: пробный стенд запускает разбор без оплаты.

Revision ID: 0041
Revises: 0040
"""

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_orders_amount_positive", "orders", type_="check")
    op.create_check_constraint("ck_orders_amount_nonneg", "orders", "amount_kopecks >= 0")


def downgrade() -> None:
    op.drop_constraint("ck_orders_amount_nonneg", "orders", type_="check")
    op.create_check_constraint("ck_orders_amount_positive", "orders", "amount_kopecks > 0")
