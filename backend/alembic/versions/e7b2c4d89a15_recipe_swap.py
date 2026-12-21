"""Recipe swap table for cook-confirmed ingredient substitutions (RC6)

Creates `recipe_swap` with FKs to `recipe_ingredient.id` and `product_master.id`
(both ON DELETE CASCADE), positive `ratio` (default 1), `confirmed_at`, unique
constraint on `(recipe_ingredient_id, product_master_id)`, and lookup indexes.

Revision ID: e7b2c4d89a15
Revises: d4f8a2c91e63
Create Date: 2026-12-21 23:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e7b2c4d89a15"
down_revision: str | Sequence[str] | None = "d4f8a2c91e63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create recipe_swap table."""
    op.create_table(
        "recipe_swap",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "recipe_ingredient_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("product_master_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "ratio",
            sa.Numeric(precision=10, scale=4),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ratio > 0", name="ck_recipe_swap_ratio_positive"),
        sa.ForeignKeyConstraint(
            ["product_master_id"], ["product_master.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["recipe_ingredient_id"], ["recipe_ingredient.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "recipe_ingredient_id",
            "product_master_id",
            name="uq_recipe_swap_ingredient_product",
        ),
    )
    op.create_index(op.f("ix_recipe_swap_id"), "recipe_swap", ["id"], unique=False)
    op.create_index(
        op.f("ix_recipe_swap_recipe_ingredient_id"),
        "recipe_swap",
        ["recipe_ingredient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recipe_swap_product_master_id"),
        "recipe_swap",
        ["product_master_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop recipe_swap table."""
    op.drop_index(op.f("ix_recipe_swap_product_master_id"), table_name="recipe_swap")
    op.drop_index(op.f("ix_recipe_swap_recipe_ingredient_id"), table_name="recipe_swap")
    op.drop_index(op.f("ix_recipe_swap_id"), table_name="recipe_swap")
    op.drop_table("recipe_swap")
