"""API endpoints for Product CRUD operations."""

from typing import Any, Literal, cast
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.endpoints.stock import IdempotencyKeyHeader, claim_request, replayed
from app.api.errors import AgentError, ErrorCode, coded_error, gpu_queue_error
from app.api.exceptions import handle_integrity_errors, reference_conflict_detail
from app.core.config import settings
from app.crud import product_master as crud_product
from app.crud import store_product_alias as crud_alias
from app.crud.product_master import MovedInventoryItem
from app.crud.product_name import (
    CanonicalName,
    UnknownName,
    forget_product_name,
    names_for_product,
)
from app.db.session import get_db
from app.schemas.product_master import (
    CatalogEstimateChange,
    CatalogEstimateResponse,
    EmojiReferenceEntry,
    IconRedrawRequest,
    ProductEmojiRequest,
    ProductMasterCreate,
    ProductMasterResponse,
    ProductMasterUpdate,
    ProductMergeRequest,
    ProductMergeResponse,
)
from app.schemas.product_names import (
    PrintedNameEntry,
    ProductNameEntry,
    ProductNamesResponse,
)
from app.schemas.product_split import (
    ExistingTarget,
    MovedKey,
    ProductSource,
    ProductSourcesResponse,
    SourceShelfLife,
    SplitRequest,
    SplitResponse,
    UndoSplitResponse,
)
from app.schemas.stock import ResolveResponse, TeachNameRequest
from app.services import display_names, product_emoji, product_icons, product_lookup
from app.services.broadcast_helpers import (
    broadcast_inventory_update,
    broadcast_product_update,
)
from app.services.catalog_estimates import refresh_catalog_shelf_lives
from app.services.expiry_recompute import recompute_expiry_for_product
from app.services.gpuqueue import GpuQueueError
from app.services.llm_extractor import LLMExtractionError
from app.services.off_service import (
    OffApiError,
    OffProductNotFoundError,
    enrich_product_from_off,
)
from app.services.product_lookup import NameTaken, ProductNotFound
from app.services.product_merge import (
    MergeIntoItself,
    UnknownProduct,
    merge_products,
)
from app.services.product_split import (
    InvalidSplit,
    NameExists,
    NewProduct,
    StaleReassignment,
    UnknownReassignment,
    product_sources,
    split_items,
    undo_split,
)
from app.services.product_split import UnknownProduct as SplitUnknownProduct
from app.services.shelf_life_on_create import schedule_estimates

router = APIRouter()

TEACH_ROUTE = "POST /api/products/{product_id}/names"


@router.get("", response_model=list[ProductMasterResponse])
async def list_products(
    search: str | None = Query(
        None,
        description=(
            "Search by any of a product's names: canonical, learned or display, "
            "ignoring case"
        ),
    ),
    emoji_match: str | None = Query(
        None,
        description=(
            "Filter by emoji_match (Q18 build), e.g. `proposed` for the review list"
        ),
    ),
    db: AsyncSession = Depends(get_db),
) -> list[ProductMasterResponse]:
    """Get all products with optional search filter."""
    products = await crud_product.get_products(
        db, search=search, emoji_match=emoji_match
    )
    return products


# Declared before `/{product_id}`, for the same reason as `/resolve` above.
@router.get("/languages", response_model=list[str])
async def list_display_languages() -> list[str]:
    """The display-language codes a product's `display_names` may carry (Post-MVP frontier
    item 13), e.g. `["fi"]`. English is not among them - it is always `canonical_name`.
    """
    return list(display_names.SUPPORTED_LANGUAGES)


# Declared before `/{product_id}`, for the same reason as `/resolve` above.
@router.get("/emoji/reference", response_model=list[EmojiReferenceEntry])
async def list_emoji_reference() -> list[EmojiReferenceEntry]:
    """The pickable emoji (Q18 build): every product's tile and the edit sheet's picker."""
    return [
        EmojiReferenceEntry(emoji=entry["e"], name=entry["name"])
        for entry in product_emoji.load_reference()
    ]


