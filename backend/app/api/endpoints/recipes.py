"""API endpoints for native recipes (RC1, RC2, RC3, RC4, RC6)."""

from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.endpoints.stock import IdempotencyKeyHeader, claim_request, replayed
from app.api.errors import AgentError
from app.api.exceptions import handle_integrity_errors
from app.db.session import get_db
from app.schemas.recipe import (
    CookableStrategy,
    IngredientProductLinkRequest,
    RecipeAvailabilityResponse,
    RecipeCookRequest,
    RecipeCookResponse,
    RecipeCreate,
    RecipeImportRequest,
    RecipeImportResponse,
    RecipeIngredientResponse,
    RecipeResponse,
    RecipeSwapIn,
    RecipeSwapListResponse,
    RecipeSwapOut,
    RecipeUpdate,
)
from app.services import min_stock
from app.services import recipe_availability as availability_service
from app.services import recipe_cook as cook_service
from app.services import recipe_import as import_service
from app.services import recipe_swaps as swaps_service
from app.services import recipes as recipe_service
from app.services.broadcast_helpers import (
    broadcast_inventory_update,
    broadcast_recipe_update,
)

router = APIRouter()

COOK_ROUTE = "POST /api/recipes/{recipe_id}/cook"
IMPORT_ROUTE = "POST /api/recipes/import"


