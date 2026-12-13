"""Партнёрские ссылки блогеров: партнёры, переходы, привязанные заказы, выплаты.

Revision ID: 0048
Revises: 0047
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "partners",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("percent", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("percent >= 0 AND percent <= 100", name="ck_partners_percent"),
    )
    op.create_table(
        "partner_clicks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "partner_id",
            sa.Integer(),
            sa.ForeignKey("partners.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("visitor_hash", sa.String(64), nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("partner_id", "visitor_hash", "day", name="uq_partner_click_day"),
    )
    op.create_index("ix_partner_clicks_partner_id", "partner_clicks", ["partner_id"])
    op.create_index("ix_partner_clicks_created_at", "partner_clicks", ["created_at"])
    op.create_table(
        "partner_orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "partner_id",
            sa.Integer(),
            sa.ForeignKey("partners.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("percent", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_partner_orders_partner_id", "partner_orders", ["partner_id"])
    op.create_table(
        "partner_payouts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "partner_id",
            sa.Integer(),
            sa.ForeignKey("partners.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount_kopecks", sa.Integer(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(300), nullable=False, server_default=""),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount_kopecks > 0", name="ck_partner_payouts_amount"),
    )
    op.create_index("ix_partner_payouts_partner_id", "partner_payouts", ["partner_id"])


def downgrade() -> None:
    op.drop_index("ix_partner_payouts_partner_id", table_name="partner_payouts")
    op.drop_table("partner_payouts")
    op.drop_index("ix_partner_orders_partner_id", table_name="partner_orders")
    op.drop_table("partner_orders")
    op.drop_index("ix_partner_clicks_created_at", table_name="partner_clicks")
    op.drop_index("ix_partner_clicks_partner_id", table_name="partner_clicks")
    op.drop_table("partner_clicks")
    op.drop_table("partners")
