"""Why the receipt queue stands still: the worker's note that it waits for a GPU (GQ2).

The receipt worker is the only writer. While it waits for its GPU lease it keeps
``kyokki:gpu_wait:receipts`` in Redis, as JSON (``schemas.receipt.GpuWait``), and rewrites it
at least every 30 s; the key expires after 120 s, so a worker that died stops waiting here as
well. The note is about the whole queue: every ``queued`` receipt waits for the same GPU.

Nothing here raises. Without a readable note the receipts are simply queued, as they always
were, so a Redis that is down costs the cook the explanation and nothing else.
"""

import asyncio
from collections.abc import Iterable

from app.core.logging import get_logger
from app.schemas.receipt import (
    GpuWait,
    ReceiptResponse,
    ReceiptStatus,
    ReceiptSummary,
)
from app.services.broadcast_helpers import get_redis_client

logger = get_logger(__name__)

RECEIPTS_KEY = "kyokki:gpu_wait:receipts"
# The receipts list waits for this read, and the client itself has no timeout
READ_TIMEOUT_SECONDS = 1.0


async def current() -> GpuWait | None:
    """What the receipt queue is waiting for now; None when it is not, or nobody can say."""
    try:
        async with asyncio.timeout(READ_TIMEOUT_SECONDS):
            raw = await (await get_redis_client()).get(RECEIPTS_KEY)
        return None if raw is None else GpuWait.model_validate_json(raw)
    except Exception as exc:
        # The type only: a validation error quotes the value it was given
        logger.warning("gpu_wait_unreadable", extra={"error": type(exc).__name__})
        return None


async def attach(receipts: Iterable[ReceiptResponse | ReceiptSummary]) -> None:
    """Put the wait on every queued receipt in an answer: one read, or none without one."""
    queued = [r for r in receipts if r.processing_status == ReceiptStatus.QUEUED]
    if not queued:
        return
    wait = await current()
    for receipt in queued:
        receipt.gpu_wait = wait
