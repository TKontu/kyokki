"""Cooking session table for recipe cook history and undo tracking (RC4)

Creates `cooking_session` with nullable FK to `recipe.id` (ON DELETE SET NULL),
`servings`, `batch_id`, `deductions` (JSONB), `swaps` (JSONB), and `cooked_at`.

Revision ID: d4f8a2c91e63
Revises: c1a9f3e82b47
Create Date: 2026-12-21 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4f8a2c91e63"
down_revision: str | Sequence[str] | None = "c1a9f3e82b47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create cooking_session table."""
    op.create_table(
        "cooking_session",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("servings", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "deductions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "swaps",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("cooked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("servings > 0", name="ck_cooking_session_servings_positive"),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_cooking_session_id"), "cooking_session", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_cooking_session_recipe_id"),
        "cooking_session",
        ["recipe_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cooking_session_batch_id"),
        "cooking_session",
        ["batch_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cooking_session_cooked_at"),
        "cooking_session",
        ["cooked_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop cooking_session table."""
    op.drop_index(op.f("ix_cooking_session_cooked_at"), table_name="cooking_session")
    op.drop_index(op.f("ix_cooking_session_batch_id"), table_name="cooking_session")
    op.drop_index(op.f("ix_cooking_session_recipe_id"), table_name="cooking_session")
    op.drop_index(op.f("ix_cooking_session_id"), table_name="cooking_session")
    op.drop_table("cooking_session")
