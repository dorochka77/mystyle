"""Generic typed photos and ordered purchase/admin source bindings.

Revision ID: 0027
Revises: 0026
"""

import hashlib
import json

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("orders", "photo_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("orders", sa.Column("media_fingerprint", sa.String(64), nullable=True))
    op.create_index("ix_orders_media_fingerprint", "orders", ["media_fingerprint"])
    op.alter_column("sandbox_runs", "frame_s3_key", existing_type=sa.String(200), nullable=True)
    for name, owner, parent in [
        ("order_photos", "order_id", "orders"),
        ("sandbox_photos", "run_id", "sandbox_runs"),
    ]:
        op.create_table(
            name,
            sa.Column(
                owner,
                sa.Uuid(),
                sa.ForeignKey(f"{parent}.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("position", sa.Integer(), primary_key=True),
            sa.Column("field_key", sa.String(50), nullable=False),
            sa.Column(
                "photo_id",
                sa.Uuid(),
                sa.ForeignKey("photos.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.UniqueConstraint(owner, "photo_id"),
        )
        op.create_index(f"ix_{name}_photo_id", name, ["photo_id"])
    op.execute(
        "INSERT INTO order_photos (order_id, position, field_key, photo_id) "
        "SELECT id, 0, 'photo', photo_id FROM orders WHERE photo_id IS NOT NULL"
    )
    connection = op.get_bind()
    orders = sa.table(
        "orders",
        sa.column("id", sa.Uuid()),
        sa.column("photo_id", sa.Uuid()),
        sa.column("media_fingerprint", sa.String()),
    )
    for row in connection.execute(sa.select(orders.c.id, orders.c.photo_id)):
        pairs = [("photo", str(row.photo_id))] if row.photo_id else []
        digest = hashlib.sha256(json.dumps(pairs, separators=(",", ":")).encode()).hexdigest()
        connection.execute(
            orders.update().where(orders.c.id == row.id).values(media_fingerprint=digest)
        )
    # Migrate the implicit source into an explicit editable field, never rewrite bought snapshots.
    templates = sa.table(
        "scenarios",
        sa.column("id", sa.Integer()),
        sa.column("fields", sa.JSON()),
        sa.column("revision", sa.Integer()),
        sa.column("generation_config", sa.JSON()),
        sa.column("is_active", sa.Boolean()),
    )
    for row in connection.execute(sa.select(templates)):
        definitions = list(row.fields or [])
        if not any(f.get("type") == "photo" for f in definitions) and len(definitions) < 20:
            used = {f.get("key") for f in definitions}
            key = "photo"
            while key in used:
                key = "_" + key
            definitions.insert(
                0,
                {
                    "type": "photo",
                    "key": key,
                    "label": "Фото",
                    "required": True,
                    "help_text": "",
                    "count": 1,
                },
            )
        config = dict(row.generation_config or {})
        if config:
            config["image_mode"] = "first_frame"
        connection.execute(
            templates.update()
            .where(templates.c.id == row.id)
            .values(
                fields=definitions,
                generation_config=config or None,
                revision=row.revision + 1,
                is_active=False,
            )
        )


def downgrade() -> None:
    connection = op.get_bind()
    # An old binary cannot execute text-only or multi-photo purchases. Refuse a lossy rollback.
    count = connection.scalar(
        sa.text(
            "SELECT count(*) FROM orders o WHERE o.photo_id IS NULL OR "
            "(SELECT count(*) FROM order_photos p WHERE p.order_id=o.id) <> 1"
        )
    )
    if count:
        raise RuntimeError("Cannot downgrade ordered media with non-single-photo purchases")
    modern_admin = connection.scalar(
        sa.text(
            "SELECT count(*) FROM sandbox_runs r WHERE r.frame_s3_key IS NULL OR "
            "EXISTS (SELECT 1 FROM sandbox_photos p WHERE p.run_id=r.id)"
        )
    )
    if modern_admin:
        raise RuntimeError("Cannot downgrade ordered media with modern administrative runs")
    for name in ("sandbox_photos", "order_photos"):
        op.drop_index(f"ix_{name}_photo_id", table_name=name)
        op.drop_table(name)
    op.drop_index("ix_orders_media_fingerprint", table_name="orders")
    op.drop_column("orders", "media_fingerprint")
    op.alter_column("orders", "photo_id", existing_type=sa.Uuid(), nullable=False)
    # Keep legacy nullable sandbox source keys: text-only admin history is not destroyed.
