"""Leases on the shared GPUs, from the homelab's gpuqueue broker (GQ1).

The GPUs behind MinerU, the model gateway and ComfyUI are shared with other projects. With
``GPUQUEUE_URL`` set, Kyokki calls those services only while it holds a granted lease; with it
empty (the default) this module does nothing and every caller behaves as it did before.

This is the only module that knows the broker. What the callers use:

- :func:`lease` - ``async with lease([claim], est=seconds, note="...") as held``. A lease already
  in force is reused when it covers the claim, so ``post_chat``, the MinerU call and the ComfyUI
  render each ask for one themselves and no caller can skip it. Asking for a claim the lease in
  force does not cover raises: waiting for one lease while holding another is how two projects
  block each other for ever.
- ``held.model_for(name)`` and ``held.api_key`` - the model id and the key to send.
- :func:`patient` - a caller that may wait for hours says so. Without it a call waits at most
  ``GPUQUEUE_INTERACTIVE_WAIT`` and then raises :class:`GpuBusy`. Patient callers of one process
  take turns, so one confirmed receipt never puts four jobs in the queue. Nobody waits for
  them either, so their leases name no ``service``: the broker puts a lease that names one
  ahead of other projects' development work, within a small hourly allowance.
- :class:`Request` and :func:`use` - for the receipt worker, which must go on polling its folder
  and mailbox while it waits, and reads several receipts under one lease.

What happens when the broker misbehaves, as ``gq run`` does it: unreachable, the work runs
without a lease; gone while a lease is queued, it is retried for ``BROKER_GRACE`` first; a lease
lost while queued is asked for again; one lost while working is logged and the work in hand is
finished; a refused claim (400) raises :class:`GpuQueueRefused` and nothing runs.

The lease's pass lives in memory only. It is never logged, stored, broadcast or part of a repr
or an error text.
"""

from __future__ import annotations

import asyncio
import time
import weakref
from collections.abc import AsyncIterator, Coroutine, Iterator, Sequence
from contextlib import (
    asynccontextmanager,
    contextmanager,
    nullcontext,
    suppress,
)
from contextvars import ContextVar
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# No booking is ever longer; work that outlasts it extends its lease while it runs.
MAX_BOOKING = 900
# The broker drops a lease after 300 s without one.
HEARTBEAT_SECONDS = 60.0
EXTEND_SECONDS = 600
# One long poll while a patient caller waits. The broker allows 120 s.
WAIT_STEP = 60.0
# How long a broker that vanished while our lease was queued is retried.
BROKER_GRACE = 120.0
BROKER_RETRY_PAUSE = 5.0
BROKER_TIMEOUT = 10.0
# Giving a lease back must never hold up a shutdown.
RELEASE_TIMEOUT = 5.0
# After a queued lease was lost, before asking again: somebody may be cancelling them.
LOST_PAUSE = 1.0

# Tests put a fake broker here.
_transport: httpx.AsyncBaseTransport | None = None


class GpuQueueError(Exception):
    """The GPU work was not done because of the queue. Says nothing about the work itself."""


class GpuBusy(GpuQueueError):
    """No GPU became free within the time this caller may wait."""


class GpuQueueRefused(GpuQueueError):
    """The queue will not grant this claim as it stands; the message carries its reason."""


class ClaimNotCovered(RuntimeError):
    """A claim was asked for while a lease that does not cover it is in force (a bug)."""


class _BrokerDown(Exception):
    """The broker cannot be reached, or answers nonsense."""


def enabled() -> bool:
    return bool(settings.GPUQUEUE_URL)


def model_claim(model: str | None = None) -> str:
    return f"llm={model or settings.LLM_MODEL}"


async def _call(
    method: str,
    path: str,
    *,
    body: dict[str, Any] | None = None,
    params: dict[str, str] | None = None,
    read_seconds: float = BROKER_TIMEOUT,
) -> dict[str, Any] | None:
    """One broker request. ``None``: no such lease.

    Raises:
        _BrokerDown: no connection, no answer in time, a 5xx, or an answer that is not JSON.
        GpuQueueRefused: any other 4xx, with the broker's reason.
    """
    try:
        async with httpx.AsyncClient(
            base_url=settings.GPUQUEUE_URL,
            timeout=httpx.Timeout(BROKER_TIMEOUT, read=read_seconds),
            transport=_transport,
        ) as client:
            response = await client.request(method, path, json=body, params=params)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise _BrokerDown(type(exc).__name__) from exc
    if response.status_code == 404:
        return None
    try:
        answer = response.json()
    except ValueError:
        answer = None
    if response.status_code >= 500:
        raise _BrokerDown(f"HTTP {response.status_code}")
    if response.status_code >= 400:
        reason = answer.get("error") if isinstance(answer, dict) else None
        raise GpuQueueRefused(str(reason or f"HTTP {response.status_code}"))
    if not isinstance(answer, dict):
        raise _BrokerDown("the answer is not a JSON object")
    return answer


