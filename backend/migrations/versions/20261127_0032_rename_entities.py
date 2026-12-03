"""Понятные имена сущностей: шаблон, товар, заказ.

Только переименование таблиц, колонок, индексов, ограничений и последовательностей;
данные не меняются.

- template_drafts → templates (шаблон Студии);
- scenarios → products (готовый товар на витрине);
- sandbox_runs → template_runs, sandbox_photos → template_run_photos (генерация примера);
- generations → order_videos (генерация ролика покупателя);
- *.scenario_id → product_id, template_runs.draft_id → template_id;
- orders.template_title/template_slug → product_title/product_slug;
- orders/template_runs.template_snapshot → recipe_snapshot.

Revision ID: 0032
Revises: 0031
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

TABLES = [
    ("template_drafts", "templates"),
    ("scenarios", "products"),
    ("sandbox_runs", "template_runs"),
    ("sandbox_photos", "template_run_photos"),
    ("generations", "order_videos"),
]
COLUMNS = [
    ("orders", "scenario_id", "product_id"),
    ("orders", "template_title", "product_title"),
    ("orders", "template_slug", "product_slug"),
    ("orders", "template_snapshot", "recipe_snapshot"),
    ("template_runs", "scenario_id", "product_id"),
    ("template_runs", "draft_id", "template_id"),
    ("template_runs", "template_snapshot", "recipe_snapshot"),
]
INDEXES = [
    ("ix_orders_scenario_id", "ix_orders_product_id"),
    ("ix_sandbox_runs_draft_id", "ix_template_runs_template_id"),
    ("ix_sandbox_runs_scenario_id", "ix_template_runs_product_id"),
    ("ix_sandbox_runs_status", "ix_template_runs_status"),
    ("ix_sandbox_photos_photo_id", "ix_template_run_photos_photo_id"),
    ("ix_generations_ready_mail_status", "ix_order_videos_ready_mail_status"),
    ("ix_generations_status", "ix_order_videos_status"),
]
CONSTRAINTS = [
    ("templates", "template_drafts_pkey", "templates_pkey"),
    ("products", "scenarios_pkey", "products_pkey"),
    ("products", "scenarios_slug_key", "products_slug_key"),
    ("orders", "orders_scenario_id_fkey", "orders_product_id_fkey"),
    ("template_runs", "sandbox_runs_pkey", "template_runs_pkey"),
    ("template_runs", "sandbox_runs_created_by_fkey", "template_runs_created_by_fkey"),
    ("template_runs", "sandbox_runs_draft_id_fkey", "template_runs_template_id_fkey"),
    ("template_runs", "sandbox_runs_scenario_id_fkey", "template_runs_product_id_fkey"),
    ("template_run_photos", "sandbox_photos_pkey", "template_run_photos_pkey"),
    ("template_run_photos", "sandbox_photos_photo_id_fkey", "template_run_photos_photo_id_fkey"),
    ("template_run_photos", "sandbox_photos_run_id_fkey", "template_run_photos_run_id_fkey"),
    (
        "template_run_photos",
        "sandbox_photos_run_id_photo_id_key",
        "template_run_photos_run_id_photo_id_key",
    ),
    ("order_videos", "generations_pkey", "order_videos_pkey"),
    ("order_videos", "generations_order_id_fkey", "order_videos_order_id_fkey"),
    ("order_videos", "generations_order_id_key", "order_videos_order_id_key"),
]
SEQUENCES = [
    ("template_drafts_id_seq", "templates_id_seq"),
    ("scenarios_id_seq", "products_id_seq"),
]


def _apply(forward: bool) -> None:
    def pair(old: str, new: str) -> tuple[str, str]:
        return (old, new) if forward else (new, old)

    tables = TABLES if forward else [(n, o) for o, n in TABLES]
    for old, new in tables:
        op.rename_table(old, new)
    for table, old, new in COLUMNS:
        if not forward:
            table = dict((n, o) for o, n in TABLES).get(table, table)
        a, b = pair(old, new)
        op.alter_column(table, a, new_column_name=b)
    for old, new in INDEXES:
        a, b = pair(old, new)
        op.execute(f'ALTER INDEX "{a}" RENAME TO "{b}"')
    for table, old, new in CONSTRAINTS:
        if not forward:
            table = dict((n, o) for o, n in TABLES).get(table, table)
        a, b = pair(old, new)
        op.execute(f'ALTER TABLE "{table}" RENAME CONSTRAINT "{a}" TO "{b}"')
    for old, new in SEQUENCES:
        a, b = pair(old, new)
        op.execute(f'ALTER SEQUENCE "{a}" RENAME TO "{b}"')


def upgrade() -> None:
    _apply(True)


def downgrade() -> None:
    _apply(False)
