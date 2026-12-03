"""Студия: черновики отдельно, готовые шаблоны запечатаны, заказы не зависят от шаблона.

Все прежние шаблоны становятся черновиками без видео (решение владельца): строки
`scenarios` переносятся в `template_drafts` с теми же id и удаляются. Заказы сохраняют
название и адрес шаблона в своих колонках, ссылка на шаблон обнуляется. Файлы старых
обложек и примеров в хранилище не удаляются.

Revision ID: 0031
Revises: 0030
"""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "template_drafts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False),
        sa.Column("price_kopecks", sa.Integer()),
        sa.Column("generation_config", sa.JSON()),
        sa.Column("fields", sa.JSON()),
        sa.Column("sample_inputs", sa.JSON()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.execute(
        "INSERT INTO template_drafts "
        "(id, slug, title, description, prompt, duration_s, price_kopecks, generation_config, "
        "fields, created_at, updated_at) "
        "SELECT id, slug, title, description, prompt, duration_s, price_kopecks, "
        "generation_config, fields, "
        "created_at, now() FROM scenarios"
    )
    op.execute(
        "SELECT setval(pg_get_serial_sequence('template_drafts', 'id'), "
        "COALESCE((SELECT MAX(id) FROM template_drafts), 1), "
        "(SELECT MAX(id) FROM template_drafts) IS NOT NULL)"
    )

    op.add_column(
        "sandbox_runs",
        sa.Column(
            "draft_id",
            sa.Integer(),
            sa.ForeignKey("template_drafts.id", ondelete="SET NULL"),
        ),
    )
    op.create_index("ix_sandbox_runs_draft_id", "sandbox_runs", ["draft_id"])
    op.execute("UPDATE sandbox_runs SET draft_id = scenario_id, scenario_id = NULL")

    op.add_column("orders", sa.Column("template_title", sa.String(120)))
    op.add_column("orders", sa.Column("template_slug", sa.String(64)))
    op.execute(
        "UPDATE orders SET "
        "template_title = COALESCE(template_snapshot->>'title', "
        "(SELECT title FROM scenarios WHERE scenarios.id = orders.scenario_id)), "
        "template_slug = COALESCE(template_snapshot->>'slug', "
        "(SELECT slug FROM scenarios WHERE scenarios.id = orders.scenario_id)), "
        "prompt = COALESCE(prompt, "
        "(SELECT prompt FROM scenarios WHERE scenarios.id = orders.scenario_id))"
    )
    op.alter_column("orders", "template_title", nullable=False)
    op.alter_column("orders", "template_slug", nullable=False)
    op.execute("UPDATE orders SET prompt = '' WHERE prompt IS NULL")
    op.alter_column("orders", "prompt", nullable=False)
    op.drop_constraint("orders_scenario_id_fkey", "orders", type_="foreignkey")
    op.alter_column("orders", "scenario_id", nullable=True)
    op.create_foreign_key(
        "orders_scenario_id_fkey",
        "orders",
        "scenarios",
        ["scenario_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_orders_scenario_id", "orders", ["scenario_id"])
    op.execute("UPDATE orders SET scenario_id = NULL")

    op.execute("DELETE FROM scenarios")
    for column in ("revision", "cover_s3_key", "example_recipe_digest", "archived_at"):
        op.drop_column("scenarios", column)
    op.add_column("scenarios", sa.Column("poster_s3_key", sa.String(200), nullable=False))
    op.add_column("scenarios", sa.Column("example_snapshot", sa.JSON(), nullable=False))
    op.alter_column("scenarios", "example_video_s3_key", nullable=False)
    op.alter_column("scenarios", "generation_config", nullable=False)
    op.alter_column("scenarios", "price_kopecks", nullable=False)


def downgrade() -> None:
    # Готовые шаблоны и черновики снова становятся строками scenarios; у заказов без
    # шаблона ссылка восстанавливается по адресу (при нужде — неактивной заглушкой).
    op.alter_column("scenarios", "price_kopecks", nullable=True)
    op.alter_column("scenarios", "generation_config", nullable=True)
    op.alter_column("scenarios", "example_video_s3_key", nullable=True)
    op.alter_column("orders", "prompt", nullable=True)
    op.drop_column("scenarios", "example_snapshot")
    op.drop_column("scenarios", "poster_s3_key")
    op.add_column("scenarios", sa.Column("archived_at", sa.DateTime(timezone=True)))
    op.add_column("scenarios", sa.Column("example_recipe_digest", sa.String(64)))
    op.add_column("scenarios", sa.Column("cover_s3_key", sa.String(200)))
    op.add_column(
        "scenarios", sa.Column("revision", sa.Integer(), nullable=False, server_default="1")
    )
    op.execute(
        "INSERT INTO scenarios (slug, title, prompt, sort_order, is_active, generation_config, "
        "description, duration_s, price_kopecks, fields, created_at) "
        "SELECT d.slug, d.title, d.prompt, 0, false, d.generation_config, d.description, "
        "d.duration_s, d.price_kopecks, d.fields, d.created_at FROM template_drafts d "
        "WHERE d.slug <> '' AND NOT EXISTS (SELECT 1 FROM scenarios s WHERE s.slug = d.slug)"
    )
    op.execute(
        "INSERT INTO scenarios (slug, title, prompt, sort_order, is_active, description, "
        "duration_s, created_at) "
        "SELECT DISTINCT ON (o.template_slug) o.template_slug, o.template_title, "
        "COALESCE(o.prompt, ''), 0, false, '', o.duration_s, now() FROM orders o "
        "WHERE o.scenario_id IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM scenarios s WHERE s.slug = o.template_slug)"
    )
    op.execute(
        "UPDATE orders SET scenario_id = (SELECT id FROM scenarios s "
        "WHERE s.slug = orders.template_slug) WHERE scenario_id IS NULL"
    )
    op.drop_index("ix_orders_scenario_id", table_name="orders")
    op.drop_constraint("orders_scenario_id_fkey", "orders", type_="foreignkey")
    op.alter_column("orders", "scenario_id", nullable=False)
    op.create_foreign_key("orders_scenario_id_fkey", "orders", "scenarios", ["scenario_id"], ["id"])
    op.drop_column("orders", "template_slug")
    op.drop_column("orders", "template_title")
    op.drop_index("ix_sandbox_runs_draft_id", table_name="sandbox_runs")
    op.drop_column("sandbox_runs", "draft_id")
    op.drop_table("template_drafts")
