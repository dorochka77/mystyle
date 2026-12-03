"""Товар «Разбор лица и стиля»: одно фото, 199 ₽.

Видео-рецепт у товара формальный, он не запускается: разбор отмечен в снимке примера.

Revision ID: 0039
Revises: 0038
"""

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

SLUG = "razbor"


def upgrade() -> None:
    products = sa.table(
        "products",
        sa.column("slug", sa.String),
        sa.column("title", sa.String),
        sa.column("prompt", sa.Text),
        sa.column("sort_order", sa.Integer),
        sa.column("is_active", sa.Boolean),
        sa.column("generation_config", sa.JSON),
        sa.column("description", sa.String),
        sa.column("duration_s", sa.Integer),
        sa.column("price_kopecks", sa.Integer),
        sa.column("example_video_s3_key", sa.String),
        sa.column("poster_s3_key", sa.String),
        sa.column("example_snapshot", sa.JSON),
        sa.column("fields", sa.JSON),
    )
    bind = op.get_bind()
    exists = bind.execute(sa.text("SELECT 1 FROM products WHERE slug = :s"), {"s": SLUG}).first()
    if exists:
        return
    op.bulk_insert(
        products,
        [
            {
                "slug": SLUG,
                "title": "Разбор лица и стиля",
                "prompt": "",
                "sort_order": 0,
                "is_active": True,
                "generation_config": {"kind": "video", "model": "razbor/none"},
                "description": "Форма лица, цветотип, стрижки и оттенки на вашем лице, одежда",
                "duration_s": 0,
                "price_kopecks": 19900,
                "example_video_s3_key": "products/razbor/example.jpg",
                "poster_s3_key": "products/razbor/poster.jpg",
                "example_snapshot": {"razbor": {"version": 1}},
                "fields": [{"type": "photo", "key": "photo", "label": "Ваше фото", "count": 1}],
            }
        ],
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM products WHERE slug = 'razbor'"))