@router.get("/barcode/{barcode}", response_model=ProductMasterResponse)
async def lookup_by_barcode(
    barcode: str, db: AsyncSession = Depends(get_db)
) -> ProductMasterResponse:
    """Lookup a product by barcode/OFF product ID."""
    product = await crud_product.get_product_by_barcode(db, barcode)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with barcode '{barcode}' not found",
        )
    return product


# Declared before `/{product_id}`, which would otherwise take "resolve" for an id and answer 422
@router.get("/resolve", response_model=ResolveResponse)
async def resolve_product_name(
    name: str = Query(..., min_length=1, description="The name to resolve"),
    db: AsyncSession = Depends(get_db),
) -> ResolveResponse:
    """Which product a name means (AG2): an exact hit only, never a guess.

    `match` is set only when the name is a product's canonical or learned name. `candidates`
    are the products most like it, to choose from; `suggestion` is the normalised name to
    create when nothing matched.
    """
    return await product_lookup.resolve(db, name)


# Declared before every `/{product_id}/...` route, so no path parameter can take
# "reassignments" for a product id (CL8).
@router.post("/reassignments/{reassignment_id}/undo", response_model=UndoSplitResponse)
async def undo_product_split(
    reassignment_id: UUID, db: AsyncSession = Depends(get_db)
) -> UndoSplitResponse:
    """Reverse a split exactly (CL8): items, their history and keys go back, and a product
    the split created is deleted if nothing else refers to it.

    Returns:
        - 200: Undone.
        - 404: No such split.
        - 409 `{"code": "stale"}`: already undone, or a moved item has changed product.
    """
    try:
        async with handle_integrity_errors():
            result = await undo_split(db, reassignment_id)
    except UnknownReassignment as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except StaleReassignment as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail={"code": "stale"}
        ) from exc
    return UndoSplitResponse(
        reassignment_id=result.reassignment_id,
        restored_item_ids=result.restored_item_ids,
    )


@router.get("/{product_id}", response_model=ProductMasterResponse)
async def get_product(
    product_id: UUID, db: AsyncSession = Depends(get_db)
) -> ProductMasterResponse:
    """Get a specific product by ID."""
    product = await crud_product.get_product(db, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID '{product_id}' not found",
        )
    return product


@router.post(
    "", response_model=ProductMasterResponse, status_code=status.HTTP_201_CREATED
)
async def create_product(
    product: ProductMasterCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> ProductMasterResponse:
    """Create a new product.

    Its shelf life is one somebody typed, so it is stored as the cook's (Q19) and no
    estimate is scheduled: no estimate path may replace it. Its icon is generated in the
    background (Q18-G2), like every other new food product's, once it is on the gap list.
    Its Finnish display name is proposed the same way (Post-MVP frontier item 13, F4
    review): the cook typed the English name here, not a Finnish one, so this path needs
    its own call too, same as the icon - neither goes through `schedule_estimates`,
    which this endpoint never calls, since the cook's own shelf life must never be
    re-estimated.
    """
    async with handle_integrity_errors():
        created = await crud_product.create_product(db, product)
    product_icons.schedule_icons(background_tasks, [UUID(str(created.id))])
    display_names.schedule_display_names(background_tasks, [UUID(str(created.id))])
    await broadcast_product_update(
        UUID(str(created.id)), action="created", product_name=product.canonical_name
    )
    return created


@router.patch("/{product_id}", response_model=ProductMasterResponse)
async def update_product(
    product_id: UUID,
    product_update: ProductMasterUpdate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> ProductMasterResponse:
    """Update a product.

    Correcting a shelf life moves the stock that was dated by the old one (Q12): a date
    the cook typed is left alone, and so is anything already gone from the kitchen.
    A manual edit never schedules icon or model work, no matter what changed, including
    a rename (operator ruling 2026-10-09: that is bad design): icons and Finnish display
    names are proposed only for new products (Q18-G2, Post-MVP frontier item 13) or via
    an explicit UI action (Regenerate).

    Returns:
        - 400: a `display_names` entry (Post-MVP frontier item 13) is over 100
          characters (F2 review).
    """
    try:
        async with handle_integrity_errors():
            product = await crud_product.update_product(db, product_id, product_update)
    except crud_product.DisplayNameTooLong as exc:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST, str(exc), ErrorCode.NAME_TOO_LONG
        ) from exc
    if not product:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Product with ID '{product_id}' not found",
            ErrorCode.NOT_FOUND,
        )

    changed = product_update.model_dump(exclude_unset=True)
    if "default_shelf_life_days" in changed or "category" in changed:
        moved = await recompute_expiry_for_product(db, product)
        await db.commit()
        await _announce(moved, str(product.canonical_name))

    await broadcast_product_update(
        product_id, action="updated", product_name=str(product.canonical_name)
    )
    return product


