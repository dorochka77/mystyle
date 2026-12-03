"""Категория «Разбор» для товара разбора: без категории витрина его не показывает.

Revision ID: 0040
Revises: 0039
"""

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    cat = bind.execute(sa.text("SELECT id FROM categories WHERE slug = 'razbor'")).scalar()
    if cat is None:
        bind.execute(
            sa.text(
                "INSERT INTO categories (name, slug, kind, sort_order) "
                "VALUES ('Разбор', 'razbor', 'video', 0)"
            )
        )
        cat = bind.execute(sa.text("SELECT id FROM categories WHERE slug = 'razbor'")).scalar()
    bind.execute(
        sa.text(
            "UPDATE products SET category_id = :c WHERE slug = 'razbor' AND category_id IS NULL"
        ),
        {"c": cat},
    )


def downgrade() -> None:
    op.execute(sa.text("UPDATE products SET category_id = NULL WHERE slug = 'razbor'"))
    op.execute(sa.text("DELETE FROM categories WHERE slug = 'razbor'"))
