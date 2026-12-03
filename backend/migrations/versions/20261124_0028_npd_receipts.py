"""NPD receipt outbox and encrypted Moy Nalog session.

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "npd_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "payment_attempt_id",
            sa.Uuid(),
            sa.ForeignKey("payment_attempts.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount_kopecks", sa.Integer(), nullable=False),
        sa.Column("service_name", sa.String(200), nullable=False),
        sa.Column("operation_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("customer_email", sa.String(254)),
        sa.Column("receipt_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("email_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("receipt_uuid", sa.String(64), unique=True),
        sa.Column("receipt_url", sa.String(500)),
        sa.Column("inn", sa.String(12)),
        sa.Column("cancel_status", sa.String(24)),
        sa.Column("last_error", sa.String(64)),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("email_sent_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_npd_receipts_order_id", "npd_receipts", ["order_id"])
    op.create_index("ix_npd_receipts_receipt_status", "npd_receipts", ["receipt_status"])
    op.create_table(
        "nalog_sessions",
        sa.Column("key", sa.String(32), primary_key=True),
        sa.Column("inn", sa.String(12)),
        sa.Column("token_expire_in", sa.DateTime(timezone=True)),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="disconnected"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("nalog_sessions")
    op.drop_index("ix_npd_receipts_receipt_status", table_name="npd_receipts")
    op.drop_index("ix_npd_receipts_order_id", table_name="npd_receipts")
    op.drop_table("npd_receipts")
