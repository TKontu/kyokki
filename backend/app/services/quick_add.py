"""Quick add: stock added by hand from the iPad in one transaction (MVP-S3)."""

from dataclasses import dataclass, field
from datetime import date
from typing import cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.crud import inventory_item as crud_inventory
from app.crud.product_master import MovedInventoryItem
from app.domain.product_names import normalize_product_name
from app.models.inventory_item import InventoryItem
from app.schemas.inventory_item import QuickAddRequest
from app.services.broadcast_helpers import broadcast_inventory_update
from app.services.generic_products import ProductResolver, build_inventory_item
from app.services.shelf_life_learning import learn_from_item, lock_product

logger = get_logger(__name__)


@dataclass(frozen=True)
class QuickAddResult:
    item: InventoryItem
    product_created: bool
    #: The product's other items a typed date moved (Q24), already announced.
    moved: list[MovedInventoryItem] = field(default_factory=list)


async def quick_add(db: AsyncSession, request: QuickAddRequest) -> QuickAddResult:
    """Find or create the generic product and add a sealed inventory item for it.

    A typed expiry date is the cook's statement of how long this pack keeps, so the product
    learns from it in the same transaction (Q24). What it learns follows the rule in
    `shelf_life_learning` - the most recent of one or two dates, the median of the last five
    from three on - not necessarily the number just typed. A date typed for the freezer, or
    one on or before the purchase date, teaches nothing. The product's items dated from its
    shelf life (`expiry_source='calculated'`) move with it. Those moves are broadcast here,
    after the commit, because both routes that add stock - quick add and the agents' stock
    add, which wraps this - answer with the new item alone.

    Raises:
        InvalidProductRequest: unknown product, or a new product without a valid category.
    """
    try:
        resolver = ProductResolver(db)
        product, created = await resolver.resolve(
            product_id=request.product_id,
            name=request.name,
            category=request.category,
            unit=request.unit,
            quantity=request.quantity,
        )
        if request.expiry_date is not None:
            # The product before the item: the insert takes a key-share lock on it, and
            # learning then needs it for update (see `lock_product`)
            await lock_product(db, cast(UUID, product.id))
        item = build_inventory_item(
            product,
            quantity=request.quantity,
            unit=request.unit,
            purchase_date=request.purchase_date or date.today(),
            expiry_date=request.expiry_date,
            location=request.location,
            frozen_days=await resolver.frozen_days(product, request.location),
            # CL8 provenance: joined by an exact name key or the given id, or new.
            join_source="created" if created else "quick_add",
            join_key=normalize_product_name(request.name) or None,
        )
        db.add(item)
        moved: list[MovedInventoryItem] = []
        if request.expiry_date is not None:
            moved = await learn_from_item(db, item)
        await db.commit()
        # Reload with the product so the response has product and category names
        loaded = await crud_inventory.get_inventory_item(db, cast(UUID, item.id))
    except BaseException:
        await db.rollback()
        raise

    logger.info(
        "Quick add",
        extra={
            "inventory_item_id": str(item.id),
            "product_id": str(product.id),
            "product_created": created,
            "moved": len(moved),
        },
    )
    for sibling in moved:
        await broadcast_inventory_update(
            inventory_item_id=sibling.id,
            action="updated",
            current_quantity=sibling.current_quantity,
            status=str(sibling.status),
            product_name=str(product.canonical_name),
        )
    return QuickAddResult(
        item=cast(InventoryItem, loaded), product_created=created, moved=moved
    )
