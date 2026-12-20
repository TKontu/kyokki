"""The receipt worker's place in the GPU queue (GQ1). Used only while ``GPUQUEUE_URL`` is set.

The worker asks for a lease while the receipts are still ``queued`` and claims one only once it
is granted, so ``processing_started_at`` is the start of the work and hours of waiting never
count against the stale window. One lease covers a batch, because the gateway unloads the model
when its last lease ends.

:meth:`GpuTurns.step` is one turn of the worker's loop and never waits longer than
``WAIT_SECONDS``, so the watched folder and the mailbox are polled all the while.

While the queue waits, the Redis key ``kyokki:gpu_wait:receipts`` says so for the screens and
the bot (a pinned contract; the reader treats a missing or unreadable value as "not waiting")::

    {"state": "waiting" | "refused", "since": "<ISO 8601 UTC>",
     "predicted_start": "<ISO 8601 UTC>" | null}
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.services import gpuqueue, receipt_queue
from app.services.broadcast_helpers import broadcast_receipt_status, get_redis_client
from app.services.ocr_service import OCR_SECONDS, needs_mineru

logger = get_logger(__name__)

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]
ReadReceipt = Callable[[SessionFactory, UUID], Awaitable[None]]

# The model's share of one receipt: a first read of 40-240 s, a targeted re-read of 7-15 s and
# the product selection, 18-23 s (docs/vLLM_MANUAL_TEST.md). OCR comes on top (OCR_SECONDS).
MODEL_SECONDS = 180
MAX_BATCH = 5

WAIT_SECONDS = 10.0
# After a refused claim, or a GPU that was busy in spite of the lease
ASK_AGAIN_SECONDS = 60.0

WAIT_KEY = "kyokki:gpu_wait:receipts"
WAIT_TTL_SECONDS = 120
WAIT_REWRITE_SECONDS = 10.0
# A predicted start that moved by less is not worth a broadcast
PREDICTION_STEP_SECONDS = 300.0
# Redis must never hold up the worker
REDIS_SECONDS = 2.0

WaitState = Literal["waiting", "refused"]


async def claims_for(path: str) -> list[str]:
    """What reading this one receipt needs: MinerU together with the model, or the model."""
    model = gpuqueue.model_claim()
    if await needs_mineru(path):
        return [settings.GPUQUEUE_MINERU_CLAIM, model]
    return [model]


@dataclass(frozen=True)
class Batch:
    """What to ask for: one lease for this many receipts."""

    claims: list[str]
    receipts: int
    seconds: int


async def plan_batch(paths: Sequence[str]) -> Batch:
    """The first receipts in the queue that fit one booking; always at least one."""
    claims: list[str] = []
    receipts = seconds = 0
    for path in paths[:MAX_BATCH]:
        needed = await claims_for(path)
        cost = MODEL_SECONDS + (OCR_SECONDS if len(needed) > 1 else 0)
        if receipts and seconds + cost > gpuqueue.MAX_BOOKING:
            break
        receipts += 1
        seconds += cost
        if len(needed) > len(claims):
            claims = needed
    return Batch(claims, receipts, seconds)


def _iso(epoch: float | None) -> str | None:
    return None if epoch is None else datetime.fromtimestamp(epoch, UTC).isoformat()


class _WaitNotice:
    """Tells the screens that the queued receipts wait for a GPU. Never raises."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._state: WaitState | None = None
        self._since = ""
        self._announced: float | None = None  # the predicted start last broadcast
        self._written = float("-inf")
        self._redis_ok = True

    async def show(
        self, state: WaitState, predicted: float | None, waiting: Sequence[UUID]
    ) -> None:
        if state != self._state:
            self._since = datetime.now(UTC).isoformat()
        changed = state != self._state or self._moved(predicted)
        self._state = state
        if changed or self._clock() - self._written >= WAIT_REWRITE_SECONDS:
            self._written = self._clock()
            value = json.dumps(
                {
                    "state": state,
                    "since": self._since,
                    "predicted_start": _iso(predicted),
                }
            )
            # The key first: a screen that hears the broadcast reads it
            await self._redis("set", WAIT_KEY, value, ex=WAIT_TTL_SECONDS)
        if changed:
            self._announced = predicted
            for receipt_id in waiting[:MAX_BATCH]:
                await self._bounded(
                    broadcast_receipt_status(receipt_id=receipt_id, status="queued")
                )

    async def clear(self) -> None:
        if self._state is None:
            return
        self._state = None
        self._announced = None
        self._written = float("-inf")
        await self._redis("delete", WAIT_KEY)

    def _moved(self, predicted: float | None) -> bool:
        if predicted is None or self._announced is None:
            return predicted is not self._announced
        return abs(predicted - self._announced) >= PREDICTION_STEP_SECONDS

    async def _redis(self, command: str, *args: Any, **kwargs: Any) -> None:
        async def run() -> None:
            await getattr(await get_redis_client(), command)(*args, **kwargs)

        await self._bounded(run())

    async def _bounded(self, work: Awaitable[None]) -> None:
        try:
            async with asyncio.timeout(REDIS_SECONDS):
                await work
            self._redis_ok = True
        except Exception as exc:  # noqa: BLE001 - only the display depends on it
            if self._redis_ok:
                logger.warning(
                    "Could not show that receipts wait for a GPU",
                    extra={"error": repr(exc)},
                )
            self._redis_ok = False