# No clash with `GET /{product_id}` above: that path has one segment, this one two.
@router.get(
    "/{product_id}/icon.png",
    response_class=Response,
    responses={
        200: {"content": {"image/png": {}}, "description": "The generated icon"},
        304: {"description": "The copy the client has is current"},
        404: {"description": "No generated icon: show the emoji or category emoji"},
    },
)
async def get_product_icon(
    product_id: UUID,
    if_none_match: str | None = Header(None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The product's generated icon (Q18-G2), for an `<img src>`; 404 when it has none.

    The served bytes are exactly the stored image, nothing path- or user-supplied. Cached by
    its version: the iPad asks for `?v=<icon_version>`, so a Regenerate is a new URL.
    """
    stored = await product_icons.stored_icon(db, product_id)
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This product has no generated icon",
        )
    image, updated_at = stored
    etag = f'"{int(updated_at.timestamp())}"'
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=86400",
        "ETag": etag,
    }
    if if_none_match == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(content=image, media_type="image/png", headers=headers)


@router.post(
    "/{product_id}/icon",
    response_model=ProductMasterResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def redraw_product_icon(
    product_id: UUID,
    background_tasks: BackgroundTasks,
    request: IconRedrawRequest | None = Body(None),
    db: AsyncSession = Depends(get_db),
) -> ProductMasterResponse:
    """Regenerate the product's icon (Q18-G2), optionally with a hint from the cook.

    Always a new random seed, so a Regenerate never reproduces the same image. Answers at
    once with `icon_status: pending`; the render lands in the background, a few seconds to a
    few minutes later. Any earlier image stays on the tile until then, and stays if the new
    one fails.

    Returns:
        - 404: no such product.
        - 409: generation is not configured (`COMFYUI_BASE_URL` is empty), or the product
          shows an exact or cook emoji (F5: that image could never show; clear the emoji
          first). Allowed on a `cleared` product - it un-clears.
    """
    if not settings.COMFYUI_BASE_URL:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "Icon generation is not configured on this server",
            ErrorCode.ICON_GENERATION_OFF,
        )
    try:
        async with handle_integrity_errors():
            product = await product_icons.request_redraw(db, product_id)
    except product_icons.EmojiAlreadyShown as exc:
        raise coded_error(
            status.HTTP_409_CONFLICT, str(exc), ErrorCode.EMOJI_ALREADY_SHOWN
        ) from exc
    if product is None:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Product with ID '{product_id}' not found",
            ErrorCode.NOT_FOUND,
        )
    hint = request.hint if request else None
    product_icons.schedule_icons(background_tasks, [product_id], hint)
    await broadcast_product_update(
        product_id, action="icon_updated", product_name=str(product.canonical_name)
    )
    return product


@router.delete("/{product_id}/icon", response_model=ProductMasterResponse)
async def clear_product_icon(
    product_id: UUID, db: AsyncSession = Depends(get_db)
) -> ProductMasterResponse:
    """Use the category emoji instead of a generated image (Q18-G2). Only Regenerate makes
    another one."""
    async with handle_integrity_errors():
        product = await product_icons.clear_icon(db, product_id)
    if product is None:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Product with ID '{product_id}' not found",
            ErrorCode.NOT_FOUND,
        )
    await broadcast_product_update(
        product_id, action="icon_updated", product_name=str(product.canonical_name)
    )
    return product


@router.put("/{product_id}/emoji", response_model=ProductMasterResponse)
async def set_product_emoji(
    product_id: UUID,
    request: ProductEmojiRequest,
    db: AsyncSession = Depends(get_db),
) -> ProductMasterResponse:
    """The cook's own emoji choice (Q18 build): an emoji sets `cook`, null sets `cleared`.

    Neither the on-create table lookup nor a backfill ever overwrites either state again.

    Returns:
        - 400: `emoji` is not one of `GET /products/emoji/reference`.
        - 404: no such product.
    """
    try:
        async with handle_integrity_errors():
            product = await product_emoji.set_cook_choice(db, product_id, request.emoji)
    except product_emoji.UnknownEmoji as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    if product is None:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Product with ID '{product_id}' not found",
            ErrorCode.NOT_FOUND,
        )
    await broadcast_product_update(
        product_id, action="icon_updated", product_name=str(product.canonical_name)
    )
    return product


@router.post("/{product_id}/emoji/confirm", response_model=ProductMasterResponse)
async def confirm_product_emoji(
    product_id: UUID, db: AsyncSession = Depends(get_db)
) -> ProductMasterResponse:
    """Confirm the model's proposal (Q18 build): it becomes `exact` and shows on the tile.

    The generic name is learned, so the same name is never proposed again.

    Returns:
        - 404: no such product.
        - 409: the product's emoji is not `proposed`.
    """
    try:
        async with handle_integrity_errors():
            product = await product_emoji.confirm(db, product_id)
    except product_emoji.NotProposed as exc:
        raise coded_error(
            status.HTTP_409_CONFLICT, str(exc), ErrorCode.EMOJI_NOT_PROPOSED
        ) from exc
    if product is None:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Product with ID '{product_id}' not found",
            ErrorCode.NOT_FOUND,
        )
    await broadcast_product_update(
        product_id, action="icon_updated", product_name=str(product.canonical_name)
    )
    return product


@router.post("/{product_id}/emoji/reject", response_model=ProductMasterResponse)
async def reject_product_emoji(
    product_id: UUID, db: AsyncSession = Depends(get_db)
) -> ProductMasterResponse:
    """Reject the model's proposal (Q18 build): it becomes `none`, on the gap list.

    Returns:
        - 404: no such product.
        - 409: the product's emoji is not `proposed`.
    """
    try:
        async with handle_integrity_errors():
            product = await product_emoji.reject(db, product_id)
    except product_emoji.NotProposed as exc:
        raise coded_error(
            status.HTTP_409_CONFLICT, str(exc), ErrorCode.EMOJI_NOT_PROPOSED
        ) from exc
    if product is None:
        raise coded_error(
            status.HTTP_404_NOT_FOUND,
            f"Product with ID '{product_id}' not found",
            ErrorCode.NOT_FOUND,
        )
    await broadcast_product_update(
        product_id, action="icon_updated", product_name=str(product.canonical_name)
    )
    return product


@router.get("/{product_id}/names", response_model=ProductNamesResponse)
async def list_product_names(
    product_id: UUID, db: AsyncSession = Depends(get_db)
) -> ProductNamesResponse:
    """The names and printed receipt names that resolve to this product (H52)."""
    product = await crud_product.get_product(db, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID '{product_id}' not found",
        )
    names = await names_for_product(db, product_id)
    aliases = await crud_alias.aliases_for_product(db, product_id)
    return ProductNamesResponse(
        names=[_name_entry(row) for row in names],
        printed=[_printed_entry(alias) for alias in aliases],
    )


@router.post(
    "/{product_id}/names",
    response_model=ProductNameEntry,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": ProductNameEntry, "description": "Already its name"}},
)
async def teach_name(
    product_id: UUID,
    body: TeachNameRequest,
    idempotency_key: str | None = IdempotencyKeyHeader,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Teach a product a name, as the cook's word (AG2). 201 learned, 200 already its name.

    Errors: 404 `not_found` (no such product), 409 `conflict` (the name already means
    another product - merge them instead - or the Idempotency-Key was reused with another
    body).
    """
    claim = claim_request(body, idempotency_key, TEACH_ROUTE, product_id=product_id)
    if (stored := await replayed(db, claim)) is not None:
        return stored
    try:
        async with handle_integrity_errors():
            taught = await product_lookup.teach_name(
                db, product_id, body.name, claim=claim
            )
    except ProductNotFound as exc:
        raise AgentError("not_found", str(exc)) from exc
    except NameTaken as exc:
        raise AgentError(
            "conflict",
            str(exc),
            product_id=str(exc.owner_id),
            product_name=exc.owner_name,
        ) from exc

    if taught.created:
        await broadcast_product_update(product_id, action="updated")
    return JSONResponse(
        content=taught.entry.model_dump(mode="json"), status_code=taught.status_code
    )


@router.delete("/{product_id}/names/{name_id}", status_code=status.HTTP_204_NO_CONTENT)
async def forget_name(
    product_id: UUID, name_id: UUID, db: AsyncSession = Depends(get_db)
) -> None:
    """Stop a learned name meaning this product. The canonical name answers 409."""
    try:
        async with handle_integrity_errors():
            await forget_product_name(db, product_id, name_id)
    except UnknownName:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This product has no such name",
        ) from None
    except CanonicalName:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A product's own name cannot be removed; rename the product instead",
        ) from None
    await broadcast_product_update(product_id, action="name_forgotten")


