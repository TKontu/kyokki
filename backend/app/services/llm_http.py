"""One shared POST to the LLM gateway's chat completions endpoint (GW-1).

The gateway turned on API-key authentication on 2026-09-30 and the four call sites
(``llm_extractor``, ``product_selection``, ``catalog_estimates``, ``product_icons``) each
sent the request inline. This module is the one place that:

- sends the bearer header built from ``settings.LLM_API_KEY``;
- turns a 401/403 into a clear, distinct :class:`LLMAuthError` that names ``LLM_API_KEY``
  and never carries the key or any header;
- waits out a ``503`` that carries ``Retry-After`` (the gateway draining for a redeploy),
  as long as the wait still fits inside the caller's overall ``budget``, then retries -
  repeatedly, for as many consecutive drains as the budget allows, up to
  ``MAX_DRAIN_RETRIES``. Each wait is at least ``MIN_RETRY_WAIT``, so a gateway that
  answers ``Retry-After: 0`` is not hammered. A ``503`` without ``Retry-After``, and every
  other status, is returned exactly as httpx gave it, for the caller's own
  ``raise_for_status()`` to raise;
- bounds every *retried* request by what remains of ``budget`` (never less than
  ``MIN_REQUEST_TIMEOUT``), so a drain-then-slow-request cannot run to roughly twice the
  caller's nominal timeout. The first attempt keeps the full budget;
- never retries a timeout - that is an ``httpx.TimeoutException`` the caller already
  catches, and it propagates from here unchanged;
- with the GPU queue on (GQ1, ``services/gpuqueue.py``), sends the request only under a
  granted lease: the one in force, or one it takes itself. The request then goes to the model
  id the lease names, with the lease's pass instead of ``LLM_API_KEY``; ``budget`` starts
  after the grant and grows by the load time when the model is not loaded yet.

The sleep and the clock are injectable so tests never wait for real.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services import gpuqueue

logger = get_logger(__name__)

SleepFn = Callable[[float], Awaitable[None]]
ClockFn = Callable[[], float]

# A gateway that answers "Retry-After: 0" repeatedly must not be hammered (refuter: 1,699
# requests in 0.2 s with no floor).
MIN_RETRY_WAIT = 1.0
# A hard ceiling on consecutive drain retries, independent of the budget: a gateway stuck
# draining for the whole budget must still give up, not retry indefinitely at ~1 s apart.
MAX_DRAIN_RETRIES = 30
# A retried request's own timeout is the remaining budget, but never less than this - a
# retry sent with an near-zero timeout would fail before the gateway could ever answer.
MIN_REQUEST_TIMEOUT = 1.0

# Booked for a call nobody took a lease for; a 49-line read takes 40-240 s, the short
# questions 11-73 s (docs/vLLM_MANUAL_TEST.md).
MODEL_CALL_SECONDS = 120
# The gateway learns of a new lease a moment after its holder does, so a pass it refuses is
# tried again this often, this far apart, while the broker says the lease stands.
MAX_PASS_RETRIES = 5
PASS_RETRY_WAIT = 2.0


class LLMAuthError(httpx.HTTPStatusError):
    """The gateway rejected ``LLM_API_KEY`` (401/403).

    The message names the setting to fix, never the key's value or any header.
    """


def _parse_retry_after(value: str) -> float | None:
    """Seconds, or an HTTP date (RFC 9110 10.2.3); ``None`` if neither parses.

    ``nan``/``inf``/``-inf`` are valid ``float()`` input but not a usable wait, so they
    count as unparseable (no retry) rather than silently becoming 0 or an endless wait.
    """
    value = value.strip()
    try:
        seconds = float(value)
    except ValueError:
        pass
    else:
        return max(0.0, seconds) if math.isfinite(seconds) else None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return max(0.0, (parsed - datetime.now(UTC)).total_seconds())


async def post_chat(
    client: httpx.AsyncClient,
    payload: dict[str, Any],
    *,
    budget: float,
    sleep: SleepFn = asyncio.sleep,
    clock: ClockFn = time.monotonic,
) -> httpx.Response:
    """POST ``payload`` to ``{settings.LLM_BASE_URL}/chat/completions`` with the bearer
    header, waiting out a drain within ``budget``.

    ``budget`` is the caller's overall time allowance (the same value it gives
    ``httpx.AsyncClient(timeout=...)``) - not an `asyncio` cancellation timeout, so it is
    named to keep clear of ASYNC109 rather than to dodge it. The first request gets the
    full budget as its own timeout; a retry after a drain gets only what remains of it
    (floored at ``MIN_REQUEST_TIMEOUT``), so one call cannot run to roughly twice the
    caller's nominal timeout.

    With the GPU queue on, waiting for the lease comes before all of this and is not part
    of ``budget``. A pass the gateway refuses is not a wrong key: when the lease is gone the
    work in hand is finished with ``LLM_API_KEY``.

    Raises:
        LLMAuthError: the gateway answered 401 or 403 to ``LLM_API_KEY``.
        gpuqueue.GpuQueueError: no GPU in the time this caller may wait, the claim was
            refused, or (queue on) the gateway was still busy when the budget ran out.
            Not an ``httpx`` error on purpose: no caller may mistake it for a model that
            cannot answer and fall back to a simpler reader.
        httpx.HTTPError: any other transport or timeout failure, exactly as httpx raises
            it. The caller keeps its own ``response.raise_for_status()`` for status
            errors, including a 503 this function gave up retrying.
    """
    model = payload.get("model")
    claim = gpuqueue.model_claim(model)
    async with gpuqueue.lease(
        [claim], est=MODEL_CALL_SECONDS, note="one model call"
    ) as lease:
        if model:
            payload = {**payload, "model": lease.model_for(model)}
        return await _post_under(
            lease,
            client,
            payload,
            budget=budget + lease.take_load_seconds(claim),
            sleep=sleep,
            clock=clock,
        )


async def _post_under(
    lease: gpuqueue.Lease,
    client: httpx.AsyncClient,
    payload: dict[str, Any],
    *,
    budget: float,
    sleep: SleepFn,
    clock: ClockFn,
) -> httpx.Response:
    url = f"{settings.LLM_BASE_URL}/chat/completions"
    started = clock()
    first = True
    retries = 0
    pass_retries = 0

    while True:
        elapsed = clock() - started
        request_timeout = (
            budget if first else max(MIN_REQUEST_TIMEOUT, budget - elapsed)
        )
        first = False
        with_pass = lease.has_pass
        response = await client.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {lease.api_key}"},
            timeout=request_timeout,
        )

        if response.status_code in (401, 403) and with_pass:
            if not await lease.still_held():
                continue  # finish the work in hand with LLM_API_KEY
            pass_retries += 1
            if (
                pass_retries > MAX_PASS_RETRIES
                or (clock() - started) + PASS_RETRY_WAIT >= budget
            ):
                logger.error(
                    "The model gateway refused a GPU lease that still stands",
                    extra={"lease_id": lease.id, "status_code": response.status_code},
                )
                raise gpuqueue.GpuQueueRefused(
                    "the model gateway does not accept this lease "
                    f"(HTTP {response.status_code})"
                )
            await sleep(PASS_RETRY_WAIT)
            continue

        if response.status_code in (401, 403):
            raise LLMAuthError(
                f"the LLM gateway rejected LLM_API_KEY (HTTP {response.status_code})",
                request=response.request,
                response=response,
            )

        if response.status_code == 503:
            retry_after = response.headers.get("Retry-After")
            wait = _parse_retry_after(retry_after) if retry_after is not None else None
            if wait is not None:
                wait = max(wait, MIN_RETRY_WAIT)
                if retries < MAX_DRAIN_RETRIES and (clock() - started) + wait < budget:
                    logger.info(
                        f"gateway draining, retrying in {wait:g} s",
                        extra={"retry_after_seconds": wait},
                    )
                    await sleep(wait)
                    retries += 1
                    continue
                if gpuqueue.enabled():
                    raise gpuqueue.GpuBusy("The model gateway is busy. Try again later")

        return response
