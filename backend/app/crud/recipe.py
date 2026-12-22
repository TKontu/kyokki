"""CRUD operations for Recipe and related models (RC1)."""

from typing import Any
from uuid import UUID

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.product_master import ProductMaster
from app.models.recipe import (
    Ingredient,
    Recipe,
    RecipeIngredient,
)


def _recipe_load_options() -> tuple[Any, ...]:
    """Eager-load sections, steps, ingredients, and effective product links."""
    return (
        selectinload(Recipe.sections),
        selectinload(Recipe.steps),
        selectinload(Recipe.ingredients).selectinload(RecipeIngredient.product_master),
        selectinload(Recipe.ingredients)
        .selectinload(RecipeIngredient.ingredient)
        .selectinload(Ingredient.product_master),
    )


async def get_recipe(db: AsyncSession, recipe_id: UUID) -> Recipe | None:
    """Fetch a single recipe with all nested children and linked products."""
    result = await db.execute(
        select(Recipe).options(*_recipe_load_options()).where(Recipe.id == recipe_id)
    )
    return result.scalars().first()


async def get_recipe_by_source_id(
    db: AsyncSession, source_id: str, *, source: str = "import"
) -> Recipe | None:
    """Fetch an imported recipe by its upstream ``source_id``."""
    result = await db.execute(
        select(Recipe)
        .options(*_recipe_load_options())
        .where(Recipe.source == source, Recipe.source_id == source_id)
    )
    return result.scalars().first()


async def list_recipes(
    db: AsyncSession,
    *,
    q: str | None = None,
    product_id: UUID | None = None,
    tag: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Recipe]:
    """List recipes with optional search, product, and tag filters."""
    query = select(Recipe).options(*_recipe_load_options())

    if q:
        pattern = f"%{q.strip()}%"
        ingredient_match = exists(
            select(RecipeIngredient.id).where(
                RecipeIngredient.recipe_id == Recipe.id,
                RecipeIngredient.name.ilike(pattern),
            )
        )
        query = query.where(
            or_(
                Recipe.name.ilike(pattern),
                Recipe.description.ilike(pattern),
                ingredient_match,
            )
        )

    if product_id is not None:
        product_match = exists(
            select(RecipeIngredient.id)
            .outerjoin(Ingredient, RecipeIngredient.ingredient_id == Ingredient.id)
            .where(
                RecipeIngredient.recipe_id == Recipe.id,
                func.coalesce(
                    RecipeIngredient.product_master_id,
                    Ingredient.product_master_id,
                )
                == product_id,
            )
        )
        query = query.where(product_match)

    if tag:
        query = query.where(Recipe.tags.contains([tag]))

    query = query.order_by(Recipe.name.asc(), Recipe.created_at.desc())
    query = query.offset(skip).limit(limit)

    result = await db.execute(query)
    return list(result.scalars().all())


async def get_ingredient(db: AsyncSession, ingredient_id: UUID) -> Ingredient | None:
    """Fetch a shared ingredient with its names and product."""
    result = await db.execute(
        select(Ingredient)
        .options(
            selectinload(Ingredient.names),
            selectinload(Ingredient.product_master),
        )
        .where(Ingredient.id == ingredient_id)
    )
    return result.scalars().first()


async def get_recipe_ingredient(
    db: AsyncSession, recipe_id: UUID, recipe_ingredient_id: UUID
) -> RecipeIngredient | None:
    """Fetch one recipe ingredient belonging to the given recipe."""
    result = await db.execute(
        select(RecipeIngredient)
        .options(
            selectinload(RecipeIngredient.product_master),
            selectinload(RecipeIngredient.ingredient).selectinload(
                Ingredient.product_master
            ),
            selectinload(RecipeIngredient.recipe),
        )
        .where(
            RecipeIngredient.id == recipe_ingredient_id,
            RecipeIngredient.recipe_id == recipe_id,
        )
    )
    return result.scalars().first()


async def get_product(db: AsyncSession, product_id: UUID) -> ProductMaster | None:
    """Fetch a ProductMaster by ID."""
    return await db.get(ProductMaster, product_id)


async def recipe_exists(db: AsyncSession, recipe_id: UUID) -> bool:
    """Return True if a recipe with this ID exists."""
    result = await db.execute(select(Recipe.id).where(Recipe.id == recipe_id))
    return result.scalar_one_or_none() is not None


async def delete_recipe(db: AsyncSession, recipe: Recipe) -> None:
    """Delete a recipe and commit."""
    await db.delete(recipe)
    await db.commit()
