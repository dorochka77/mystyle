"""Store verified template video examples and immutable administrative recipes.

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("scenarios", sa.Column("example_video_s3_key", sa.String(200), nullable=True))
    op.add_column("scenarios", sa.Column("example_recipe_digest", sa.String(64), nullable=True))
    op.add_column("sandbox_runs", sa.Column("template_snapshot", sa.JSON(), nullable=True))
    op.add_column(
        "sandbox_runs",
        sa.Column("source_purged", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("sandbox_runs", "source_purged", server_default=None)
    # A cover is not a video example. Preserve purchases/snapshots and require review.
    op.execute("UPDATE scenarios SET is_active = false")


def downgrade() -> None:
    op.drop_column("sandbox_runs", "source_purged")
    op.drop_column("sandbox_runs", "template_snapshot")
    op.drop_column("scenarios", "example_recipe_digest")
    op.drop_column("scenarios", "example_video_s3_key")
