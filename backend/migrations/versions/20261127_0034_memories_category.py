"""Категория «Воспоминания» для текущих видео витрины.

Revision ID: 0034
Revises: 0033
"""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO categories (name, slug, sort_order)
        SELECT 'Воспоминания', 'memories', 1
        WHERE NOT EXISTS (SELECT 1 FROM categories WHERE slug = 'memories')
        """
    )
    op.execute(
        """
        UPDATE products
        SET category_id = (SELECT id FROM categories WHERE slug = 'memories')
        WHERE slug IN ('ozhivi-foto-semya', 'ozhivi-foto-babushka-v2')
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE products
        SET category_id = NULL
        WHERE slug IN ('ozhivi-foto-semya', 'ozhivi-foto-babushka-v2')
        """
    )
    op.execute(
        """
        DELETE FROM categories
        WHERE slug = 'memories'
          AND NOT EXISTS (
              SELECT 1 FROM products WHERE category_id = categories.id
          )
        """
    )
