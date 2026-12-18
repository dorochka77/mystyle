"""Причины в воронке, visitor_hash на фото и таблица бесплатных мини-разборов."""

import sqlalchemy as sa
from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("funnel_events", sa.Column("reason", sa.String(length=64), nullable=True))
    op.add_column("photos", sa.Column("visitor_hash", sa.String(length=64), nullable=True))
    op.create_table(
        "free_previews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("photo_id", sa.Uuid(), nullable=False),
        sa.Column("draft_token_hash", sa.String(length=64), nullable=False),
        sa.Column("visitor_hash", sa.String(length=64), nullable=False),
        sa.Column("device_hash", sa.String(length=64), nullable=False),
        sa.Column("ip_hash", sa.String(length=64), nullable=False),
        sa.Column("day", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("limit_reason", sa.String(length=64), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("report", sa.JSON(), nullable=True),
        sa.Column("image_key", sa.String(length=255), nullable=True),
        sa.Column("face_embedding", sa.JSON(), nullable=True),
        sa.Column("cost_kopecks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["photo_id"], ["photos.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("photo_id"),
    )
    op.create_index("ix_free_previews_photo_id", "free_previews", ["photo_id"], unique=True)
    op.create_index("ix_free_previews_draft_token_hash", "free_previews", ["draft_token_hash"])
    op.create_index("ix_free_previews_visitor_hash", "free_previews", ["visitor_hash"])
    op.create_index("ix_free_previews_device_hash", "free_previews", ["device_hash"])
    op.create_index("ix_free_previews_ip_hash", "free_previews", ["ip_hash"])
    op.create_index("ix_free_previews_day", "free_previews", ["day"])
    op.create_index("ix_free_previews_created_at", "free_previews", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_free_previews_created_at", table_name="free_previews")
    op.drop_index("ix_free_previews_day", table_name="free_previews")
    op.drop_index("ix_free_previews_ip_hash", table_name="free_previews")
    op.drop_index("ix_free_previews_device_hash", table_name="free_previews")
    op.drop_index("ix_free_previews_visitor_hash", table_name="free_previews")
    op.drop_index("ix_free_previews_draft_token_hash", table_name="free_previews")
    op.drop_index("ix_free_previews_photo_id", table_name="free_previews")
    op.drop_table("free_previews")
    op.drop_column("photos", "visitor_hash")
    op.drop_column("funnel_events", "reason")