# Leases and requests this process has with the broker, and the DELETEs under way, so a
# shutdown can give everything back (`close`).
_open: set[Lease | Request] = set()
_releases: set[asyncio.Task[None]] = set()


async def _give_back(lease_id: str) -> None:
    """Release or cancel a lease. Bounded, and never raises an error of its own.

    Shielded: the caller is often a task that was just cancelled, and may be again.
    """

    async def delete() -> None:
        try:
            async with asyncio.timeout(RELEASE_TIMEOUT):
                await _call("DELETE", f"/leases/{lease_id}")
        except Exception as exc:  # noqa: BLE001 - the broker drops it by itself later
            logger.warning(
                "Could not release a GPU lease; it expires by itself",
                extra={"lease_id": lease_id, "error": type(exc).__name__},
            )

    task = asyncio.create_task(delete())
    _releases.add(task)
    task.add_done_callback(_releases.discard)
    await asyncio.shield(task)


async def close() -> None:
    """Give back everything this process still holds or waits for. For shutdown."""
    pending: list[Coroutine[Any, Any, None]] = [
        each.release() if isinstance(each, Lease) else each.cancel()
        for each in list(_open)
    ]
    await asyncio.gather(*pending, *list(_releases), return_exceptions=True)


def _load_seconds(claims: Sequence[str], loads: Any) -> dict[str, float]:
    """Claim -> how much longer its first request may take because its model must load.

    Together never more than ``GPUQUEUE_LOAD_ALLOWANCE``: the receipts' stale window grows by
    that much once. The language model is served first, its loads are the long ones.
    """
    left = settings.GPUQUEUE_LOAD_ALLOWANCE
    extra: dict[str, float] = {}
    for claim in sorted(claims, key=lambda c: not c.startswith("llm=")):
        # "llm=c2.x" loads c2.x; "mineru" and "comfyui.a2000" load a2.mineru and a4.comfyui
        key = (
            claim[4:] if claim.startswith("llm=") else claim.split(":")[0].split(".")[0]
        )
        for load in loads if isinstance(loads, list) else []:
            if not isinstance(load, dict) or load.get("loaded") is not False:
                continue
            if not str(load.get("model") or "").endswith(key):
                continue
            known = load.get("slowest_s") or load.get("typical_s")
            seconds = float(known) if isinstance(known, int | float) else left
            extra[claim] = min(seconds, left)
            left -= extra[claim]
            break
    return extra


