"""Foundation: custom targets, extra nutrients, custom foods, session ownership

Revision ID: b7e4f1c2d9a0
Revises: a90d4c73f301
Create Date: 2026-12-15

All columns are nullable with no default, so this is a metadata-only change
on Postgres. Each column is added only if missing, because the app's startup
`create_all` may already have created a fresh table with it.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7e4f1c2d9a0"
down_revision: Union[str, Sequence[str], None] = "a90d4c73f301"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (table, column, type, referenced "table.column" or None)
NEW_COLUMNS = [
    ("profiles", "custom_targets", sa.JSON(), None),
    ("food_items", "fiber_per_100g", sa.Float(), None),
    ("food_items", "sugar_per_100g", sa.Float(), None),
    ("food_items", "sodium_mg_per_100g", sa.Float(), None),
    ("food_items", "created_by_user_id", sa.Integer(), "users.id"),
    ("workout_sessions", "user_id", sa.Integer(), "users.id"),
    ("workout_sessions", "template_session_index", sa.Integer(), None),
]

NAMING = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}

NEW_INDEXES = [
    ("ix_food_items_created_by_user_id", "food_items", ["created_by_user_id"]),
    ("ix_workout_sessions_user_id", "workout_sessions", ["user_id"]),
]


def _existing_columns(table: str) -> set:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _existing_indexes(table: str) -> set:
    return {i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    # SQLite (local dev only) can't add a column with a constraint in place, and doesn't
    # enforce foreign keys by default anyway, so the FK is only created on other databases.
    sqlite = op.get_bind().dialect.name == "sqlite"
    for table, name, type_, fk in NEW_COLUMNS:
        if name not in _existing_columns(table):
            args = [sa.ForeignKey(fk)] if fk and not sqlite else []
            op.add_column(table, sa.Column(name, type_, *args, nullable=True))
    for name, table, cols in NEW_INDEXES:
        if name not in _existing_indexes(table):
            op.create_index(name, table, cols)

    # Backfill session ownership from the plan for sessions logged before this change.
    op.execute(
        """
        UPDATE workout_sessions
        SET user_id = (SELECT workout_plans.user_id FROM workout_plans WHERE workout_plans.id = workout_sessions.plan_id)
        WHERE user_id IS NULL AND plan_id IS NOT NULL
        """
    )


def downgrade() -> None:
    for name, table, _ in NEW_INDEXES:
        if name in _existing_indexes(table):
            op.drop_index(name, table_name=table)
    for table, name, _, _ in reversed(NEW_COLUMNS):
        if name in _existing_columns(table):
            # batch mode so SQLite (which can't drop columns with constraints in place) works too
            with op.batch_alter_table(table, naming_convention=NAMING) as batch:
                batch.drop_column(name)
