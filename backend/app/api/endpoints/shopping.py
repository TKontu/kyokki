"""Shopping list API endpoints."""

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.endpoints.stock import IdempotencyKeyHeader, claim_request, replayed
from app.api.errors import AgentError
from app.api.exceptions import handle_integrity_errors
from app.core.logging import get_logger
from app.crud.shopping_list_item import shopping_list_item
from app.db.session import get_db
from app.schemas.shopping_list_item import (
    ShoppingGenerateLine,
    ShoppingGenerateRequest,
    ShoppingGenerateResponse,
    ShoppingListItemCreate,
    ShoppingListItemResponse,
    ShoppingListItemUpdate,
)
from app.services import idempotency, shopping_generate
from app.services.broadcast_helpers import broadcast_shopping_list_update
from app.services.idempotency import IdempotencyClaim, IdempotencyConflict

router = APIRouter()
logger = get_logger(__name__)

GENERATE_ROUTE = "POST /api/shopping/generate"
CREATE_ROUTE = "POST /api/shopping/"
PURCHASE_ROUTE = "POST /api/shopping/{id}/purchase"
DELETE_ROUTE = "DELETE /api/shopping/{id}"
GeneratedAction = Literal["created", "updated"]
EXPORT_MEDIA_TYPES = {"text": "text/plain", "markdown": "text/markdown"}
# handle_integrity_errors' plain-string 400 for an insert whose foreign key points at a
# missing row; shopping_list_item has exactly one FK (product_master_id), so this 400 is
# unambiguous.
MISSING_REFERENCE = "Referenced record does not exist."


def _unknown_product_as_not_found(
    exc: HTTPException, product_master_id: UUID | None
) -> HTTPException:
    """handle_integrity_errors' plain-string 400 for an unknown ``product_master_id``,
    mapped to an agent-stable `not_found` (same shape as `stock.py`'s own 404s)."""
    if (
        product_master_id is not None
        and exc.status_code == status.HTTP_400_BAD_REQUEST
        and exc.detail == MISSING_REFERENCE
    ):
        return AgentError("not_found", f"no product has the id {product_master_id}")
    return exc


class _PurchaseRequest(BaseModel):
    """What a purchase call asks for, hashed for its Idempotency-Key with the item id."""

    purchased: bool


# The iPad's proxy strips a trailing slash (Next.js), and the redirect back to it names this
# server's own internal address, which no browser can follow - so both paths answer (LU1).
@router.get("", response_model=list[ShoppingListItemResponse], include_in_schema=False)
@router.get("/", response_model=list[ShoppingListItemResponse])
async def get_shopping_list(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=500, description="Maximum items to return"),
    priority: str | None = Query(
        None, description="Filter by priority: urgent, normal, low"
    ),
    include_purchased: bool = Query(False, description="Include purchased items"),
    db: AsyncSession = Depends(get_db),
):
    """Get shopping list items with optional filtering.

    By default, only returns unpurchased items ordered by priority (urgent first).
    """
    logger.info(
        "get_shopping_list",
        extra={
            "skip": skip,
            "limit": limit,
            "priority": priority,
            "include_purchased": include_purchased,
        },
    )

    items = await shopping_list_item.get_all(
        db,
        skip=skip,
        limit=limit,
        priority=priority,
        include_purchased=include_purchased,
    )

    return items


@router.get("/urgent", response_model=list[ShoppingListItemResponse])
async def get_urgent_items(
    db: AsyncSession = Depends(get_db),
):
    """Get all urgent unpurchased items.

    Useful for quick access to critical shopping items.
    """
    logger.info("get_urgent_items")

    items = await shopping_list_item.get_urgent_items(db)
    return items


# Static paths before /{item_id}, which would otherwise take "export" for an id and 422.
@router.get(
    "/export",
    response_class=PlainTextResponse,
    responses={
        200: {"content": {"text/plain": {}, "text/markdown": {}}},
        400: {"description": "`invalid`: an unknown format"},
    },
)
async def export_shopping_list(
    format: str = Query(
        "text", description="text (`- name quantity unit`) or markdown (a checklist)"
    ),
    db: AsyncSession = Depends(get_db),
) -> PlainTextResponse:
    """The open list, urgent first and then by name, as plain text or Markdown (UTF-8).

    Errors: 400 `invalid` (an unknown format).
    """
    try:
        text = await shopping_generate.export(db, format)
    except ValueError as exc:
        raise AgentError("invalid", str(exc)) from exc
    return PlainTextResponse(text, media_type=EXPORT_MEDIA_TYPES[format])


