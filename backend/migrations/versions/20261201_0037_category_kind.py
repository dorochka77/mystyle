"""Категории витрины разделены по виду: видео или фото.

Revision ID: 0037
Revises: 0036
"""

import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("categories", sa.Column("kind", sa.String(length=8), nullable=True))
    op.execute("UPDATE categories SET kind = 'video' WHERE kind IS NULL")
    op.execute(
        """
        UPDATE categories
        SET kind = 'photo'
        WHERE slug IN ('memories', 'novyy-god')
        """
    )
    op.execute(
        """
        INSERT INTO categories (name, slug, sort_order, kind)
        SELECT 'Портреты', 'portrety', 0, 'photo'
        WHERE EXISTS (
            SELECT 1
            FROM products
            JOIN categories ON categories.id = products.category_id
            WHERE categories.slug = 'trendy'
              AND products.generation_config->>'kind' = 'photo'
        )
          AND NOT EXISTS (SELECT 1 FROM categories WHERE slug = 'portrety')
        """
    )
    op.execute(
        """
        UPDATE products
        SET category_id = (SELECT id FROM categories WHERE slug = 'portrety')
        WHERE category_id = (SELECT id FROM categories WHERE slug = 'trendy')
          AND generation_config->>'kind' = 'photo'
        """
    )
    op.execute(
        """
        UPDATE products
        SET category_id = (SELECT id FROM categories WHERE slug = 'trendy')
        WHERE category_id IS NOT NULL
          AND COALESCE(generation_config->>'kind', 'video') <> 'photo'
        """
    )
    op.execute(
        """
        UPDATE categories
        SET kind = 'photo'
        WHERE slug = 'portrety'
        """
    )
    op.execute(
        """
        UPDATE categories
        SET kind = 'video', sort_order = 0
        WHERE slug = 'trendy'
        """
    )
    op.execute(
        """
        DELETE FROM categories
        WHERE slug <> 'trendy'
          AND NOT EXISTS (
              SELECT 1 FROM products WHERE category_id = categories.id
          )
        """
    )
    op.alter_column("categories", "kind", existing_type=sa.String(length=8), nullable=False)
    op.create_check_constraint(
        "ck_categories_kind",
        "categories",
        "kind IN ('video', 'photo')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_categories_kind", "categories", type_="check")
    op.drop_column("categories", "kind")