class GpuTurns:
    """Reads queued receipts in batches, each under one lease."""

    def __init__(
        self,
        session_factory: SessionFactory,
        read: ReadReceipt,
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._sessions = session_factory
        self._read = read
        self._clock = clock
        self._notice = _WaitNotice(clock)
        self._request: gpuqueue.Request | None = None
        self._lease: gpuqueue.Lease | None = None
        self._left = 0  # receipts still to read under this request or lease
        self._paused: WaitState | None = None
        self._ask_again_at = float("-inf")

    async def step(self) -> bool:
        """One turn of the loop. False: nothing to do now, the caller may sleep."""
        try:
            async with self._sessions() as db:
                await receipt_queue.fail_stale(db)
                waiting = await receipt_queue.next_waiting(db, MAX_BATCH)
            if self._lease is not None:
                return await self._read_next(self._lease, waiting)
            if not waiting:
                await self._stop_waiting()
                return False
            return await self._wait(waiting)
        except Exception:
            # Never sit on a GPU while something else (the database) is broken, nor be
            # granted one meanwhile
            await self._release()
            await self._leave_queue()
            raise

    async def close(self) -> None:
        """Give everything back: the worker is stopping."""
        await self._release()
        await self._stop_waiting()

    async def _wait(self, waiting: Sequence[receipt_queue.Waiting]) -> bool:
        ids = [each.id for each in waiting]
        if self._paused is not None:
            if self._clock() < self._ask_again_at:
                await self._notice.show(self._paused, None, ids)
                return False
            self._paused = None
        if self._request is None:
            batch = await plan_batch([each.path for each in waiting])
            self._left = batch.receipts
            self._request = gpuqueue.Request(
                batch.claims,
                est=batch.seconds,
                note="reading receipts",
                service="worker",
            )
        request = self._request
        try:
            granted = await request.step(WAIT_SECONDS)
        except gpuqueue.GpuQueueRefused:
            self._request = None
            await self._pause("refused", ids)
            return False
        if granted is None:
            await self._notice.show("waiting", request.predicted_start, ids)
            return True
        self._request = None
        self._lease = granted
        await self._notice.clear()
        async with self._sessions() as db:  # the wait was up to WAIT_SECONDS long
            waiting = await receipt_queue.next_waiting(db, 1)
        return await self._read_next(granted, waiting)

    async def _read_next(
        self, lease: gpuqueue.Lease, waiting: Sequence[receipt_queue.Waiting]
    ) -> bool:
        if not waiting or not await self._fits(lease, waiting[0]):
            await self._release()
            return bool(waiting)
        async with self._sessions() as db:
            claimed = await receipt_queue.claim_next(db, receipt_id=waiting[0].id)
        if claimed is None:
            return True  # deleted or taken meanwhile; look again
        self._left -= 1
        try:
            with gpuqueue.use(lease):
                await self._read(self._sessions, waiting[0].id)
        except gpuqueue.GpuQueueError as exc:
            # The receipt is back in the queue, first in line
            logger.warning(
                "A receipt could not be read under its GPU lease; asking again later",
                extra={"error": str(exc)},
            )
            await self._release()
            refused = isinstance(exc, gpuqueue.GpuQueueRefused)
            await self._pause("refused" if refused else "waiting", [waiting[0].id])
            return False
        async with self._sessions() as db:
            after = await receipt_queue.next_waiting(db, 1)
        if not after or not await self._fits(lease, after[0]):
            await self._release()  # now, not after the next folder and mail poll
        return True

    async def _fits(
        self, lease: gpuqueue.Lease, receipt: receipt_queue.Waiting
    ) -> bool:
        return (
            self._left > 0
            and not lease.lost
            and lease.covers(await claims_for(receipt.path))
        )

    async def _pause(self, state: WaitState, waiting: Sequence[UUID]) -> None:
        self._paused = state
        self._ask_again_at = self._clock() + ASK_AGAIN_SECONDS
        await self._notice.show(state, None, waiting)

    async def _release(self) -> None:
        lease, self._lease = self._lease, None
        if lease is not None:
            await lease.release()

    async def _leave_queue(self) -> None:
        request, self._request = self._request, None
        if request is not None:
            await request.cancel()

    async def _stop_waiting(self) -> None:
        self._paused = None
        await self._leave_queue()
        await self._notice.clear()
