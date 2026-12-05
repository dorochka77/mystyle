"""Необязательное поле пожеланий в заказе разбора.

Revision ID: 0043
Revises: 0042
"""

import copy

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

WISH = {
    "type": "text",
    "key": "wish",
    "label": "Хотите что-то конкретное?",
    "required": False,
    "help_text": "Учтём в одном-двух образах. Можно не заполнять.",
    "placeholder": "Например: каскад, блонд",
    "multiline": False,
    "min_len": 0,
    "max_len": 200,
    "default": "",
}

PROMPT = "{wish}"

products = sa.table(
    "products",
    sa.column("id", sa.Integer()),
    sa.column("slug", sa.Text()),
    sa.column("prompt", sa.Text()),
    sa.column("fields", sa.JSON()),
)


def upgrade() -> None:
    conn = op.get_bind()
    for row in conn.execute(sa.select(products).where(products.c.slug == "razbor")):
        fields = list(row.fields or []) if isinstance(row.fields, list) else []
        if not any(isinstance(f, dict) and f.get("key") == "wish" for f in fields):
            fields = [*fields, copy.deepcopy(WISH)]
        prompt = row.prompt or ""
        if "{wish}" not in prompt:
            prompt = PROMPT if not prompt.strip() else f"{prompt} {{wish}}"
        conn.execute(
            products.update()
            .where(products.c.id == row.id)
            .values(prompt=prompt, fields=fields)
        )


def downgrade() -> None:
    conn = op.get_bind()
    for row in conn.execute(sa.select(products).where(products.c.slug == "razbor")):
        fields = [
            f
            for f in (row.fields or [])
            if not (isinstance(f, dict) and f.get("key") == "wish")
        ]
        prompt = row.prompt or ""
        if prompt.strip() == PROMPT:
            prompt = ""
        elif "{wish}" in prompt:
            prompt = prompt.replace(" {wish}", "").replace("{wish}", "").strip()
        conn.execute(
            products.update()
            .where(products.c.id == row.id)
            .values(prompt=prompt, fields=fields)
        )
