"""SQLAlchemy models for native recipes and shared ingredients (RC1)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base


class RecipeSource(StrEnum):
    """Where a recipe came from."""

    MANUAL = "manual"
    IMPORT = "import"


class LinkSource(StrEnum):
    """How an ingredient was linked to a generic product (CL8)."""

    EXACT_KEY = "exact_key"
    COOK = "cook"


# `Base` is `declarative_base()`, typed Any: the [misc] every model here carries.
class Recipe(Base):  # type: ignore[misc]
    """A recipe stored natively in Kyokki."""

    __tablename__ = "recipe"
    __table_args__ = (
        CheckConstraint("servings > 0", name="ck_recipe_servings_positive"),
        CheckConstraint("source IN ('manual', 'import')", name="ck_recipe_source"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    servings: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("1"),
        server_default=text("1"),
    )
    total_time_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active_time_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difficulty: Mapped[str | None] = mapped_column(String, nullable=True)
    tags: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    source: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default=RecipeSource.MANUAL.value,
        server_default=text("'manual'"),
    )
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_id: Mapped[str | None] = mapped_column(String, nullable=True)
    source_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    language: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="en",
        server_default=text("'en'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    sections: Mapped[list["RecipeSection"]] = relationship(
        "RecipeSection",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeSection.order",
    )
    steps: Mapped[list["RecipeStep"]] = relationship(
        "RecipeStep",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeStep.order",
    )
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        "RecipeIngredient",
        foreign_keys="RecipeIngredient.recipe_id",
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeIngredient.order",
    )


class RecipeSection(Base):  # type: ignore[misc]
    """Optional grouping of steps and ingredients within a recipe (e.g. 'Sauce')."""

    __tablename__ = "recipe_section"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)

    recipe: Mapped["Recipe"] = relationship("Recipe", back_populates="sections")


class RecipeStep(Base):  # type: ignore[misc]
    """A single ordered cooking instruction with optional timer range and completion criterion."""

    __tablename__ = "recipe_step"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe_section.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    timer_min_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timer_max_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_criterion: Mapped[str | None] = mapped_column(Text, nullable=True)

    recipe: Mapped["Recipe"] = relationship("Recipe", back_populates="steps")
    section: Mapped["RecipeSection | None"] = relationship(
        "RecipeSection", foreign_keys=[section_id]
    )


class Ingredient(Base):  # type: ignore[misc]
    """Shared ingredient identity across recipes (e.g. HowToCook ingredient keys)."""

    __tablename__ = "ingredient"
    __table_args__ = (
        CheckConstraint(
            "link_source IS NULL OR link_source IN ('exact_key', 'cook')",
            name="ck_ingredient_link_source",
        ),
        Index(
            "uq_ingredient_source_key",
            "source",
            "source_key",
            unique=True,
            postgresql_where=text("source_key IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    source: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="manual",
        server_default=text("'manual'"),
    )
    source_key: Mapped[str | None] = mapped_column(String, nullable=True)
    preferred_name: Mapped[str] = mapped_column(String, nullable=False)
    product_master_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_master.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    link_source: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    names: Mapped[list["IngredientName"]] = relationship(
        "IngredientName",
        back_populates="ingredient",
        cascade="all, delete-orphan",
    )
    product_master: Mapped[Any] = relationship(
        "ProductMaster", foreign_keys=[product_master_id]
    )


class IngredientName(Base):  # type: ignore[misc]
    """Alternate or localized name for a shared ingredient."""

    __tablename__ = "ingredient_name"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingredient.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    language: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="en",
        server_default=text("'en'"),
    )

    ingredient: Mapped["Ingredient"] = relationship(
        "Ingredient", back_populates="names"
    )


class RecipeIngredient(Base):  # type: ignore[misc]
    """An ingredient line on a recipe, keeping its text as written alongside product links."""

    __tablename__ = "recipe_ingredient"
    __table_args__ = (
        CheckConstraint(
            "link_source IS NULL OR link_source IN ('exact_key', 'cook')",
            name="ck_recipe_ingredient_link_source",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe_section.id", ondelete="SET NULL"),
        nullable=True,
    )
    step_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe_step.id", ondelete="SET NULL"),
        nullable=True,
    )
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    unit: Mapped[str | None] = mapped_column(String, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    optional: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    ingredient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingredient.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    product_master_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_master.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    link_source: Mapped[str | None] = mapped_column(String, nullable=True)
    sub_recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    recipe: Mapped["Recipe"] = relationship(
        "Recipe", foreign_keys=[recipe_id], back_populates="ingredients"
    )
    section: Mapped["RecipeSection | None"] = relationship(
        "RecipeSection", foreign_keys=[section_id]
    )
    step: Mapped["RecipeStep | None"] = relationship(
        "RecipeStep", foreign_keys=[step_id]
    )
    ingredient: Mapped["Ingredient | None"] = relationship(
        "Ingredient", foreign_keys=[ingredient_id]
    )
    product_master: Mapped[Any] = relationship(
        "ProductMaster", foreign_keys=[product_master_id]
    )
    sub_recipe: Mapped["Recipe | None"] = relationship(
        "Recipe", foreign_keys=[sub_recipe_id]
    )
    swaps: Mapped[list["RecipeSwap"]] = relationship(
        "RecipeSwap",
        back_populates="recipe_ingredient",
        cascade="all, delete-orphan",
    )


class RecipeSwap(Base):  # type: ignore[misc]
    """Cook-confirmed ingredient substitution scoped to one recipe ingredient (RC6).

    Never modifies ``recipe_ingredient.product_master_id`` or product aliases.
    """

    __tablename__ = "recipe_swap"
    __table_args__ = (
        CheckConstraint("ratio > 0", name="ck_recipe_swap_ratio_positive"),
        UniqueConstraint(
            "recipe_ingredient_id",
            "product_master_id",
            name="uq_recipe_swap_ingredient_product",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    recipe_ingredient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe_ingredient.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_master_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_master.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ratio: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        nullable=False,
        default=Decimal("1"),
        server_default=text("1"),
    )
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    recipe_ingredient: Mapped["RecipeIngredient"] = relationship(
        "RecipeIngredient", back_populates="swaps"
    )
    product_master: Mapped[Any] = relationship(
        "ProductMaster", foreign_keys=[product_master_id]
    )


class CookingSession(Base):  # type: ignore[misc]
    """Record of one recipe cook: servings, undo batch, deductions, and swaps (RC4)."""

    __tablename__ = "cooking_session"
    __table_args__ = (
        CheckConstraint("servings > 0", name="ck_cooking_session_servings_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipe.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    servings: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    deductions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    swaps: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    cooked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        index=True,
    )

    recipe: Mapped["Recipe | None"] = relationship("Recipe", foreign_keys=[recipe_id])
