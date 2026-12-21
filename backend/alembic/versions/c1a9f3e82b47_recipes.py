"""Native recipes and shared ingredients tables (RC1)

Creates the six recipe tables: `recipe`, `recipe_section`, `recipe_step`,
`ingredient`, `ingredient_name`, and `recipe_ingredient`.

Revision ID: c1a9f3e82b47
Revises: b7d4e2a91c58
Create Date: 2026-12-21 21:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c1a9f3e82b47"
down_revision: str | Sequence[str] | None = "b7d4e2a91c58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create recipe, section, step, ingredient, ingredient_name, and recipe_ingredient tables."""
    op.create_table(
        "recipe",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "servings",
            sa.Numeric(precision=10, scale=2),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column("total_time_minutes", sa.Integer(), nullable=True),
        sa.Column("active_time_minutes", sa.Integer(), nullable=True),
        sa.Column("difficulty", sa.String(), nullable=True),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "source",
            sa.String(),
            server_default=sa.text("'manual'"),
            nullable=False,
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_id", sa.String(), nullable=True),
        sa.Column("source_hash", sa.String(), nullable=True),
        sa.Column(
            "language",
            sa.String(),
            server_default=sa.text("'en'"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("servings > 0", name="ck_recipe_servings_positive"),
        sa.CheckConstraint("source IN ('manual', 'import')", name="ck_recipe_source"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_recipe_id"), "recipe", ["id"], unique=False)
    op.create_index(op.f("ix_recipe_name"), "recipe", ["name"], unique=False)

    op.create_table(
        "recipe_section",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_recipe_section_id"), "recipe_section", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_recipe_section_recipe_id"),
        "recipe_section",
        ["recipe_id"],
        unique=False,
    )

    op.create_table(
        "recipe_step",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("timer_min_seconds", sa.Integer(), nullable=True),
        sa.Column("timer_max_seconds", sa.Integer(), nullable=True),
        sa.Column("completion_criterion", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["section_id"], ["recipe_section.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_recipe_step_id"), "recipe_step", ["id"], unique=False)
    op.create_index(
        op.f("ix_recipe_step_recipe_id"), "recipe_step", ["recipe_id"], unique=False
    )
    op.create_index(
        op.f("ix_recipe_step_section_id"), "recipe_step", ["section_id"], unique=False
    )

    op.create_table(
        "ingredient",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "source",
            sa.String(),
            server_default=sa.text("'manual'"),
            nullable=False,
        ),
        sa.Column("source_key", sa.String(), nullable=True),
        sa.Column("preferred_name", sa.String(), nullable=False),
        sa.Column("product_master_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("link_source", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "link_source IS NULL OR link_source IN ('exact_key', 'cook')",
            name="ck_ingredient_link_source",
        ),
        sa.ForeignKeyConstraint(
            ["product_master_id"], ["product_master.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ingredient_id"), "ingredient", ["id"], unique=False)
    op.create_index(
        op.f("ix_ingredient_product_master_id"),
        "ingredient",
        ["product_master_id"],
        unique=False,
    )
    op.create_index(
        "uq_ingredient_source_key",
        "ingredient",
        ["source", "source_key"],
        unique=True,
        postgresql_where=sa.text("source_key IS NOT NULL"),
    )

    op.create_table(
        "ingredient_name",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column(
            "language",
            sa.String(),
            server_default=sa.text("'en'"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"], ["ingredient.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ingredient_name_id"), "ingredient_name", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_ingredient_name_ingredient_id"),
        "ingredient_name",
        ["ingredient_id"],
        unique=False,
    )

    op.create_table(
        "recipe_ingredient",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("step_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("unit", sa.String(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "optional",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("product_master_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("link_source", sa.String(), nullable=True),
        sa.Column("sub_recipe_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint(
            "link_source IS NULL OR link_source IN ('exact_key', 'cook')",
            name="ck_recipe_ingredient_link_source",
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"], ["ingredient.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["product_master_id"], ["product_master.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["section_id"], ["recipe_section.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["step_id"], ["recipe_step.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["sub_recipe_id"], ["recipe.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_recipe_ingredient_id"), "recipe_ingredient", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_recipe_ingredient_ingredient_id"),
        "recipe_ingredient",
        ["ingredient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recipe_ingredient_product_master_id"),
        "recipe_ingredient",
        ["product_master_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recipe_ingredient_recipe_id"),
        "recipe_ingredient",
        ["recipe_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recipe_ingredient_sub_recipe_id"),
        "recipe_ingredient",
        ["sub_recipe_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop all six recipe tables in reverse dependency order."""
    op.drop_index(
        op.f("ix_recipe_ingredient_sub_recipe_id"), table_name="recipe_ingredient"
    )
    op.drop_index(
        op.f("ix_recipe_ingredient_recipe_id"), table_name="recipe_ingredient"
    )
    op.drop_index(
        op.f("ix_recipe_ingredient_product_master_id"), table_name="recipe_ingredient"
    )
    op.drop_index(
        op.f("ix_recipe_ingredient_ingredient_id"), table_name="recipe_ingredient"
    )
    op.drop_index(op.f("ix_recipe_ingredient_id"), table_name="recipe_ingredient")
    op.drop_table("recipe_ingredient")

    op.drop_index(
        op.f("ix_ingredient_name_ingredient_id"), table_name="ingredient_name"
    )
    op.drop_index(op.f("ix_ingredient_name_id"), table_name="ingredient_name")
    op.drop_table("ingredient_name")

    op.drop_index("uq_ingredient_source_key", table_name="ingredient")
    op.drop_index(op.f("ix_ingredient_product_master_id"), table_name="ingredient")
    op.drop_index(op.f("ix_ingredient_id"), table_name="ingredient")
    op.drop_table("ingredient")

    op.drop_index(op.f("ix_recipe_step_section_id"), table_name="recipe_step")
    op.drop_index(op.f("ix_recipe_step_recipe_id"), table_name="recipe_step")
    op.drop_index(op.f("ix_recipe_step_id"), table_name="recipe_step")
    op.drop_table("recipe_step")

    op.drop_index(op.f("ix_recipe_section_recipe_id"), table_name="recipe_section")
    op.drop_index(op.f("ix_recipe_section_id"), table_name="recipe_section")
    op.drop_table("recipe_section")

    op.drop_index(op.f("ix_recipe_name"), table_name="recipe")
    op.drop_index(op.f("ix_recipe_id"), table_name="recipe")
    op.drop_table("recipe")
