"""A new product gets its own shelf life soon after it is created (Q19).

Creating a product has to store some number - `default_shelf_life_days` is NOT NULL - so it
takes the category's placeholder, or for a receipt line the extraction model's `sl`. On the
homelab 54 of 65 products still carried the placeholder, and the fridge view went red two days
after the shop. The dedicated estimator (`catalog_estimates`) is the authority on both, so
every path that creates products schedules it once its own transaction has committed:

    quick add, stock add     when the product was new
    receipt confirm          every product the confirm created, in one batched request
    POST /products           never: the cook typed that number

The same call queues each new product's icon (Q18, `product_icons`), its exact emoji (Q18
build, `product_emoji`) and a proposed Finnish display name (Post-MVP frontier item 13,
`services/display_names.py`), after the estimate.

It runs as a FastAPI background task, after the response has gone: the cook never waits for
the model. It opens its own session, because the request's is closed by then, and it never
raises - there is nobody left to raise to. A model that cannot answer leaves the placeholder
where it was, with one warning line, and "Re-estimate" on the products page can try again.

With the GPU queue on (GQ1) the same jobs run as one, `decorate_new_products`: the three that ask
the model share one lease, because the gateway unloads the model between leases, and the icon
takes its own ComfyUI lease after that. What needs no GPU is done before the wait.
"""

from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as app_session
from app.core.logging import get_logger
from app.models.product_master import ProductMaster
from app.services import gpuqueue
from app.services.broadcast_helpers import broadcast_inventory_update
from app.services.catalog_estimates import estimate_products, estimate_seconds
from app.services.display_names import (
    propose_display_names_for_new_products,
    schedule_display_names,
)
from app.services.llm_extractor import LLMExtractionError
from app.services.product_emoji import (
    PROPOSAL_SECONDS,
    apply_known_emoji,
    propose_missing_emoji,
    schedule_emoji,
)
from app.services.product_icons import (
    apply_library_icon,
    draw_icons,
    schedule_icons,
)

logger = get_logger(__name__)


def open_session() -> AbstractAsyncContextManager[AsyncSession]:
    """A session of the task's own. Looked up at call time, so the tests can rebind it."""
    return app_session.AsyncSessionLocal()


def schedule_estimates(
    background_tasks: BackgroundTasks, product_ids: Sequence[UUID]
) -> None:
    """Ask about these new products once the response has been sent. None: nothing.

    Each new product also gets its icon drawn (Q18), its exact emoji looked up or proposed
    (Q18 build), and a Finnish display name proposed (Post-MVP frontier item 13), after the
    estimate: the shelf life dates the food, the icon, the emoji and the display name only
    decorate its tile.
    """
    if product_ids and gpuqueue.enabled():
        background_tasks.add_task(decorate_new_products, list(product_ids))
    elif product_ids:
        background_tasks.add_task(estimate_new_products, list(product_ids))
        schedule_icons(background_tasks, product_ids)
        schedule_emoji(background_tasks, product_ids)
        schedule_display_names(background_tasks, product_ids)


async def decorate_new_products(product_ids: Sequence[UUID]) -> None:
    """Every job a new product needs, in one go, with the GPU queue on (GQ1). Never raises."""
    ids = [str(product_id) for product_id in product_ids]
    missed = await apply_known_emoji(product_ids)
    for product_id in product_ids:
        try:
            await apply_library_icon(product_id)
        except Exception as exc:  # noqa: BLE001 - draw_icons below tries again
            logger.warning(
                "Applying a library icon failed",
                extra={"product_id": str(product_id), "error": repr(exc)},
            )

    # One request per missed emoji, and one for all the display names
    seconds = estimate_seconds(len(ids)) + PROPOSAL_SECONDS * (len(missed) + 1)
    try:
        with gpuqueue.patient():
            async with gpuqueue.lease(
                [gpuqueue.model_claim()], est=seconds, note="new products"
            ):
                await estimate_new_products(product_ids)
                await propose_missing_emoji(missed)
                await propose_display_names_for_new_products(product_ids)
    except gpuqueue.GpuQueueError as exc:
        logger.warning(
            "No GPU for new products; keeping the placeholders",
            extra={"product_ids": ids, "error": str(exc)},
        )
    try:
        await draw_icons(product_ids)
    except Exception as exc:  # noqa: BLE001 - a background task has nobody to raise to
        logger.warning(
            "Drawing new products' icons failed",
            extra={"product_ids": ids, "error": repr(exc)},
        )


async def estimate_new_products(product_ids: Sequence[UUID]) -> None:
    """Estimate and apply these products' shelf lives, then broadcast the stock that moved.

    Never raises. See the module docstring for why and for what schedules it.
    """
    if not product_ids:
        return
    ids = [str(product_id) for product_id in product_ids]
    try:
        # The lease first: a session opened before it would hold a pooled connection for
        # as long as the GPU is busy (GQ1)
        with gpuqueue.patient():
            async with (
                gpuqueue.lease(
                    [gpuqueue.model_claim()],
                    est=estimate_seconds(len(ids)),
                    note="shelf-life estimates",
                ),
                open_session() as db,
            ):
                products = list(
                    (
                        await db.execute(
                            select(ProductMaster).where(
                                ProductMaster.id.in_(product_ids)
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                result = await estimate_products(db, products, apply=True)
    except LLMExtractionError as exc:
        logger.warning(
            "No shelf-life estimate for new products; keeping the placeholder",
            extra={"product_ids": ids, "error": str(exc)},
        )
        return
    except Exception as exc:  # noqa: BLE001 - a background task has nobody to raise to
        logger.warning(
            "Estimating new products failed; keeping the placeholder",
            extra={"product_ids": ids, "error": repr(exc)},
        )
        return

    if result.considered and not result.answered:
        logger.warning(
            "No usable shelf-life estimate for new products; keeping the placeholder",
            extra={"product_ids": ids, "considered": result.considered},
        )
        return

    for item in result.moved:
        try:
            await broadcast_inventory_update(
                inventory_item_id=item.id,
                action="updated",
                current_quantity=item.current_quantity,
                status=item.status,
            )
        except Exception as exc:  # noqa: BLE001 - the estimate is already committed
            logger.warning(
                "Could not broadcast a re-dated item",
                extra={"inventory_item_id": str(item.id), "error": repr(exc)},
            )

    logger.info(
        "New products estimated",
        extra={
            "product_ids": ids,
            "answered": result.answered,
            "changes": len(result.changes),
            "items_redated": len(result.moved),
        },
    )
