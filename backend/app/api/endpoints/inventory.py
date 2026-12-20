"""API endpoints for Inventory CRUD operations."""

from datetime import datetime
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ErrorCode, coded_error
from app.api.exceptions import handle_integrity_errors
from app.crud import inventory_item as crud_inventory
from app.crud.product_master import MovedInventoryItem
from app.db.session import get_db
from app.domain.item_status import ItemEvent, ItemFrozen
from app.schemas.consume import ConsumeRequest
from app.schemas.inventory_item import (
    BulkItemsRequest,
    BulkItemsResponse,
    InventoryItemCreate,
    InventoryItemResponse,
    InventoryItemUpdate,
    InventoryItemUpdateResponse,
    InventoryStatus,
    LearnedShelfLifeResponse,
    QuickAddRequest,
    StorageLocation,
    UndoPreviewResponse,
    UndoRequest,
    UndoResponse,
    UndoStepResponse,
)
from app.schemas.receipt import ItemSourceResponse
from app.services import min_stock, receipt_audit
from app.services import undo as undo_service
from app.services.broadcast_helpers import (
    broadcast_inventory_update,
    broadcast_product_update,
)
from app.services.generic_products import (
    CategoryRequired,
    InvalidProductRequest,
    UnknownProduct,
)
from app.services.quick_add import quick_add
from app.services.shelf_life_learning import update_item
from app.services.shelf_life_on_create import schedule_estimates

router = APIRouter()


@router.get("", response_model=list[InventoryItemResponse])
async def list_inventory(
    # H24 closed the request bodies and left the query string open: `?status=banana` used to
    # answer an empty list rather than a 422, which reads as "no such items" instead of "no
    # such status". The screen that lists thrown-away items filters on this.
    location: StorageLocation | None = Query(None, description="Filter by location"),
    status: InventoryStatus | None = Query(None, description="Filter by status"),
    expiring_days: int | None = Query(
        None, description="Filter items expiring within N days"
    ),
    include_inactive: bool = Query(
        False, description="Include empty and discarded items when no status is given"
    ),
    consumed_since: datetime | None = Query(
        None,
        description="Also include items used up at or after this moment (an area's grey tiles)",
    ),
    db: AsyncSession = Depends(get_db),
) -> list[InventoryItemResponse]:
    """Get inventory items with optional filters; empty and discarded are hidden."""
    items = await crud_inventory.get_inventory_items(
        db,
        location=location,
        status=status,
        expiring_days=expiring_days,
        include_inactive=include_inactive,
        consumed_since=consumed_since,
    )
    return items


# Declared before `/{item_id}`, which would otherwise take "undo" for an id and answer 422
@router.get("/undo", response_model=UndoPreviewResponse | None)
async def preview_undo(
    db: AsyncSession = Depends(get_db),
) -> UndoPreviewResponse | None:
    """What the header's Undo would reverse next, or null when there is nothing to undo.

    The most recent change to stock - whichever item, whoever made it: a consume, a finish, a
    mark as gone, a cleared shelf (all its items, as one step), a restore or a quantity
    correction. Send its `batch_id` back to undo exactly that.
    """
    found = await undo_service.preview(db)
    if found is None:
        return None
    batch_id, logged_at, steps = found
    return UndoPreviewResponse(
        batch_id=batch_id,
        logged_at=logged_at,
        steps=[
            UndoStepResponse(
                inventory_item_id=step.inventory_item_id,
                product_name=step.product_name,
                product_display_names=step.product_display_names,
                unit=step.unit,
                action=step.action,
                quantity_consumed=step.quantity_consumed,
                direction=step.direction,
            )
            for step in steps
        ],
    )


@router.post("/undo", response_model=UndoResponse)
async def undo_last_change(
    request: UndoRequest, db: AsyncSession = Depends(get_db)
) -> UndoResponse:
    """Undo the most recent change to stock; press again to step further back.

    Returns:
        - 200: How many items were put back.
        - 409: Nothing to undo, or something newer happened after the preview was shown -
          the caller should fetch the preview again rather than guess.
    """
    try:
        async with handle_integrity_errors():
            result = await undo_service.undo(db, request.batch_id)
    except undo_service.UndoConflict as exc:
        raise coded_error(
            status.HTTP_409_CONFLICT, str(exc), ErrorCode.UNDO_STALE
        ) from exc

    for item in result.items:
        row: Any = item
        await broadcast_inventory_update(
            inventory_item_id=row.id,
            action="updated",
            current_quantity=row.current_quantity,
            status=row.status,
            product_name=row.product_name,
        )

    # A4: every product this undo raised the stock of may have an auto-added item that
    # can now come back off the list - `min_stock` decides, never this layer.
    if result.raised and result.since is not None:
        await min_stock.after_stock_increase_by_undo(db, result.raised, result.since)

    return UndoResponse(undone=len(result.items))