@router.delete(
    "/{product_id}/aliases/{alias_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def forget_printed_name(
    product_id: UUID, alias_id: UUID, db: AsyncSession = Depends(get_db)
) -> None:
    """Stop a printed receipt name resolving to this product (H52)."""
    async with handle_integrity_errors():
        deleted = await crud_alias.delete_alias(db, product_id, alias_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This product has no such printed name",
        )
    await broadcast_product_update(product_id, action="alias_forgotten")


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(product_id: UUID, db: AsyncSession = Depends(get_db)) -> None:
    """Delete a product, unless something still refers to it.

    Confirming a receipt writes a store_product_alias row per product, so a
    product that has ever been bought has a reference and answers 409 rather
    than the 500 it used to. H22 decides which of those should cascade instead.
    """
    references = await crud_product.references_to_product(db, product_id)
    if references:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            reference_conflict_detail(references),
            ErrorCode.STILL_IN_USE,
        )

    async with handle_integrity_errors():
        deleted = await crud_product.delete_product(db, product_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID '{product_id}' not found",
        )
    await broadcast_product_update(product_id, action="deleted")


def _name_entry(row: Any) -> ProductNameEntry:
    """A `product_name` row as the editor lists it; `Any` for the Column-typed model."""
    return ProductNameEntry(
        id=row.id,
        name=row.name,
        source=row.source,
        removable=row.source != "canonical",
    )