@router.post("/generate", response_model=ShoppingGenerateResponse)
async def generate_shopping_list(
    body: ShoppingGenerateRequest,
    idempotency_key: str | None = IdempotencyKeyHeader,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Put what the kitchen is short of on the list, merged into the open items.

    `low_stock`: every product with a `min_stock_quantity` whose stock is below it needs
    its `reorder_quantity`, or the shortfall when that is not set. An open item for the
    product is raised to the need instead of being joined by a second one.

    `runout` (CL6): every product the run-out forecast says runs out within
    `RUNOUT_WITHIN_DAYS` (or ran out after regular use) needs its `reorder_quantity`, or a
    week at its rate. A product `low_stock` already listed gets no second line.

    `{"recipe": {"id": "<uuid>", "servings"?: <positive number>}}` (RC5, several allowed):
    computes net shortages across all requested recipes minus active stock on hand, taking
    `max(restock_need, recipe_shortage)` when a product is also picked by `low_stock` or
    `runout`, and adding unlinked ingredients as deduplicated free-text rows.

    Errors: 400 `invalid` (`sources` is not a non-empty list of known source names and/or
    valid recipe objects), 404 `not_found` (a requested recipe ID does not exist),
    409 `conflict` (Idempotency-Key reused with another body). A dry run is never
    remembered. Two runs at once serialise: the second merges into the first's items.
    """
    claim = (
        None if body.dry_run else claim_request(body, idempotency_key, GENERATE_ROUTE)
    )
    if (stored := await replayed(db, claim)) is not None:
        return stored
    try:
        async with handle_integrity_errors():
            result = await shopping_generate.generate(
                db, body.sources, dry_run=body.dry_run, claim=claim
            )
    except shopping_generate.InvalidGenerate as exc:
        raise AgentError("invalid", str(exc)) from exc
    except shopping_generate.RecipeSourceNotFound as exc:
        raise AgentError("not_found", str(exc)) from exc

    if not result.dry_run:
        touched: list[tuple[GeneratedAction, ShoppingGenerateLine]] = [
            ("created", line) for line in result.added
        ] + [("updated", line) for line in result.updated]
        for action, line in touched:
            if line.item_id is None:
                continue
            item: Any = await shopping_list_item.get(db, id=line.item_id)
            if item is None:
                continue
            await broadcast_shopping_list_update(
                shopping_list_item_id=item.id,
                action=action,
                name=item.name,
                quantity=item.quantity,
                unit=item.unit,
                priority=item.priority,
                is_purchased=item.is_purchased,
            )
    return result


@router.get("/{item_id}", response_model=ShoppingListItemResponse)
async def get_shopping_item(
    item_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific shopping list item by ID.

    Errors: 404 `not_found` (no item has this id).
    """
    logger.info("get_shopping_item", extra={"item_id": str(item_id)})

    item = await shopping_list_item.get(db, id=item_id)
    if not item:
        raise AgentError("not_found", f"Shopping list item {item_id} not found")

    return item


@router.post(
    "",
    response_model=ShoppingListItemResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
@router.post(
    "/", response_model=ShoppingListItemResponse, status_code=status.HTTP_201_CREATED
)
async def create_shopping_item(
    item_in: ShoppingListItemCreate,
    idempotency_key: str | None = IdempotencyKeyHeader,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a new shopping list item.

    Can be either:
    - Linked to a product_master (product_master_id provided)
    - Free-text item (product_master_id is null)

    With an Idempotency-Key, the same key and body within 24 h replays the first 201
    (`Idempotent-Replayed: true`) without adding or broadcasting again; the same key
    with another body is 409 `conflict`.

    Errors: 404 `not_found` (no product has `product_master_id`).
    """
    logger.info(
        "create_shopping_item",
        extra={
            # "name" is reserved on logging.LogRecord; using it raises KeyError.
            "item_name": item_in.name,
            "priority": item_in.priority,
            "source": item_in.source,
        },
    )

    # Validate priority
    if item_in.priority not in ["urgent", "normal", "low"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid priority: {item_in.priority}. Must be urgent, normal, or low.",
        )

    # `source` and `priority` used to be checked here by hand, which was a third way of
    # spelling a vocabulary alongside Literal and StrEnum. `ShoppingSource` does it at the
    # schema now, so an unknown value never reaches this function (H24).

    claim = claim_request(item_in, idempotency_key, CREATE_ROUTE)
    async with idempotency.held(db, claim):
        if (stored := await replayed(db, claim)) is not None:
            return stored
        try:
            async with handle_integrity_errors():
                item = await shopping_generate.create_item(db, item_in, claim=claim)
        except HTTPException as exc:
            mapped = _unknown_product_as_not_found(exc, item_in.product_master_id)
            if mapped is exc:
                raise
            raise mapped from exc

    # Broadcast creation
    await broadcast_shopping_list_update(
        shopping_list_item_id=item.id,
        action="created",
        name=item.name,
        quantity=item.quantity,
        unit=item.unit,
        priority=item.priority,
        is_purchased=False,
    )

    return item


@router.patch("/{item_id}", response_model=ShoppingListItemResponse)
async def update_shopping_item(
    item_id: UUID,
    item_in: ShoppingListItemUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update a shopping list item.

    Can update name, quantity, unit, priority, or purchase status.

    Errors: 404 `not_found` (no item has this id, or no product has `product_master_id`).
    """
    logger.info("update_shopping_item", extra={"item_id": str(item_id)})

    item = await shopping_list_item.get(db, id=item_id)
    if not item:
        raise AgentError("not_found", f"Shopping list item {item_id} not found")

    try:
        async with handle_integrity_errors():
            updated_item = await shopping_list_item.update(
                db, db_obj=item, obj_in=item_in
            )
    except HTTPException as exc:
        mapped = _unknown_product_as_not_found(exc, item_in.product_master_id)
        if mapped is exc:
            raise
        raise mapped from exc

    # Broadcast update
    await broadcast_shopping_list_update(
        shopping_list_item_id=updated_item.id,
        action="updated",
        name=updated_item.name,
        quantity=updated_item.quantity,
        unit=updated_item.unit,
        priority=updated_item.priority,
        is_purchased=updated_item.is_purchased,
    )

    return updated_item


@router.post("/{item_id}/purchase", response_model=ShoppingListItemResponse)
async def mark_item_purchased(
    item_id: UUID,
    purchased: bool = Query(
        True, description="Mark as purchased (true) or unpurchased (false)"
    ),
    idempotency_key: str | None = IdempotencyKeyHeader,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Mark a shopping list item as purchased or unpurchased.

    When marked as purchased, sets is_purchased=true and records purchased_at timestamp.
    When marked as unpurchased, sets is_purchased=false and clears purchased_at.

    With an Idempotency-Key, the same key for the same item and `purchased` within 24 h
    replays the first answer (`Idempotent-Replayed: true`, the same `purchased_at`)
    without running or broadcasting again; the same key for another item or value is
    409 `conflict`. An unknown item (404) is not remembered.
    """
    logger.info(
        "mark_item_purchased",
        extra={"item_id": str(item_id), "purchased": purchased},
    )

    claim = claim_request(
        _PurchaseRequest(purchased=purchased),
        idempotency_key,
        PURCHASE_ROUTE,
        item_id=item_id,
    )
    async with idempotency.held(db, claim):
        if (stored := await replayed(db, claim)) is not None:
            return stored
        async with handle_integrity_errors():
            item = await shopping_generate.mark_purchased(
                db, item_id, purchased=purchased, claim=claim
            )
    if not item:
        raise AgentError("not_found", f"Shopping list item {item_id} not found")

    # Broadcast purchase status change
    await broadcast_shopping_list_update(
        shopping_list_item_id=item.id,
        action="purchased",
        name=item.name,
        quantity=item.quantity,
        unit=item.unit,
        priority=item.priority,
        is_purchased=item.is_purchased,
    )

    return item


async def _replayed_delete(
    db: AsyncSession, claim: IdempotencyClaim | None
) -> Response | None:
    """The reply to a retried delete: no body, just the 204 again. ``None`` means this
    key (or the lack of one) has nothing stored yet, so the caller should go ahead."""
    if claim is None:
        return None
    try:
        stored = await idempotency.replay(db, claim)
    except IdempotencyConflict as exc:
        raise AgentError("conflict", str(exc)) from exc
    if stored is None:
        return None
    return Response(
        status_code=stored.status_code, headers={"Idempotent-Replayed": "true"}
    )


@router.delete(
    "/{item_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None
)
async def delete_shopping_item(
    item_id: UUID,
    idempotency_key: str | None = IdempotencyKeyHeader,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Delete a shopping list item.

    With an Idempotency-Key, the same key for this item within 24 h replays the first
    204 (`Idempotent-Replayed: true`) without deleting or broadcasting again - a retry
    is then indistinguishable from the first delete, rather than a second 404. An
    unknown item (404) is not remembered.

    Errors: 404 `not_found` (no item has this id).
    """
    logger.info("delete_shopping_item", extra={"item_id": str(item_id)})

    claim = idempotency.claim_for(
        idempotency_key, DELETE_ROUTE, {"path": {"item_id": str(item_id)}}
    )
    async with idempotency.held(db, claim):
        if (stored := await _replayed_delete(db, claim)) is not None:
            return stored

        item = await shopping_list_item.get(db, id=item_id)
        if not item:
            raise AgentError("not_found", f"Shopping list item {item_id} not found")

        # Store item data before deletion for broadcast
        item_name = item.name
        item_quantity = item.quantity
        item_unit = item.unit
        item_priority = item.priority

        async with handle_integrity_errors():
            await shopping_list_item.remove(db, id=item_id)

        if claim is not None:
            await idempotency.remember(db, claim, status.HTTP_204_NO_CONTENT, None)
            await db.commit()

    # Broadcast deletion
    await broadcast_shopping_list_update(
        shopping_list_item_id=item_id,
        action="deleted",
        name=item_name,
        quantity=item_quantity,
        unit=item_unit,
        priority=item_priority,
        is_purchased=None,
    )

    return None


@router.delete("/purchased/all", status_code=status.HTTP_200_OK)
async def delete_all_purchased(
    db: AsyncSession = Depends(get_db),
):
    """Delete all purchased items from the shopping list.

    Useful for clearing completed purchases in bulk.
    """
    logger.info("delete_all_purchased")

    async with handle_integrity_errors():
        deleted_count = await shopping_list_item.delete_purchased(db)

    logger.info("deleted_purchased_items", extra={"count": deleted_count})

    return {"deleted_count": deleted_count}
