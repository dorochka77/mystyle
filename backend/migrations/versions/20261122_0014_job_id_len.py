"""id задачи RouterAI длиннее 64 символов (у Gemini — 71): расширяем до 255.

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("generations", "sandbox_runs")


def upgrade() -> None:
    for t in TABLES:
        op.alter_column(t, "provider_job_id", type_=sa.String(255), existing_type=sa.String(64))


def downgrade() -> None:
    for t in TABLES:
        op.alter_column(t, "provider_job_id", type_=sa.String(64), existing_type=sa.String(255))