class Lease:
    """A granted lease - or, with no ``lease_id``, the permission to work without one."""

    def __init__(
        self,
        claims: Sequence[str],
        *,
        lease_id: str | None = None,
        secret: str | None = None,
        view: dict[str, Any] | None = None,
        booked: float = 0.0,
    ) -> None:
        view = view or {}
        self.claims = tuple(claims)
        self.id = lease_id
        self.lost = False
        self.released = False
        self._secret = secret
        self._models = [str(m) for m in view.get("models") or []]
        self._loads = _load_seconds(self.claims, view.get("model_loads"))
        self._ends = time.monotonic() + booked
        self._heart: asyncio.Task[None] | None = None
        if lease_id is not None:
            _open.add(self)
            self._heart = asyncio.create_task(self._beat(sum(self._loads.values())))

    def __repr__(self) -> str:
        return f"<Lease {self.id or 'none'} {' '.join(self.claims)}>"

    def covers(self, claims: Sequence[str]) -> bool:
        return set(claims) <= set(self.claims)

    def model_for(self, name: str) -> str:
        """The model id to send the request to: the broker's choice, else ``name``."""
        return self._models[0] if self._models else name

    @property
    def has_pass(self) -> bool:
        return self._secret is not None and not self.lost and not self.released

    @property
    def api_key(self) -> str:
        """What to send the model gateway: this lease's pass, else ``LLM_API_KEY``."""
        if self._secret is not None and self.has_pass:
            return self._secret
        return settings.LLM_API_KEY

    def take_load_seconds(self, claim: str) -> float:
        """Extra time for the first request on this claim; 0 from the second one on."""
        return self._loads.pop(claim, 0.0)

    async def still_held(self) -> bool:
        """Ask the broker. Unreachable counts as gone: the pass was just refused."""
        if self.id is None or self.lost or self.released:
            return False
        try:
            ended = await self._ended()
        except (_BrokerDown, GpuQueueRefused):
            ended = True
        if ended:
            self._mark_lost()
        return not ended

    async def _ended(self) -> bool:
        """Whether the broker says this lease is over. Raises when it does not say."""
        view = await _call("GET", f"/leases/{self.id}")
        return view is None or view.get("state") != "granted"

    async def release(self) -> None:
        """Give the lease back. Safe to call twice."""
        if self.released:
            return
        self.released = True
        _open.discard(self)
        if self._heart is not None:
            self._heart.cancel()
        if self.id is not None:
            await _give_back(self.id)

    def _mark_lost(self) -> None:
        if not self.lost and not self.released:
            logger.warning(
                "Lost a GPU lease while working; finishing the work in hand",
                extra={"lease_id": self.id, "claims": list(self.claims)},
            )
        self.lost = True

    async def _extend(self, seconds: float) -> None:
        await _call(
            "PATCH", f"/leases/{self.id}", body={"extend": f"{round(seconds)}s"}
        )
        self._ends += seconds

    async def _beat(self, loading: float) -> None:
        """Keep the lease alive, and book more time before the estimate runs out."""
        owed = loading  # loading the model is work the estimate did not know about
        failing = False
        while True:
            try:
                if owed:
                    await self._extend(owed)
                    owed = 0.0
                await asyncio.sleep(HEARTBEAT_SECONDS)
                view = await _call("POST", f"/leases/{self.id}/heartbeat")
                if view is None or view.get("state", "granted") != "granted":
                    self._mark_lost()
                    return
                failing = False
                if time.monotonic() + HEARTBEAT_SECONDS >= self._ends:
                    await self._extend(EXTEND_SECONDS)
            except (_BrokerDown, GpuQueueRefused) as exc:
                # The broker may be back before the lease expires; the work goes on anyway
                if not failing:
                    logger.warning(
                        "GPU lease heartbeat failed",
                        extra={"lease_id": self.id, "error": str(exc)},
                    )
                failing = True
                if isinstance(exc, GpuQueueRefused):
                    owed = 0.0
                    with suppress(_BrokerDown, GpuQueueRefused):
                        if await self._ended():
                            self._mark_lost()
                            return
                elif owed:
                    await asyncio.sleep(BROKER_RETRY_PAUSE)


class Request:
    """A place in the queue. :meth:`step` until it returns a lease, or :meth:`cancel`.

    ``service`` names the part of Kyokki a person is waiting for; leave it out for any other
    work (see the module docstring).
    """

    def __init__(
        self,
        claims: Sequence[str],
        *,
        est: float,
        note: str,
        service: str | None = None,
    ) -> None:
        self.claims = tuple(claims)
        self.predicted_start: float | None = None  # epoch seconds
        self._est = max(1, min(MAX_BOOKING, round(est)))
        self._holder = {"project": "kyokki", "repo": "kyokki", "note": note}
        if service is not None:
            self._holder["service"] = service
        self._id: str | None = None
        self._secret: str | None = None
        self._was_queued = False
        self._down_since: float | None = None
        self._started = time.monotonic()

    def __repr__(self) -> str:
        return f"<Request {self._id or 'none'} {' '.join(self.claims)}>"

    async def step(self, seconds: float) -> Lease | None:
        """Ask for the lease, or wait up to ``seconds`` for it. ``None``: not granted yet.

        Raises:
            GpuQueueRefused: the broker will not grant this claim.
        """
        try:
            view = await (self._ask() if self._id is None else self._wait(seconds))
        except _BrokerDown as exc:
            return await self._without_broker(exc, seconds)
        self._down_since = None
        state = (view or {}).get("state")
        if view is not None and state == "granted":
            return self._granted(view)
        if view is not None and state == "queued":
            start = view.get("predicted_start")
            self.predicted_start = float(start) if start is not None else None
            if not self._was_queued:
                self._was_queued = True
                logger.info(
                    "Waiting for the GPU queue",
                    extra={"lease_id": self._id, "claims": list(self.claims)},
                )
            return None
        logger.warning(
            "Lost a queued GPU lease; asking again", extra={"lease_id": self._id}
        )
        self._forget()
        await asyncio.sleep(min(LOST_PAUSE, seconds))
        return None

    async def cancel(self) -> None:
        """Leave the queue. Does nothing once the lease was granted or never asked for."""
        lease_id = self._id
        self._forget()
        if lease_id is not None:
            await _give_back(lease_id)

    def _forget(self) -> None:
        self._id = self._secret = None
        _open.discard(self)

    async def _ask(self) -> dict[str, Any]:
        post = asyncio.create_task(
            _call(
                "POST",
                "/leases",
                body={
                    "holder": self._holder,
                    "claims": list(self.claims),
                    "est": self._est,
                    "priority": 0,
                    "heartbeat": True,
                },
            )
        )
        try:
            view = await asyncio.shield(post)
        except asyncio.CancelledError:
            # The broker may have granted it already: learn its id and give it back
            with suppress(Exception):
                async with asyncio.timeout(RELEASE_TIMEOUT):
                    made = await post
                if made is not None:
                    await _give_back(str(made["id"]))
            raise
        except GpuQueueRefused as exc:
            logger.error(
                "The GPU queue refused a claim",
                extra={"claims": list(self.claims), "reason": str(exc)},
            )
            raise
        if view is None or not view.get("id"):
            raise _BrokerDown("no lease in the answer")
        self._id = str(view["id"])
        self._secret = view.get("pass")
        _open.add(self)
        return view

    async def _wait(self, seconds: float) -> dict[str, Any] | None:
        return await _call(
            "GET",
            f"/leases/{self._id}/wait",
            params={"timeout": f"{max(0.0, seconds):g}"},
            read_seconds=seconds + BROKER_TIMEOUT,
        )

    def _granted(self, view: dict[str, Any]) -> Lease:
        lease = Lease(
            self.claims,
            lease_id=self._id,
            secret=self._secret,
            view=view,
            booked=self._est,
        )
        logger.info(
            "GPU lease granted",
            extra={
                "lease_id": self._id,
                "claims": list(self.claims),
                "waited_seconds": round(time.monotonic() - self._started, 1),
            },
        )
        self._forget()  # the lease owns it now
        return lease

    async def _without_broker(self, exc: _BrokerDown, seconds: float) -> Lease | None:
        now = time.monotonic()
        if self._was_queued:
            if self._down_since is None:
                self._down_since = now
                logger.warning(
                    "The GPU queue stopped answering; retrying",
                    extra={"error": str(exc)},
                )
            if now - self._down_since < BROKER_GRACE:
                await asyncio.sleep(min(BROKER_RETRY_PAUSE, seconds))
                return None
        logger.warning(
            "The GPU queue is unreachable; working without a lease",
            extra={"claims": list(self.claims), "error": str(exc)},
        )
        await self.cancel()
        return Lease(self.claims)