def _printed_entry(alias: Any) -> PrintedNameEntry:
    """A `store_product_alias` row as the editor lists it."""
    return PrintedNameEntry(
        id=alias.id,
        store_chain=alias.store_chain,
        receipt_name=alias.receipt_name,
        source=alias.source,
        verified=alias.manually_verified,
        occurrence_count=alias.occurrence_count,
        last_seen=alias.last_seen,
    )


async def _announce(items: list[MovedInventoryItem], product_name: str) -> None:
    """Tell every open iPad that these items now expire on a different day (Q12)."""
    for item in items:
        await broadcast_inventory_update(
            inventory_item_id=item.id,
            action="updated",
            current_quantity=item.current_quantity,
            status=item.status,
            product_name=product_name,
        )


@router.post("/estimate", response_model=CatalogEstimateResponse)
async def estimate_catalog_shelf_lives(
    apply: bool = Query(
        False,
        description="Write the changes. Omit for a dry run, which is the default.",
    ),
    scope: Literal["guesses", "all"] = Query(
        "guesses",
        description=(
            "`guesses`: only category placeholders. `all`: every product whose shelf "
            "life the cook did not set, earlier model answers included."
        ),
    ),
    db: AsyncSession = Depends(get_db),
) -> CatalogEstimateResponse:
    """Re-estimate the shelf lives nobody ever chose (Q11), or all but the cook's (Q19).

    `default_shelf_life_days` is NOT NULL, so creating a product had to invent a
    number and took its category's blanket figure. With `scope=guesses` (the default)
    those placeholders are the only candidates, and one the model already estimated is
    left alone. `scope=all` re-asks about the model's answers too - "Re-estimate all
    (keeps yours)" on the products page, for after the estimator was recalibrated. A
    shelf life the cook set is never sent to the model in either scope.

    A dry run by default, because this walks the whole catalog in one go. Call it
    again with `apply=true` once the proposed numbers have been looked at.

    Returns:
        - 200: What would change, or what did.
        - 503: The model gateway could not be reached, or answered unusably, or the GPU
          queue is busy or refused the claim (GQ1).
          Nothing is written in that case, including by a partly-finished batch.
    """
    try:
        result = await refresh_catalog_shelf_lives(db, apply=apply, scope=scope)
    except LLMExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Could not estimate shelf lives: {exc}",
        ) from exc
    except GpuQueueError as exc:
        raise gpu_queue_error(exc) from exc

    # Applying changes what every iPad shows, so say so (CLAUDE.md's broadcast rule).
    for item in result.moved:
        await broadcast_inventory_update(
            inventory_item_id=item.id,
            action="updated",
            current_quantity=item.current_quantity,
            status=item.status,
        )

    return CatalogEstimateResponse(
        considered=result.considered,
        answered=result.answered,
        applied=result.applied,
        items_redated=len(result.moved),
        changes=[
            CatalogEstimateChange.model_validate(change, from_attributes=True)
            for change in result.changes
        ],
    )


