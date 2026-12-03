"""scenarios

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = 25000  # 250 ₽ в копейках

SEED = [
    (
        "rain",
        "Под дождём",
        "Night city street in the rain, the person holds an umbrella, bokeh city lights, "
        "they slowly turn to the camera and smile, cinematic, shallow depth of field",
    ),
    (
        "cabriolet",
        "Кабриолет",
        "The person drives a convertible along a seaside road at golden hour, hair moving in "
        "the wind, sun flares, smooth tracking shot, cinematic",
    ),
    (
        "film-90s",
        "Плёнка 90-х",
        "Home video camcorder footage from the 1990s, warm faded colors, soft film grain, the "
        "person smiles and fixes their hair, handheld camera",
    ),
    (
        "vhs",
        "Видеосалон",
        "VHS tape look, tracking lines and slight color bleed, date stamp in the corner, the "
        "person looks into the camera and nods, retro 90s",
    ),
    (
        "old-photo",
        "Старое фото оживает",
        "The photo comes to life naturally: the person blinks slowly, breathes and gives a "
        "gentle warm smile, subtle head movement, preserve the original look and colors",
    ),
    (
        "magazine",
        "Обложка журнала",
        "Glossy fashion magazine cover shoot, studio light, camera flashes, the person turns "
        "their head confidently toward the lens, editorial style",
    ),
    (
        "noir",
        "Кино-нуар",
        "Black and white film noir, light through window blinds, drifting smoke, the person "
        "slowly raises their eyes to the camera, 1940s cinema",
    ),
    (
        "museum",
        "Портрет в музее",
        "Classical oil painting in an ornate gold frame in a museum, the painted person comes "
        "alive, smiles and winks, brushstroke texture preserved",
    ),
]


def upgrade() -> None:
    table = op.create_table(
        "scenarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("price_kopecks", sa.Integer(), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("price_kopecks > 0", name="ck_scenarios_price_positive"),
        sa.CheckConstraint("duration_s > 0", name="ck_scenarios_duration_positive"),
    )
    op.bulk_insert(
        table,
        [
            {
                "slug": s,
                "title": t,
                "prompt": p,
                "price_kopecks": PRICE,
                "duration_s": 5,
                "sort_order": i + 1,
                "is_active": True,
            }
            for i, (s, t, p) in enumerate(SEED)
        ],
    )


def downgrade() -> None:
    op.drop_table("scenarios")
