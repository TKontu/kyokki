"""API endpoints for native recipes (RC1)."""

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.exceptions import handle_integrity_errors
from app.db.session import get_db
from app.schemas.recipe import (
    CookableStrategy,
    IngredientProductLinkRequest,
    RecipeAvailabilityResponse,
    RecipeCreate,
    RecipeIngredientResponse,
    RecipeResponse,
    RecipeUpdate,
)
from app.services import recipe_availability as availability_service
from app.services import recipes as recipe_service

router = APIRouter()


def _raise_http(exc: recipe_service.RecipeError) -> None:
    if isinstance(
        exc,
        recipe_service.RecipeNotFoundError
        | recipe_service.RecipeIngredientNotFoundError
        | recipe_service.ProductNotFoundError
        | recipe_service.IngredientNotFoundError,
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