_current: ContextVar[Lease | None] = ContextVar("gpu_lease", default=None)
_patient: ContextVar[bool] = ContextVar("gpu_patient", default=False)

# One patient caller per event loop, which is one per process: keyed by loop so that a lock
# never outlives the loop it was bound to.
_turns: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
    weakref.WeakKeyDictionary()
)


@contextmanager
def patient() -> Iterator[None]:
    """Calls in this block may wait for a GPU without limit (background work, scripts)."""
    token = _patient.set(True)
    try:
        yield
    finally:
        _patient.reset(token)


@contextmanager
def use(held: Lease) -> Iterator[None]:
    """Put ``held`` in force for this block. The caller still releases it."""
    token = _current.set(held)
    try:
        yield
    finally:
        _current.reset(token)


@asynccontextmanager
async def lease(
    claims: Sequence[str], *, est: float, note: str
) -> AsyncIterator[Lease]:
    """Hold a lease on ``claims`` for the block: the one in force, or a new one.

    ``est`` is an honest estimate of the work in seconds; ``note`` is shown to the other
    users of the machine, so it never names a product, a receipt or a file.

    Raises:
        GpuBusy: not granted within ``GPUQUEUE_INTERACTIVE_WAIT`` (never under `patient`).
        GpuQueueRefused: the broker will not grant this claim.
        ClaimNotCovered: another lease is in force and does not cover it.
    """
    if not enabled():
        yield Lease(claims)
        return
    held = _current.get()
    if held is not None and not held.released:
        if not held.covers(claims):
            raise ClaimNotCovered(f"{held!r} does not cover {' '.join(claims)}")
        yield held
        return
    unhurried = _patient.get()
    async with _turn() if unhurried else nullcontext():
        granted = await _acquire(
            Request(claims, est=est, note=note, service=None if unhurried else "api"),
            None if unhurried else settings.GPUQUEUE_INTERACTIVE_WAIT,
        )
        try:
            with use(granted):
                yield granted
        finally:
            await granted.release()


def _turn() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _turns.get(loop)
    if lock is None:
        lock = _turns[loop] = asyncio.Lock()
    return lock


async def _acquire(request: Request, limit: float | None) -> Lease:
    deadline = None if limit is None else time.monotonic() + limit
    try:
        while True:
            left = WAIT_STEP if deadline is None else deadline - time.monotonic()
            granted = await request.step(max(0.0, min(WAIT_STEP, left)))
            if granted is not None:
                return granted
            if deadline is not None and time.monotonic() >= deadline:
                raise GpuBusy("The GPU is busy; nothing was run. Try again in a while")
    except BaseException:
        await request.cancel()
        raise
