"""Подтверждение фото уходит в очередь: поля результата могут быть пустыми, пока воркер не закончит.

Revision ID: 0035
Revises: 0034
"""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("photos", sa.Column("reject_code", sa.String(64), nullable=True))
    op.alter_column("photos", "s3_key", existing_type=sa.String(200), nullable=True)
    op.alter_column("photos", "width", existing_type=sa.Integer(), nullable=True)
    op.alter_column("photos", "height", existing_type=sa.Integer(), nullable=True)
    op.alter_column("photos", "size_bytes", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.alter_column("photos", "size_bytes", existing_type=sa.Integer(), nullable=False)
    op.alter_column("photos", "height", existing_type=sa.Integer(), nullable=False)
    op.alter_column("photos", "width", existing_type=sa.Integer(), nullable=False)
    op.alter_column("photos", "s3_key", existing_type=sa.String(200), nullable=False)
    op.drop_column("photos", "reject_code")
