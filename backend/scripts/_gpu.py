"""One GPU lease around the blocking scripts (GQ1); nothing at all while GPUQUEUE_URL is empty.

The async scripts use `app.services.gpuqueue` directly. These two ask the model from ordinary
blocking code, so their work runs in a thread while this holds the lease and keeps it alive.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from app.services import gpuqueue


def run_under_lease[T](
    work: Callable[[gpuqueue.Lease], T], *, model: str, est: float, note: str
) -> T:
    """``work(lease)``, waiting for the GPU as long as it takes."""
    claims = [gpuqueue.model_claim(model)]
    if not gpuqueue.enabled():
        return work(gpuqueue.Lease(claims))

    async def run() -> T:
        with gpuqueue.patient():
            async with gpuqueue.lease(claims, est=est, note=note) as held:
                # to_thread copies the context, so the lease is in force in there too
                return await asyncio.to_thread(work, held)

    return asyncio.run(run())
