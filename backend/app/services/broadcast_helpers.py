"""Helper functions for broadcasting real-time updates via Redis."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

import redis.asyncio as redis

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Redis client for publishing (separate from listener)
_redis_client = None


async def get_redis_client() -> redis.Redis:
    """Get or create Redis client for publishing."""
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(
            f"redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}"
        )
    return _redis_client


async def close_redis_client() -> None:
    """Close the broadcast Redis client. Called once during app shutdown."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


def _serialize_value(value: Any) -> Any:
    """Serialize values for JSON encoding.

    Args:
        value: Value to serialize.

    Returns:
        JSON-serializable value.
    """
    if isinstance(value, UUID | Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _build_message(
    message_type: Literal[
        "receipt_status",
        "inventory_update",
        "shopping_list_update",
        "product_update",
        "category_update",
        "recipe_update",
    ],
    entity_id: UUID | str,
    data: dict[str, Any],
) -> dict[str, Any]:
    """Build standardized message structure.

    Args:
        message_type: Type of message. A page that does not know a type ignores it.
        entity_id: Id of the entity: a UUID, or a category's own text id.
        data: Type-specific payload data.

    Returns:
        Standardized message dictionary.
    """
    return {
        "type": message_type,
        "timestamp": datetime.now(UTC).isoformat(),
        "entity_id": str(entity_id),
        "data": {k: _serialize_value(v) for k, v in data.items()},
    }


async def publish_message(message: dict[str, Any]) -> None:
    """Publish message to Redis updates channel.

    Args:
        message: Message dictionary to publish.
    """
    try:
        redis_client = await get_redis_client()
        message_json = json.dumps(message)
        await redis_client.publish("updates", message_json)

        logger.info(
            "message_published",
            extra={
                "message_type": message.get("type"),
                "entity_id": message.get("entity_id"),
            },
        )
    except Exception as e:
        logger.error(
            "message_publish_failed",
            extra={"error": str(e), "message_type": message.get("type")},
            exc_info=True,
        )


async def broadcast_receipt_status(
    receipt_id: UUID,
    status: Literal[
        "uploaded", "queued", "processing", "completed", "failed", "confirmed"
    ],
    items_extracted: int = 0,
    items_matched: int = 0,
    error: str | None = None,
) -> None:
    """Broadcast receipt processing status update.

    Args:
        receipt_id: Receipt UUID.
        status: Processing status.
        items_extracted: Number of items extracted from receipt.
        items_matched: Number of items matched to products.
        error: Error message if status is "failed".
    """
    message = _build_message(
        message_type="receipt_status",
        entity_id=receipt_id,
        data={
            "receipt_id": receipt_id,
            "status": status,
            "items_extracted": items_extracted,
            "items_matched": items_matched,
            "error": error,
        },
    )
    await publish_message(message)


async def broadcast_inventory_update(
    inventory_item_id: UUID,
    action: Literal["created", "updated", "consumed", "deleted"],
    current_quantity: Decimal | None = None,
    status: str | None = None,
    product_name: str | None = None,
) -> None:
    """Broadcast inventory item update.

    Args:
        inventory_item_id: Inventory item UUID.
        action: Type of action performed.
        current_quantity: Current quantity (if applicable).
        status: Item status (if applicable).
        product_name: Product name for display purposes.
    """
    message = _build_message(
        message_type="inventory_update",
        entity_id=inventory_item_id,
        data={
            "inventory_item_id": inventory_item_id,
            "action": action,
            "current_quantity": current_quantity,
            "status": status,
            "product_name": product_name,
        },
    )
    await publish_message(message)


async def broadcast_scanner_action(
    action: Literal[
        "product_created_and_added", "inventory_added", "inventory_consumed", "lookup"
    ],
    barcode: str,
    product_name: str,
    station_id: str | None,
    mode: str,
    quantity: Decimal | None = None,
    unit: str | None = None,
    entity_id: UUID | None = None,
) -> None:
    """Broadcast scanner action to all connected clients.

    Args:
        action: Type of scanner action performed.
        barcode: Scanned barcode.
        product_name: Name of the product.
        station_id: Scanning station ID (None for global/iPad).
        mode: Scanning mode (add, consume, lookup).
        quantity: Quantity involved (if applicable).
        unit: Unit of measurement (if applicable).
        entity_id: Inventory item UUID (if applicable).
    """
    message = {
        "type": "scanner_action",
        "timestamp": datetime.now(UTC).isoformat(),
        "entity_id": str(entity_id) if entity_id else None,
        "data": {
            k: _serialize_value(v)
            for k, v in {
                "action": action,
                "barcode": barcode,
                "product_name": product_name,
                "station_id": station_id,
                "mode": mode,
                "quantity": quantity,
                "unit": unit,
            }.items()
        },
    }
    await publish_message(message)


async def broadcast_shopping_list_update(
    shopping_list_item_id: UUID,
    action: Literal["created", "updated", "purchased", "deleted"],
    name: str | None = None,
    quantity: Decimal | None = None,
    unit: str | None = None,
    priority: str | None = None,
    is_purchased: bool | None = None,
) -> None:
    """Broadcast shopping list item update.

    Args:
        shopping_list_item_id: Shopping list item UUID.
        action: Type of action performed.
        name: Item name for display purposes.
        quantity: Item quantity (if applicable).
        unit: Item unit (if applicable).
        priority: Item priority (if applicable).
        is_purchased: Purchase status (if applicable).
    """
    message = _build_message(
        message_type="shopping_list_update",
        entity_id=shopping_list_item_id,
        data={
            "shopping_list_item_id": shopping_list_item_id,
            "action": action,
            "name": name,
            "quantity": quantity,
            "unit": unit,
            "priority": priority,
            "is_purchased": is_purchased,
        },
    )
    await publish_message(message)


async def broadcast_product_update(
    product_id: UUID,
    action: Literal[
        "created",
        "updated",
        "deleted",
        "name_forgotten",
        "alias_forgotten",
        "icon_updated",
        "icon_marked",
        "icon_unmarked",
    ],
    product_name: str | None = None,
) -> None:
    """Broadcast a change to a product or the names that resolve to it (H52).

    The iPad picks what to refresh from ``action`` (``frontend/hooks/useLiveUpdates.ts``):
    products always, stock and icon marks only where the action can change them (LU2).
    """
    message = _build_message(
        message_type="product_update",
        entity_id=product_id,
        data={
            "product_id": product_id,
            "action": action,
            "product_name": product_name,
        },
    )
    await publish_message(message)


async def broadcast_category_update(
    category_id: str,
    action: Literal["created", "updated", "deleted"],
) -> None:
    """Broadcast a change to a category (LU2): its name and icon are on every stock row.

    Args:
        category_id: The category's id, e.g. "dairy".
        action: Type of action performed.
    """
    message = _build_message(
        message_type="category_update",
        entity_id=category_id,
        data={"category_id": category_id, "action": action},
    )
    await publish_message(message)


async def broadcast_recipe_update(
    recipe_id: UUID,
    action: Literal["created", "updated", "deleted"],
    recipe_name: str | None = None,
) -> None:
    """Broadcast a change to a recipe (RC1).

    Args:
        recipe_id: Recipe UUID.
        action: Type of action performed.
        recipe_name: Recipe name for display purposes.
    """
    message = _build_message(
        message_type="recipe_update",
        entity_id=recipe_id,
        data={
            "recipe_id": recipe_id,
            "action": action,
            "recipe_name": recipe_name,
        },
    )
    await publish_message(message)