@router.post("/{product_id}/merge", response_model=ProductMergeResponse)
async def merge_product(
    product_id: UUID,
    request: ProductMergeRequest,
    db: AsyncSession = Depends(get_db),
) -> ProductMergeResponse:
    """Fold a duplicate product into the one it duplicates, and delete it.

    This is the safe answer to "I cannot delete this product": `DELETE
    /products/{id}` refuses with 409 while anything still refers to the row, and
    a merge moves those references to the target instead of destroying them. The
    merged-away name stays a synonym of the target, so it keeps resolving.

    Returns:
        - 200: Merged; the body says what moved and what duplicate rows were dropped.
        - 400: The two ids are the same product.
        - 404: Either product does not exist.
    """
    try:
        async with handle_integrity_errors():
            result = await merge_products(db, product_id, request.target_id)
    except MergeIntoItself as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except UnknownProduct as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    target_name = str(result.target.canonical_name)
    for item in result.inventory_items:
        await broadcast_inventory_update(
            inventory_item_id=item.id,
            action="updated",
            current_quantity=item.current_quantity,
            status=item.status,
            product_name=target_name,
        )

    return ProductMergeResponse(
        source_id=result.source_id,
        source_name=result.source_name,
        target=ProductMasterResponse.model_validate(
            result.target, from_attributes=True
        ),
        moved=result.moved,
        dropped=result.dropped,
    )


@router.get("/{product_id}/sources", response_model=ProductSourcesResponse)
async def list_product_sources(
    product_id: UUID, db: AsyncSession = Depends(get_db)
) -> ProductSourcesResponse:
    """Where this product's items came from, grouped by store chain and printed receipt
    text, plus one group for hand-added items (CL8), newest first - so the cook can move
    a wrongly joined group off it.
    """
    try:
        groups = await product_sources(db, product_id)
    except SplitUnknownProduct as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    return ProductSourcesResponse(
        product_id=product_id,
        sources=[
            ProductSource.model_validate(group, from_attributes=True)
            for group in groups
        ],
    )


