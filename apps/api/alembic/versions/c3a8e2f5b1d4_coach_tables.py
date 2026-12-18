"""Coach: conversation threads, messages and memories

Revision ID: c3a8e2f5b1d4
Revises: b7e4f1c2d9a0
Create Date: 2026-12-16

New tables only. Each is created only if missing, because the app's startup
`create_all` may already have created it.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3a8e2f5b1d4"
down_revision: Union[str, Sequence[str], None] = "b7e4f1c2d9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _exists(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _exists("coach_threads"):
        op.create_table(
            "coach_threads",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_coach_threads_id", "coach_threads", ["id"])
        op.create_index("ix_coach_threads_user_id", "coach_threads", ["user_id"])
    if not _exists("coach_messages"):
        op.create_table(
            "coach_messages",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("thread_id", sa.Integer(), sa.ForeignKey("coach_threads.id"), nullable=False),
            sa.Column("role", sa.String(), nullable=False),
            sa.Column("content", sa.JSON(), nullable=False),
            sa.Column("display_text", sa.String(), nullable=True),
            sa.Column("actions", sa.JSON(), nullable=True),
            sa.Column("has_image", sa.Boolean(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_coach_messages_id", "coach_messages", ["id"])
        op.create_index("ix_coach_messages_thread_id", "coach_messages", ["thread_id"])
    if not _exists("coach_memories"):
        op.create_table(
            "coach_memories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("note", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_coach_memories_id", "coach_memories", ["id"])
        op.create_index("ix_coach_memories_user_id", "coach_memories", ["user_id"])


def downgrade() -> None:
    for table in ("coach_messages", "coach_threads", "coach_memories"):
        if _exists(table):
            op.drop_table(table)