@router.get("/{item_id}", response_model=InventoryItemResponse)
async def get_inventory_item(
    item_id: UUID, db: AsyncSession = Depends(get_db)
) -> InventoryItemResponse:
    """Get a specific inventory item by ID."""
    item = await crud_inventory.get_inventory_item(db, item_id)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Inventory item with ID '{item_id}' not found",
        )
    return item


@router.get("/{item_id}/source", response_model=ItemSourceResponse | None)
async def get_item_source(
    item_id: UUID, db: AsyncSession = Depends(get_db)
) -> ItemSourceResponse | None:
    """Which receipt line this item was confirmed from, for the item's sheet (Q26).

    Null when the item has no receipt, or the receipt it names no longer exists.
    """
    try:
        return await receipt_audit.get_item_source(db, item_id)
    except receipt_audit.ItemNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "", response_model=InventoryItemResponse, status_code=status.HTTP_201_CREATED
)
async def create_inventory_item(
    item: InventoryItemCreate, db: AsyncSession = Depends(get_db)
) -> InventoryItemResponse:
    """Create a new inventory item."""
    async with handle_integrity_errors():
        created_item = await crud_inventory.create_inventory_item(db, item)

    await broadcast_inventory_update(
        inventory_item_id=cast(UUID, created_item.id),
        action="created",
        current_quantity=cast(Decimal, created_item.current_quantity),
        status=str(created_item.status),
        product_name=created_item.product_name,
    )

    return created_item


@router.post(
    "/quick-add",
    response_model=InventoryItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def quick_add_inventory_item(
    request: QuickAddRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> InventoryItemResponse:
    """Add stock by hand for an existing or new generic product in one call.

    A new product is estimated in the background once this has answered (Q19).

    Raises:
        HTTPException 400: Unknown product, or a new product without a valid category.
    """
    try:
        async with handle_integrity_errors():
            result = await quick_add(db, request)
    except UnknownProduct as exc:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST, str(exc), ErrorCode.PRODUCT_NOT_FOUND
        ) from exc
    except CategoryRequired as exc:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST, str(exc), ErrorCode.CATEGORY_REQUIRED
        ) from exc
    except InvalidProductRequest as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    item = result.item
    await broadcast_inventory_update(
        inventory_item_id=cast(UUID, item.id),
        action="created",
        current_quantity=cast(Decimal, item.current_quantity),
        status=str(item.status),
        product_name=item.product_name,
    )
    product_id = cast(UUID, item.product_master_id)
    # Built first: a failure inside the hook below rolls the session back, which
    # expires `item`.
    response = InventoryItemResponse.model_validate(item)
    # The bought thing comes off the shopping list (CL2) - `min_stock` decides.
    await min_stock.after_stock_increase(db, [product_id])
    if result.product_created:
        schedule_estimates(background_tasks, [product_id])
    return response


@router.patch("/{item_id}", response_model=InventoryItemUpdateResponse)
async def update_inventory_item(
    item_id: UUID,
    item_update: InventoryItemUpdate,
    db: AsyncSession = Depends(get_db),
) -> InventoryItemUpdateResponse:
    """Update an inventory item.

    An item that has been thrown away is frozen: it answers 409 rather than quietly walking
    back into the kitchen (H23). Sending it an active status is how to bring it back.
    """
    try:
        async with handle_integrity_errors():
            result = await update_item(db, item_id, item_update)
    except ItemFrozen as exc:
        raise coded_error(
            status.HTTP_409_CONFLICT, str(exc), ErrorCode.ITEM_DISCARDED
        ) from exc
    item = result.item
    if not item:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Inventory item with ID '{item_id}' not found",
            ErrorCode.NOT_FOUND,
        )

    await broadcast_inventory_update(
        inventory_item_id=item.id,
        action="updated",
        current_quantity=item.current_quantity,
        status=item.status,
        product_name=item.product_name,
    )
    # A date set by hand may have taught the product a shelf life (Q24), moving its items
    # dated from the shelf life (`expiry_source='calculated'`) with it
    await _announce_moved(result.moved, item.product_name)

    # F1: a discard, or a quantity corrected down, lowers active stock exactly as a
    # consume does - the crud layer only reports which product (never calling
    # `app.services` itself); this is where the same auto-add check a consume runs.
    if result.lowered_product_id is not None:
        await min_stock.after_stock_decrease(db, result.lowered_product_id)

    response = InventoryItemUpdateResponse.model_validate(item)
    learned = result.learned
    if learned is not None:
        # CL7: every open screen shows the product's new shelf life at once, and the
        # answer tells the cook what the edit taught
        await broadcast_product_update(
            product_id=learned.product_id,
            action="updated",
            product_name=item.product_name,
        )
        response.learned_shelf_life = LearnedShelfLifeResponse(
            product_id=learned.product_id,
            old_days=learned.old_days,
            new_days=learned.new_days,
        )
    return response


