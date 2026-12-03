"""Миграции с историческими данными проверяются в новой временной схеме PostgreSQL."""

import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import MetaData, create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

URL = os.getenv("VG_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="VG_INTEGRATION_DATABASE_URL not set")


def test_upgrade_preserves_purchases_links_and_flags_ambiguous_payments() -> None:
    assert URL is not None
    base = create_engine(URL)
    schema = "test_migrations_" + uuid.uuid4().hex
    with base.begin() as connection:
        connection.execute(CreateSchema(schema))
    scoped_url = make_url(URL).update_query_dict({"options": f"-csearch_path={schema}"})
    engine = create_engine(scoped_url)
    environment = os.environ | {"VG_DATABASE_URL": scoped_url.render_as_string(hide_password=False)}

    def alembic(*arguments: str) -> None:
        result = subprocess.run(  # noqa: S603 — только фиксированные команды Alembic этого теста
            [sys.executable, "-m", "alembic", *arguments],
            cwd=Path(__file__).parents[2],
            env=environment,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    try:
        alembic("upgrade", "0022")
        metadata = MetaData()
        metadata.reflect(engine)
        now = datetime.now(UTC)
        photo_id = uuid.uuid4()
        pending_id, paid_id = uuid.uuid4(), uuid.uuid4()
        token = "existing_gift_" + "x" * 24
        snapshot = {"title": "Купленное название", "revision": 7, "fields": [{"type": "zodiac"}]}
        with engine.begin() as connection:
            connection.execute(
                metadata.tables["scenarios"].insert(),
                {
                    "id": 1001,
                    "slug": "legacy",
                    "title": "Прежний шаблон",
                    "prompt": "{ЗНАК}: {ТЕКСТ}",
                    "sort_order": 0,
                    "is_active": True,
                    "revision": 7,
                    "description": "",
                    "duration_s": 10,
                    "price_kopecks": 25000,
                    "fields": [
                        {"type": "zodiac"},
                        {"type": "text", "key": "ТЕКСТ", "label": "Реплика"},
                    ],
                },
            )
            connection.execute(
                metadata.tables["photos"].insert(),
                {
                    "id": photo_id,
                    "draft_token_hash": "h",
                    "s3_key": "migration-photo",
                    "width": 720,
                    "height": 1280,
                    "size_bytes": 10,
                    "status": "checked",
                    "expires_at": now + timedelta(days=1),
                },
            )
            for order_id, status, old_token in [
                (pending_id, "awaiting_payment", token),
                (paid_id, "paid", None),
            ]:
                connection.execute(
                    metadata.tables["orders"].insert(),
                    {
                        "id": order_id,
                        "draft_token_hash": "h",
                        "photo_id": photo_id,
                        "scenario_id": 1001,
                        "duration_s": 10,
                        "amount_kopecks": 25000,
                        "currency": "RUB",
                        "status": status,
                        "prompt": "Уже собранный промпт",
                        "template_snapshot": snapshot,
                        "gift_token": old_token,
                        "paid_at": now if status == "paid" else None,
                    },
                )
            for number, status in [(1, "canceled"), (2, "pending")]:
                connection.execute(
                    metadata.tables["payment_attempts"].insert(),
                    {
                        "id": uuid.UUID(int=number),
                        "order_id": pending_id,
                        "provider": "fake",
                        "idempotence_key": f"migration-attempt-{number}",
                        "amount_kopecks": 25000,
                        "status": status,
                        "created_at": now,
                        "updated_at": now,
                    },
                )
        alembic("upgrade", "head")
        alembic("check")
        metadata = MetaData()
        metadata.reflect(engine)
        with engine.connect() as connection:
            # Старые товары становятся шаблонами Студии без видео; готовых товаров нет.
            assert connection.scalar(text("SELECT count(*) FROM products")) == 0
            template = (
                connection.execute(
                    select(metadata.tables["templates"]).where(
                        metadata.tables["templates"].c.id == 1001
                    )
                )
                .mappings()
                .one()
            )
            assert [field["type"] for field in template["fields"]] == ["photo", "choice", "text"]
            orders = {row.id: row for row in connection.execute(select(metadata.tables["orders"]))}
            assert orders[pending_id].status == "needs_review"
            assert orders[paid_id].status == "paid"
            assert orders[pending_id].share_token == token
            assert len(orders[paid_id].share_token) == 32
            assert orders[paid_id].share_token != token
            assert orders[paid_id].recipe_snapshot == snapshot
            assert orders[paid_id].prompt == "Уже собранный промпт"
            assert orders[paid_id].product_title == "Купленное название"
            assert orders[paid_id].product_id is None
            attachments = (
                connection.execute(select(metadata.tables["order_photos"])).mappings().all()
            )
            assert len(attachments) == 2
            assert {row["order_id"] for row in attachments} == {pending_id, paid_id}
            assert all(row["photo_id"] == photo_id and row["position"] == 0 for row in attachments)
            assert orders[paid_id].media_fingerprint == orders[pending_id].media_fingerprint
            assert list(
                connection.scalars(text("SELECT sequence FROM payment_attempts ORDER BY sequence"))
            ) == [1, 2]
        # A rollback cannot silently discard a text-only paid contract.
        modern_id = uuid.uuid4()
        with engine.begin() as connection:
            connection.execute(
                metadata.tables["orders"].insert(),
                {
                    "id": modern_id,
                    "share_token": uuid.uuid4().hex,
                    "draft_token_hash": "h",
                    "photo_id": None,
                    "product_id": None,
                    "product_title": "Купленное название",
                    "product_slug": "bought",
                    "prompt": "p",
                    "duration_s": 10,
                    "amount_kopecks": 25000,
                    "currency": "RUB",
                    "status": "paid",
                    "recipe_snapshot": {"media_version": 1},
                },
            )
        with pytest.raises(AssertionError, match="Cannot downgrade ordered media"):
            alembic("downgrade", "0026")
        with engine.begin() as connection:
            assert (
                connection.scalar(text("SELECT status FROM orders WHERE id=:id"), {"id": modern_id})
                == "paid"
            )
            connection.execute(
                metadata.tables["orders"]
                .delete()
                .where(metadata.tables["orders"].c.id == modern_id)
            )
        alembic("downgrade", "0022")
        alembic("upgrade", "head")
        alembic("check")
        with engine.connect() as connection:
            assert (
                connection.scalar(
                    text("SELECT share_token FROM orders WHERE id=:id"), {"id": pending_id}
                )
                == token
            )
        alembic("downgrade", "base")
        assert inspect(engine).get_table_names() == ["alembic_version"]
        alembic("upgrade", "head")
        alembic("check")
    finally:
        engine.dispose()
        with base.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        base.dispose()