def _raise_http(exc: recipe_service.RecipeError) -> None:
    if isinstance(
        exc,
        recipe_service.RecipeNotFoundError
        | recipe_service.RecipeIngredientNotFoundError
        | recipe_service.ProductNotFoundError
        | recipe_service.IngredientNotFoundError
        | swaps_service.RecipeSwapNotFoundError,
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    if isinstance(exc, recipe_service.InvalidRecipeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    raise exc


@router.get("", response_model=list[RecipeResponse])
async def list_recipes(
    q: str | None = Query(default=None),
    product_id: UUID | None = Query(default=None),
    tag: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[RecipeResponse]:
    """List recipes with optional search, product link, and tag filters."""
    return await recipe_service.list_recipes(
        db, q=q, product_id=product_id, tag=tag, skip=skip, limit=limit
    )


@router.post("", response_model=RecipeResponse, status_code=status.HTTP_201_CREATED)
async def create_recipe(
    recipe: RecipeCreate,
    db: AsyncSession = Depends(get_db),
) -> RecipeResponse:
    """Create a new recipe with sections, steps, and auto-linked ingredients."""
    try:
        async with handle_integrity_errors():
            return await recipe_service.create_recipe(db, recipe)
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.post("/import", response_model=RecipeImportResponse)
async def import_recipe(
    body: RecipeImportRequest,
    idempotency_key: str | None = IdempotencyKeyHeader,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Import a recipe from schema.org JSON-LD or HowToCook Format 1 JSON (RC2)."""
    claim = None if body.dry_run else claim_request(body, idempotency_key, IMPORT_ROUTE)
    if (stored := await replayed(db, claim)) is not None:
        return stored
    try:
        async with handle_integrity_errors():
            result = await import_service.import_recipe(db, body, claim=claim)
    except import_service.RecipeImportInvalidError as exc:
        raise AgentError("invalid", str(exc)) from exc
    except import_service.RecipeImportConflictError as exc:
        raise AgentError("conflict", str(exc)) from exc
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise

    if (
        not result.response.dry_run
        and result.broadcast_action is not None
        and result.response.recipe is not None
    ):
        await broadcast_recipe_update(
            recipe_id=result.response.recipe.id,
            action=result.broadcast_action,
            recipe_name=result.response.recipe.name,
        )
    return result.response


@router.get("/cookable", response_model=list[RecipeAvailabilityResponse])
async def list_cookable_recipes(
    servings: Decimal | None = Query(default=None, gt=0),
    strategy: CookableStrategy = Query(default="all"),
    db: AsyncSession = Depends(get_db),
) -> list[RecipeAvailabilityResponse]:
    """Rank recipes by stock availability or soon-expiring stock usage."""
    return await availability_service.list_cookable_recipes(
        db, servings=servings, strategy=strategy
    )


@router.get("/{recipe_id}", response_model=RecipeResponse)
async def get_recipe(
    recipe_id: UUID,
    servings: Decimal | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
) -> RecipeResponse:
    """Get a recipe by ID, optionally scaling ingredient amounts to ``servings``."""
    try:
        return await recipe_service.get_recipe(db, recipe_id, servings=servings)
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.get("/{recipe_id}/availability", response_model=RecipeAvailabilityResponse)
async def get_recipe_availability(
    recipe_id: UUID,
    servings: Decimal | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
) -> RecipeAvailabilityResponse:
    """Get per-ingredient stock availability and shortage details for a single recipe."""
    try:
        return await availability_service.get_recipe_availability(
            db, recipe_id, servings=servings
        )
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.patch("/{recipe_id}", response_model=RecipeResponse)
async def update_recipe(
    recipe_id: UUID,
    recipe_update: RecipeUpdate,
    db: AsyncSession = Depends(get_db),
) -> RecipeResponse:
    """Update recipe metadata and optionally replace sections, steps, or ingredients."""
    try:
        async with handle_integrity_errors():
            return await recipe_service.update_recipe(db, recipe_id, recipe_update)
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recipe(
    recipe_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a recipe."""
    try:
        async with handle_integrity_errors():
            await recipe_service.delete_recipe(db, recipe_id)
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.post("/{recipe_id}/cook", response_model=RecipeCookResponse)
async def cook_recipe(
    recipe_id: UUID,
    body: RecipeCookRequest,
    idempotency_key: str | None = IdempotencyKeyHeader,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Cook a recipe (or dry-run it) with FEFO deduction, undo batching, and idempotency."""
    claim = (
        None
        if body.dry_run
        else claim_request(body, idempotency_key, COOK_ROUTE, recipe_id=recipe_id)
    )
    if (stored := await replayed(db, claim)) is not None:
        return stored
    try:
        async with handle_integrity_errors():
            result = await cook_service.cook_recipe(db, recipe_id, body, claim=claim)
    except cook_service.RecipeShortageError as exc:
        raise AgentError(
            "conflict",
            str(exc),
            shortages=[s.model_dump(mode="json") for s in exc.shortages],
        ) from exc
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise

    if not result.response.dry_run:
        for item in result.touched_items:
            await broadcast_inventory_update(
                inventory_item_id=item.item_id,
                action="consumed",
                current_quantity=item.current_quantity,
                status=item.status,
                product_name=item.product_name,
            )
        for product_id in result.touched_product_ids:
            await min_stock.after_stock_decrease(db, product_id)
        await broadcast_recipe_update(
            recipe_id=result.response.recipe_id,
            action="updated",
            recipe_name=result.response.recipe_name,
        )
    return result.response


@router.put(
    "/{recipe_id}/ingredients/{ingredient_id}/product",
    response_model=RecipeIngredientResponse,
)
async def link_ingredient_product(
    recipe_id: UUID,
    ingredient_id: UUID,
    body: IngredientProductLinkRequest,
    db: AsyncSession = Depends(get_db),
) -> RecipeIngredientResponse:
    """Explicitly link or unlink a recipe ingredient (or shared ingredient) to a product."""
    try:
        async with handle_integrity_errors():
            return await recipe_service.link_ingredient_product(
                db, recipe_id, ingredient_id, body
            )
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.get(
    "/{recipe_id}/ingredients/{ingredient_id}/swaps",
    response_model=RecipeSwapListResponse,
)
async def list_ingredient_swaps(
    recipe_id: UUID,
    ingredient_id: UUID,
    suggest: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> RecipeSwapListResponse:
    """List ranked substitution candidates for one recipe ingredient (RC6)."""
    try:
        return await swaps_service.list_swaps(
            db, recipe_id, ingredient_id, suggest=suggest
        )
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.post(
    "/{recipe_id}/ingredients/{ingredient_id}/swaps",
    response_model=RecipeSwapOut,
    status_code=status.HTTP_201_CREATED,
)
async def confirm_ingredient_swap(
    recipe_id: UUID,
    ingredient_id: UUID,
    body: RecipeSwapIn,
    db: AsyncSession = Depends(get_db),
) -> RecipeSwapOut:
    """Confirm (upsert) a swap for one recipe ingredient without modifying product links."""
    try:
        async with handle_integrity_errors():
            return await swaps_service.confirm_swap(db, recipe_id, ingredient_id, body)
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise


@router.delete(
    "/{recipe_id}/ingredients/{ingredient_id}/swaps/{swap_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_ingredient_swap(
    recipe_id: UUID,
    ingredient_id: UUID,
    swap_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Forget a previously confirmed swap for one recipe ingredient."""
    try:
        async with handle_integrity_errors():
            await swaps_service.delete_swap(db, recipe_id, ingredient_id, swap_id)
    except recipe_service.RecipeError as exc:
        _raise_http(exc)
        raise
