"""Convert prototype-specific fields into generic template variables.

Revision ID: 0023
Revises: 0022

Changed templates become drafts: a founder must review their form/prompt/example before publication.
Existing orders and their purchased snapshots are never rewritten.
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_SIGNS = [
    ("Козерог", "горный козёл с сияющими рогами"),
    ("Водолей", "фигура, льющая звёздную воду"),
    ("Рыбы", "две светящиеся рыбы"),
    ("Овен", "баран с золотыми рогами"),
    ("Телец", "могучий бык"),
    ("Близнецы", "две зеркальные фигуры"),
    ("Рак", "рак из лунного света"),
    ("Лев", "лев с огненной гривой"),
    ("Дева", "дева со звёздным колосом"),
    ("Весы", "сияющие весы"),
    ("Скорпион", "скорпион из звёздной пыли"),
    ("Стрелец", "лучник с огненной стрелой"),
]


def convert(raw: list[dict[str, object]], prompt: str) -> tuple[list[dict[str, object]], str]:
    """Self-contained historic conversion; deliberately imports no application code."""
    fields: list[dict[str, object]] = []
    replacements: dict[str, str] = {}
    used: set[str] = set()
    had_zodiac = any(field.get("type") == "zodiac" for field in raw)

    def reserve(raw_key: str) -> str:
        base = re.sub(r"[^A-Za-zА-Яа-яЁё0-9_]", "_", raw_key)[:45] or "field"
        if base[0].isdigit():
            base = "_" + base
        key = base
        counter = 2
        while key in used:
            key = f"{base}_{counter}"
            counter += 1
        used.add(key)
        return key

    for original in raw:
        if original.get("type") == "zodiac":
            key = reserve("sign")
            fields.append(
                {
                    "type": "choice",
                    "key": key,
                    "label": "Знак зодиака",
                    "required": True,
                    "help_text": "",
                    "options": [
                        {"label": name, "value": f"{name} — {image}"} for name, image in _SIGNS
                    ],
                }
            )
            replacements["ЗНАК"] = key
            replacements["ОБРАЗ ЗНАКА"] = key
            continue
        field = dict(original)
        old_key = str(field.get("key", "field"))
        field["key"] = reserve(old_key)
        field["required"] = True
        field["help_text"] = ""
        replacements[old_key] = str(field["key"])
        if field.get("type") == "text":
            default = str(field.get("default", ""))
            if had_zodiac and not default.strip():
                default = "С днём рождения!"
            maximum = max(int(str(field.get("max_len", 100))), len(default))
            field.update(
                default=default, min_len=0, max_len=maximum, multiline=maximum > 200, placeholder=""
            )
        fields.append(field)
    return fields, re.sub(
        r"\{([^{}]*)\}", lambda match: "{" + replacements.get(match[1], match[1]) + "}", prompt
    )


def upgrade() -> None:
    scenarios = sa.table(
        "scenarios",
        sa.column("id", sa.Integer()),
        sa.column("fields", sa.JSON()),
        sa.column("prompt", sa.Text()),
        sa.column("revision", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
    )
    connection = op.get_bind()
    for scenario in connection.execute(sa.select(scenarios)).mappings().all():
        if not scenario["fields"]:
            continue
        fields, prompt = convert(scenario["fields"], scenario["prompt"])
        connection.execute(
            scenarios.update()
            .where(scenarios.c.id == scenario["id"])
            .values(
                fields=fields, prompt=prompt, revision=scenario["revision"] + 1, is_active=False
            )
        )


def downgrade() -> None:
    # Generic dates and edited variables have no lossless legacy representation.
    # Downgrading code requires an approved database-backup restore, not guessed content.
    op.execute("UPDATE scenarios SET is_active = false WHERE fields IS NOT NULL")
