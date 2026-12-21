"""Business logic for native recipes (RC1).

Owns exact-key auto-linking (CL8 / Karelian rule), servings scaling, nested section/step/
ingredient assembly, sub-recipe guards, explicit product linking, and real-time broadcasts.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.crud import recipe as crud_recipe
from app.domain.product_names import normalize_product_name
from app.models.product_master import ProductMaster
from app.models.recipe import (
    LinkSource,
    Recipe,
    RecipeIngredient,
    RecipeSection,
    RecipeSource,
    RecipeStep,
)
from app.schemas.recipe import (
    IngredientProductLinkRequest,
    RecipeCreate,
    RecipeIngredientIn,
    RecipeIngredientResponse,
    RecipeResponse,
    RecipeSectionIn,
    RecipeSectionResponse,
    RecipeStepIn,
    RecipeStepResponse,
    RecipeUpdate,
)
from app.services.broadcast_helpers import broadcast_recipe_update
from app.services.product_identity import decide_name

logger = get_logger(__name__)

_CENT = Decimal("0.01")


class RecipeError(Exception):
    """Base error for recipe operations."""


class RecipeNotFoundError(RecipeError):
    """Requested recipe (or sub-recipe) does not exist."""


class RecipeIngredientNotFoundError(RecipeError):
    """Requested recipe ingredient does not exist on the recipe."""


class ProductNotFoundError(RecipeError):
    """Requested product_master does not exist."""


class IngredientNotFoundError(RecipeError):
    """Requested shared ingredient does not exist."""


class InvalidRecipeError(RecipeError):
    """Semantically invalid recipe request (e.g. self-referencing sub-recipe)."""


async def resolve_exact_product_for_names(
    db: AsyncSession, names: Iterable[str]
) -> ProductMaster | None:
    """Resolve one or more ingredient names to a single product by exact key only.

    CL8 / Karelian rule: checks exact keys via ``product_for_name(..., trust_model=False)``
    exclusively. If all matched names resolve to the same product, returns it. If two names
    hit different products, returns None (link neither).
    """
    matched: dict[UUID, ProductMaster] = {}
    for name in names:
        if not name or not name.strip():
            continue
        decision = await decide_name(db, name)
        if decision is not None:
            matched[cast(UUID, decision.product.id)] = decision.product
            if len(matched) > 1:
                return None
    if len(matched) == 1:
        return next(iter(matched.values()))
    return None


def _scale_amount(amount: Decimal | None, factor: Decimal | None) -> Decimal | None:
    if amount is None or factor is None:
        return amount
    return (Decimal(amount) * factor).quantize(_CENT, rounding=ROUND_HALF_UP)


def _ingredient_to_response(
    ri: RecipeIngredient, *, factor: Decimal | None = None
) -> RecipeIngredientResponse:
    """Project a RecipeIngredient to its API response, computing effective product link."""
    product_id: UUID | None = None
    product_name: str | None = None
    link_source: LinkSource | None = None

    if ri.product_master_id is not None:
        product_id = ri.product_master_id
        product_name = (
            str(ri.product_master.canonical_name)
            if ri.product_master is not None
            else None
        )
        link_source = LinkSource(ri.link_source) if ri.link_source else None
    elif ri.ingredient is not None and ri.ingredient.product_master_id is not None:
        product_id = ri.ingredient.product_master_id
        product_name = (
            str(ri.ingredient.product_master.canonical_name)
            if ri.ingredient.product_master is not None
            else None
        )
        link_source = (
            LinkSource(ri.ingredient.link_source) if ri.ingredient.link_source else None
        )

    return RecipeIngredientResponse(
        id=ri.id,
        section_id=ri.section_id,
        step_id=ri.step_id,
        order=int(ri.order),
        name=str(ri.name),
        amount=_scale_amount(ri.amount, factor),
        unit=str(ri.unit) if ri.unit is not None else None,
        note=str(ri.note) if ri.note is not None else None,
        optional=bool(ri.optional),
        ingredient_id=ri.ingredient_id,
        product_id=product_id,
        product_name=product_name,
        link_source=link_source,
        sub_recipe_id=ri.sub_recipe_id,
    )


def _recipe_to_response(
    recipe: Recipe, *, servings: Decimal | None = None
) -> RecipeResponse:
    """Project a Recipe ORM object to RecipeResponse, optionally scaling amounts."""
    base_servings = Decimal(recipe.servings)
    factor: Decimal | None = None
    scaled_servings: Decimal | None = None
    if servings is not None:
        scaled_servings = Decimal(servings).quantize(_CENT, rounding=ROUND_HALF_UP)
        factor = Decimal(servings) / base_servings

    return RecipeResponse(
        id=recipe.id,
        name=str(recipe.name),
        description=str(recipe.description) if recipe.description is not None else None,
        servings=base_servings,
        scaled_servings=scaled_servings,
        total_time_minutes=recipe.total_time_minutes,
        active_time_minutes=recipe.active_time_minutes,
        difficulty=str(recipe.difficulty) if recipe.difficulty is not None else None,
        tags=list(recipe.tags or []),
        source=RecipeSource(recipe.source),
        source_url=str(recipe.source_url) if recipe.source_url is not None else None,
        source_id=str(recipe.source_id) if recipe.source_id is not None else None,
        source_hash=str(recipe.source_hash) if recipe.source_hash is not None else None,
        language=str(recipe.language),
        created_at=recipe.created_at,
        updated_at=recipe.updated_at,
        sections=[RecipeSectionResponse.model_validate(s) for s in recipe.sections],
        steps=[RecipeStepResponse.model_validate(s) for s in recipe.steps],
        ingredients=[
            _ingredient_to_response(ing, factor=factor) for ing in recipe.ingredients
        ],
    )


def _resolve_section_ref(
    section_index: int | None,
    section_order: int | None,
    section_id: UUID | None,
    sections: list[RecipeSection],
) -> UUID | None:
    if section_id is not None:
        if any(s.id == section_id for s in sections):
            return section_id
        raise InvalidRecipeError(f"Unknown section_id '{section_id}' for this recipe")
    if section_index is not None:
        if section_index < 0 or section_index >= len(sections):
            raise InvalidRecipeError(
                f"section_index {section_index} out of range (have {len(sections)} sections)"
            )
        return sections[section_index].id
    if section_order is not None:
        for s in sections:
            if s.order == section_order:
                return s.id
        raise InvalidRecipeError(f"No section with order {section_order}")
    return None


def _resolve_step_ref(
    step_index: int | None,
    step_order: int | None,
    step_id: UUID | None,
    steps: list[RecipeStep],
) -> UUID | None:
    if step_id is not None:
        if any(s.id == step_id for s in steps):
            return step_id
        raise InvalidRecipeError(f"Unknown step_id '{step_id}' for this recipe")
    if step_index is not None:
        if step_index < 0 or step_index >= len(steps):
            raise InvalidRecipeError(
                f"step_index {step_index} out of range (have {len(steps)} steps)"
            )
        return steps[step_index].id
    if step_order is not None:
        for s in steps:
            if s.order == step_order:
                return s.id
        raise InvalidRecipeError(f"No step with order {step_order}")
    return None


async def _build_sections(
    db: AsyncSession, recipe_id: UUID, sections_in: list[RecipeSectionIn]
) -> list[RecipeSection]:
    rows: list[RecipeSection] = []
    for idx, sec in enumerate(sections_in):
        row = RecipeSection(
            recipe_id=recipe_id,
            order=sec.order if sec.order is not None else idx,
            name=sec.name,
        )
        db.add(row)
        rows.append(row)
    await db.flush()
    return rows


async def _build_steps(
    db: AsyncSession,
    recipe_id: UUID,
    steps_in: list[RecipeStepIn],
    sections: list[RecipeSection],
) -> list[RecipeStep]:
    rows: list[RecipeStep] = []
    for idx, step in enumerate(steps_in):
        section_id = _resolve_section_ref(
            step.section_index, step.section_order, step.section_id, sections
        )
        row = RecipeStep(
            recipe_id=recipe_id,
            section_id=section_id,
            order=step.order if step.order is not None else idx,
            text=step.text,
            timer_min_seconds=step.timer_min_seconds,
            timer_max_seconds=step.timer_max_seconds,
            completion_criterion=step.completion_criterion,
        )
        db.add(row)
        rows.append(row)
    await db.flush()
    return rows


async def _build_ingredients(
    db: AsyncSession,
    recipe_id: UUID,
    ingredients_in: list[RecipeIngredientIn],
    sections: list[RecipeSection],
    steps: list[RecipeStep],
    *,
    preserved_cook_by_id: dict[UUID, UUID] | None = None,
    preserved_cook_by_name: dict[str, UUID] | None = None,
) -> list[RecipeIngredient]:
    rows: list[RecipeIngredient] = []
    preserved_by_id = preserved_cook_by_id or {}
    preserved_by_name = preserved_cook_by_name or {}

    for idx, ing in enumerate(ingredients_in):
        section_id = _resolve_section_ref(
            ing.section_index, ing.section_order, ing.section_id, sections
        )
        step_id = _resolve_step_ref(ing.step_index, ing.step_order, ing.step_id, steps)

        if ing.sub_recipe_id is not None:
            if ing.sub_recipe_id == recipe_id:
                raise InvalidRecipeError(
                    "A recipe cannot reference itself as a sub-recipe"
                )
            if not await crud_recipe.recipe_exists(db, ing.sub_recipe_id):
                raise RecipeNotFoundError(f"Sub-recipe '{ing.sub_recipe_id}' not found")

        shared_ingredient = None
        if ing.ingredient_id is not None:
            shared_ingredient = await crud_recipe.get_ingredient(db, ing.ingredient_id)
            if shared_ingredient is None:
                raise IngredientNotFoundError(
                    f"Ingredient '{ing.ingredient_id}' not found"
                )

        product_master_id: UUID | None = None
        link_source: str | None = None

        if ing.product_id is not None:
            product = await crud_recipe.get_product(db, ing.product_id)
            if product is None:
                raise ProductNotFoundError(f"Product '{ing.product_id}' not found")
            product_master_id = cast(UUID, product.id)
            link_source = LinkSource.COOK.value
        elif ing.id is not None and ing.id in preserved_by_id:
            product_master_id = preserved_by_id[ing.id]
            link_source = LinkSource.COOK.value
        elif normalize_product_name(ing.name) in preserved_by_name:
            product_master_id = preserved_by_name[normalize_product_name(ing.name)]
            link_source = LinkSource.COOK.value
        elif (
            shared_ingredient is not None
            and shared_ingredient.product_master_id is not None
        ):
            # Effective link comes from the shared ingredient; keep per-recipe override NULL.
            product_master_id = None
            link_source = None
        else:
            candidate_names = [ing.name]
            if shared_ingredient is not None:
                candidate_names = [
                    str(shared_ingredient.preferred_name),
                    *(str(n.name) for n in shared_ingredient.names),
                ]
            matched = await resolve_exact_product_for_names(db, candidate_names)
            if matched is not None:
                product_master_id = cast(UUID, matched.id)
                link_source = LinkSource.EXACT_KEY.value

        row = RecipeIngredient(
            recipe_id=recipe_id,
            section_id=section_id,
            step_id=step_id,
            order=ing.order if ing.order is not None else idx,
            name=ing.name,
            amount=ing.amount,
            unit=ing.unit,
            note=ing.note,
            optional=ing.optional,
            ingredient_id=ing.ingredient_id,
            product_master_id=product_master_id,
            link_source=link_source,
            sub_recipe_id=ing.sub_recipe_id,
        )
        db.add(row)
        rows.append(row)
    await db.flush()
    return rows


async def list_recipes(
    db: AsyncSession,
    *,
    q: str | None = None,
    product_id: UUID | None = None,
    tag: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[RecipeResponse]:
    """List recipes matching optional filters."""
    recipes = await crud_recipe.list_recipes(
        db, q=q, product_id=product_id, tag=tag, skip=skip, limit=limit
    )
    return [_recipe_to_response(r) for r in recipes]


async def get_recipe(
    db: AsyncSession, recipe_id: UUID, *, servings: Decimal | None = None
) -> RecipeResponse:
    """Get a single recipe, optionally scaled to ``servings`` without mutating storage."""
    recipe = await crud_recipe.get_recipe(db, recipe_id)
    if recipe is None:
        raise RecipeNotFoundError(f"Recipe '{recipe_id}' not found")
    return _recipe_to_response(recipe, servings=servings)


async def create_recipe(db: AsyncSession, data: RecipeCreate) -> RecipeResponse:
    """Create a recipe with nested sections, steps, and auto-linked ingredients."""
    recipe = Recipe(
        name=data.name,
        description=data.description,
        servings=data.servings,
        total_time_minutes=data.total_time_minutes,
        active_time_minutes=data.active_time_minutes,
        difficulty=data.difficulty,
        tags=list(data.tags),
        source=data.source.value,
        source_url=data.source_url,
        source_id=data.source_id,
        source_hash=data.source_hash,
        language=data.language,
    )
    db.add(recipe)
    await db.flush()

    sections = await _build_sections(db, recipe.id, data.sections)
    steps = await _build_steps(db, recipe.id, data.steps, sections)
    await _build_ingredients(db, recipe.id, data.ingredients, sections, steps)

    await db.commit()
    loaded = await crud_recipe.get_recipe(db, recipe.id)
    assert loaded is not None

    logger.info(
        "recipe_created",
        extra={"recipe_id": str(loaded.id), "recipe_name": str(loaded.name)},
    )
    await broadcast_recipe_update(
        loaded.id, action="created", recipe_name=str(loaded.name)
    )
    return _recipe_to_response(loaded)


async def update_recipe(
    db: AsyncSession, recipe_id: UUID, data: RecipeUpdate
) -> RecipeResponse:
    """Update recipe metadata and optionally replace sections, steps, or ingredients."""
    recipe = await crud_recipe.get_recipe(db, recipe_id)
    if recipe is None:
        raise RecipeNotFoundError(f"Recipe '{recipe_id}' not found")

    fields_set = data.model_fields_set
    scalar_fields = (
        "name",
        "description",
        "servings",
        "total_time_minutes",
        "active_time_minutes",
        "difficulty",
        "tags",
        "source_url",
        "source_id",
        "source_hash",
        "language",
    )
    recipe_obj: Any = recipe
    for field in scalar_fields:
        if field in fields_set:
            value = getattr(data, field)
            if field in ("name", "servings", "language", "tags") and value is None:
                continue
            recipe_obj.__setattr__(field, value)
    if "source" in fields_set and data.source is not None:
        recipe_obj.source = data.source.value

    current_sections: list[RecipeSection] = list(recipe.sections)
    current_steps: list[RecipeStep] = list(recipe.steps)

    if "sections" in fields_set and data.sections is not None:
        for sec in current_sections:
            await db.delete(sec)
        await db.flush()
        current_sections = await _build_sections(db, recipe.id, data.sections)

    if "steps" in fields_set and data.steps is not None:
        for step in current_steps:
            await db.delete(step)
        await db.flush()
        current_steps = await _build_steps(db, recipe.id, data.steps, current_sections)

    if "ingredients" in fields_set and data.ingredients is not None:
        preserved_by_id: dict[UUID, UUID] = {}
        preserved_by_name: dict[str, UUID] = {}
        for existing in list(recipe.ingredients):
            if (
                existing.link_source == LinkSource.COOK.value
                and existing.product_master_id is not None
            ):
                preserved_by_id[existing.id] = existing.product_master_id
                key = normalize_product_name(str(existing.name))
                if key:
                    preserved_by_name[key] = existing.product_master_id
            await db.delete(existing)
        await db.flush()
        await _build_ingredients(
            db,
            recipe.id,
            data.ingredients,
            current_sections,
            current_steps,
            preserved_cook_by_id=preserved_by_id,
            preserved_cook_by_name=preserved_by_name,
        )

    await db.commit()
    db.expire_all()
    loaded = await crud_recipe.get_recipe(db, recipe_id)
    assert loaded is not None

    logger.info(
        "recipe_updated",
        extra={"recipe_id": str(loaded.id), "recipe_name": str(loaded.name)},
    )
    await broadcast_recipe_update(
        loaded.id, action="updated", recipe_name=str(loaded.name)
    )
    return _recipe_to_response(loaded)


async def delete_recipe(db: AsyncSession, recipe_id: UUID) -> None:
    """Delete a recipe and broadcast the deletion."""
    recipe = await crud_recipe.get_recipe(db, recipe_id)
    if recipe is None:
        raise RecipeNotFoundError(f"Recipe '{recipe_id}' not found")

    recipe_name = str(recipe.name)
    await crud_recipe.delete_recipe(db, recipe)
    logger.info(
        "recipe_deleted",
        extra={"recipe_id": str(recipe_id), "recipe_name": recipe_name},
    )
    await broadcast_recipe_update(recipe_id, action="deleted", recipe_name=recipe_name)


async def link_ingredient_product(
    db: AsyncSession,
    recipe_id: UUID,
    recipe_ingredient_id: UUID,
    request: IngredientProductLinkRequest,
) -> RecipeIngredientResponse:
    """Explicitly link or unlink a recipe ingredient (or its shared ingredient) to a product."""
    ri = await crud_recipe.get_recipe_ingredient(db, recipe_id, recipe_ingredient_id)
    if ri is None:
        raise RecipeIngredientNotFoundError(
            f"Ingredient '{recipe_ingredient_id}' not found on recipe '{recipe_id}'"
        )

    if request.product_id is not None:
        product = await crud_recipe.get_product(db, request.product_id)
        if product is None:
            raise ProductNotFoundError(f"Product '{request.product_id}' not found")

    new_source = LinkSource.COOK.value if request.product_id is not None else None

    if request.scope == "ingredient":
        if ri.ingredient is None:
            raise InvalidRecipeError(
                "Cannot link at shared ingredient scope when recipe ingredient has no ingredient_id"
            )
        shared_obj: Any = ri.ingredient
        shared_obj.product_master_id = request.product_id
        shared_obj.link_source = new_source
    else:
        ri_obj: Any = ri
        ri_obj.product_master_id = request.product_id
        ri_obj.link_source = new_source

    recipe_name = str(ri.recipe.name) if ri.recipe is not None else None
    await db.commit()
    db.expire_all()

    reloaded = await crud_recipe.get_recipe_ingredient(
        db, recipe_id, recipe_ingredient_id
    )
    assert reloaded is not None

    logger.info(
        "recipe_ingredient_product_linked",
        extra={
            "recipe_id": str(recipe_id),
            "recipe_ingredient_id": str(recipe_ingredient_id),
            "product_id": str(request.product_id) if request.product_id else None,
            "scope": request.scope,
        },
    )
    await broadcast_recipe_update(recipe_id, action="updated", recipe_name=recipe_name)
    return _ingredient_to_response(reloaded)