@router.post("/{product_id}/split", response_model=SplitResponse)
async def split_product(
    product_id: UUID,
    request: SplitRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> SplitResponse:
    """Move items off this product onto an existing product or a new one (CL8).

    A new product is estimated, drawn and named in the background once this has answered,
    like any other new product. Its name may be one this product only answers to (an old
    name or a synonym): the name then moves to it, whatever `move_keys` says.

    Returns:
        - 200: Split; `reassignment_id` undoes it.
        - 400 `{"code": "invalid", "message": ...}`: no items, an item not on this
          product, the target is this product, an unknown category or an empty name.
        - 404: The product or the target does not exist.
        - 409 `{"code": "name_exists", "product_id": ..., "name": ...}`: the new name
          is this product's own name, or any name of another product.
    """
    if isinstance(request.target, ExistingTarget):
        target_kwargs: dict[str, Any] = {"target_product_id": request.target.product_id}
    else:
        target_kwargs = {
            "new": NewProduct(
                name=request.target.new.name, category=request.target.new.category
            )
        }
    try:
        async with handle_integrity_errors():
            result = await split_items(
                db,
                product_id,
                request.item_ids,
                move_keys=request.move_keys,
                **target_kwargs,
            )
    except SplitUnknownProduct as exc:
        raise coded_error(
            status.HTTP_404_NOT_FOUND, str(exc), ErrorCode.PRODUCT_NOT_FOUND
        ) from exc
    except InvalidSplit as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid", "message": str(exc)},
        ) from exc
    except NameExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "name_exists",
                "product_id": str(exc.product_id),
                "name": exc.name,
            },
        ) from exc

    if result.target_created:
        schedule_estimates(background_tasks, [cast(UUID, result.target.id)])
    return SplitResponse(
        reassignment_id=result.reassignment_id,
        source_product=ProductMasterResponse.model_validate(
            result.source, from_attributes=True
        ),
        target_product=ProductMasterResponse.model_validate(
            result.target, from_attributes=True
        ),
        target_created=result.target_created,
        moved_item_ids=result.moved_item_ids,
        moved_keys=[
            MovedKey.model_validate(key, from_attributes=True)
            for key in result.moved_keys
        ],
        source_shelf_life=SourceShelfLife.model_validate(
            result.source_shelf_life, from_attributes=True
        ),
    )


@router.post("/enrich")
async def enrich_product(
    background_tasks: BackgroundTasks,
    barcode: str = Query(
        ..., description="Product barcode to look up in Open Food Facts"
    ),
    db: AsyncSession = Depends(get_db),
):
    """Enrich product from Open Food Facts API.

    If a product with the barcode already exists, it will be updated.
    Otherwise, a new product will be created with data from OFF.

    Returns:
        - 201: Product created from OFF data
        - 200: Existing product updated with OFF data
        - 404: Product not found in Open Food Facts
        - 503: Open Food Facts API unavailable
    """
    try:
        enriched_data = await enrich_product_from_off(barcode)

        existing = await crud_product.get_product_by_barcode(db, barcode)
        # Read now: the update below changes this same row object
        updated_at = existing.updated_at if existing else None
        async with handle_integrity_errors():
            product, created = await crud_product.enrich_product_from_off_data(
                db, enriched_data
            )

        response_data = ProductMasterResponse.model_validate(
            product, from_attributes=True
        ).model_dump(mode="json")

        # `updated_at` moves only when the row was written: the same answer from Open Food
        # Facts again changes nothing
        if created or (existing and product.updated_at != updated_at):
            await broadcast_product_update(
                UUID(str(product.id)),
                action="created" if created else "updated",
                product_name=str(product.canonical_name),
            )

        if created:
            # A new product gets its icon drawn (Q18), after the response has gone.
            product_icons.schedule_icons(background_tasks, [UUID(str(product.id))])
            return JSONResponse(
                content=response_data, status_code=status.HTTP_201_CREATED
            )
        return JSONResponse(content=response_data, status_code=status.HTTP_200_OK)

    except OffProductNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product {e.barcode} not found in Open Food Facts database",
        ) from e
    except OffApiError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Open Food Facts API unavailable: {str(e)}",
        ) from e