async def _announce_moved(
    items: list[MovedInventoryItem], product_name: str | None
) -> None:
    """Tell every open iPad that these items now expire on a different day."""
    for moved in items:
        await broadcast_inventory_update(
            inventory_item_id=moved.id,
            action="updated",
            current_quantity=moved.current_quantity,
            status=moved.status,
            product_name=product_name,
        )


async def _move_many(
    db: AsyncSession, ids: list[UUID], event: ItemEvent
) -> BulkItemsResponse:
    """Run a bulk move and tell every open iPad about each row that changed."""
    result = await crud_inventory.move_many(db, ids, event)

    # One message per item, as every other multi-item operation here does. `DELETE
    # /shopping/purchased/all` is the one bulk route that broadcasts nothing, and the other
    # screens never learn of it; that is a bug, not a convention.
    for item in result.changed:
        await broadcast_inventory_update(
            inventory_item_id=item.id,
            action="updated",
            current_quantity=item.current_quantity,
            status=item.status,
        )

    # F1: once per distinct product this batch discarded (never a restore, which cannot
    # lower stock), the same auto-add check a consume runs. The crud layer only reports
    # which products (never calling `app.services` itself).
    for product_id in result.lowered_products:
        await min_stock.after_stock_decrease(db, product_id)

    return BulkItemsResponse(
        changed=len(result.changed), refused=result.refused, missing=result.missing
    )


@router.post("/discard", response_model=BulkItemsResponse)
async def discard_inventory_items(
    request: BulkItemsRequest,
    db: AsyncSession = Depends(get_db),
) -> BulkItemsResponse:
    """Throw several items away at once - the shelf of expired food, in one tap.

    One transaction, so the shelf is cleared or it is not; a `PATCH` each would be one
    transaction per item and a failure half way would leave no way to tell what happened.

    Each item goes through the same transition a single discard does, so the waste log gets
    exactly one row per item at its remaining quantity. An item already in the bin is counted
    as `refused` rather than failing the request.

    Returns:
        - 200: Counters. `changed + refused + missing` is the number of ids sent.
    """
    async with handle_integrity_errors():
        return await _move_many(db, request.ids, ItemEvent.DISCARD)


@router.post("/restore", response_model=BulkItemsResponse)
async def restore_inventory_items(
    request: BulkItemsRequest,
    db: AsyncSession = Depends(get_db),
) -> BulkItemsResponse:
    """Take several items back out of the bin - the undo for a clear.

    The mirror of discard, and the reason clearing a shelf is safe to offer at all. Items come
    back `opened`, or `empty` when nothing was left: never `sealed`, because they were in the
    bin (H23).

    Returns:
        - 200: Counters, shaped as discard's.
    """
    async with handle_integrity_errors():
        return await _move_many(db, request.ids, ItemEvent.RESTORE)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_inventory_item(
    item_id: UUID, db: AsyncSession = Depends(get_db)
) -> None:
    """Delete an inventory item."""
    # Get item before deletion for broadcast (product relationship is eager-loaded)
    item = await crud_inventory.get_inventory_item(db, item_id)

    if not item:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Inventory item with ID '{item_id}' not found",
            ErrorCode.NOT_FOUND,
        )

    product_name = item.product_name
    async with handle_integrity_errors():
        await crud_inventory.delete_inventory_item(db, item_id)
    await broadcast_inventory_update(
        inventory_item_id=item_id, action="deleted", product_name=product_name
    )


@router.post("/{item_id}/consume", response_model=InventoryItemResponse)
async def consume_inventory_item(
    item_id: UUID,
    consume_request: ConsumeRequest,
    db: AsyncSession = Depends(get_db),
) -> InventoryItemResponse:
    """Consume/reduce quantity from an inventory item.

    Returns:
        - 200: Consumed; the body is the item as it now stands.
        - 400: More than is there, an amount that rounds to nothing, or a unit that is not
          the same kind of measure as the item's.
        - 404: No such item.
        - 409: The item has been thrown away (H23).
    """
    try:
        async with handle_integrity_errors():
            item = await crud_inventory.consume_inventory_item(
                db, item_id, consume_request.quantity, consume_request.unit
            )
        if not item:
            raise coded_error(
                status.HTTP_404_NOT_FOUND,
                f"Inventory item with ID '{item_id}' not found",
                ErrorCode.NOT_FOUND,
            )

        await broadcast_inventory_update(
            inventory_item_id=item.id,
            action="consumed",
            current_quantity=item.current_quantity,
            status=item.status,
            product_name=item.product_name,
        )
        # Any: the models declare untyped `Column`s, which mypy reads as Column[...], not
        # values.
        product_id: Any = item.product_master_id
        await min_stock.after_stock_decrease(db, product_id)

        return item
    except ItemFrozen as exc:
        raise coded_error(
            status.HTTP_409_CONFLICT, str(exc), ErrorCode.ITEM_DISCARDED
        ) from exc
    except crud_inventory.InsufficientStock as exc:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST, str(exc), ErrorCode.INSUFFICIENT_STOCK
        ) from exc
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
