"""Food source columns; row-level security on app tables

Revision ID: d5f1a7c3e9b2
Revises: c3a8e2f5b1d4
Create Date: 2026-12-17

- food_items.source / external_id record foods fetched from USDA FoodData Central.
- On Postgres, row-level security is switched on for every app table. The app
  connects as the tables' owner, which RLS doesn't restrict, so the app is
  unaffected; but hosted Postgres (Supabase) no longer exposes these tables,
  including password hashes, through its public data API. No policies are
  added, so that API sees no rows at all.

Both parts are idempotent.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d5f1a7c3e9b2"
down_revision: Union[str, Sequence[str], None] = "c3a8e2f5b1d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APP_TABLES = (
    "users", "profiles", "body_metrics", "workout_templates", "workout_plans", "workout_sessions",
    "exercises", "workout_logs", "food_items", "food_logs", "weekly_summaries",
    "coach_threads", "coach_messages", "coach_memories", "alembic_version",
)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("food_items")}
    if "source" not in columns:
        op.add_column("food_items", sa.Column("source", sa.String(), nullable=True))
    if "external_id" not in columns:
        op.add_column("food_items", sa.Column("external_id", sa.String(), nullable=True))
    if "ix_food_items_external_id" not in {i["name"] for i in inspector.get_indexes("food_items")}:
        op.create_index("ix_food_items_external_id", "food_items", ["external_id"])

    if op.get_bind().dialect.name == "postgresql":
        existing = set(inspector.get_table_names())
        for table in APP_TABLES:
            if table in existing:
                op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        existing = set(sa.inspect(op.get_bind()).get_table_names())
        for table in APP_TABLES:
            if table in existing:
                op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
    op.drop_index("ix_food_items_external_id", table_name="food_items")
    with op.batch_alter_table("food_items") as batch:
        batch.drop_column("external_id")
        batch.drop_column("source")
