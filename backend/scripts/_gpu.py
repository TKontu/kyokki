"""One GPU lease around the blocking scripts (GQ1); nothing at all while GPUQUEUE_URL is empty.

The async scripts use `app.services.gpuqueue` directly. These two ask the model from ordinary
blocking code, so their work runs in a thread while this holds the lease and keeps it alive.
Ctrl-C gives the lease back and ends the process at once: nothing can stop the thread, which
would go on with the script and take a new lease for every request.
"""

from __future__ import annotations

import asyncio
import os
import sys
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
        try:
            with gpuqueue.patient():
                async with gpuqueue.lease(claims, est=est, note=note) as held:
                    # to_thread copies the context, so the lease is in force in there too
                    return await asyncio.to_thread(work, held)
        except asyncio.CancelledError:
            print("Stopped; the GPU lease is given back", file=sys.stderr, flush=True)
            sys.stdout.flush()
            os._exit(130)  # as a shell reports Ctrl-C

    return asyncio.run(run())
