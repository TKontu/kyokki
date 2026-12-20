"""``redis_listener`` through loss and recovery (LU1).

The listener runs against the real Redis, through a small TCP relay the test can cut, refuse or
freeze: the same three ways the subscription dies in production, without touching the Redis
every other test shares.
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncGenerator, Callable

import pytest
import redis.asyncio as redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

import app.main as main_module
from app.core.config import settings
from app.main import redis_listener
from app.services.websockets import manager


class Relay:
    """A TCP relay in front of Redis: ``cut`` it, ``restore`` it, or ``freeze`` it."""

    def __init__(self) -> None:
        self.port = 0
        self.frozen = False
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[None]] = set()

    async def restore(self) -> None:
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def cut(self) -> None:
        """Redis gone: connections drop and new ones are refused."""
        if self._server is not None:
            self._server.close()
            self._server = None
        self.drop_connections()

    def drop_connections(self) -> None:
        """Only the open connections die; a reconnect succeeds at once."""
        for writer in list(self._writers):
            writer.close()

    async def stop(self) -> None:
        await self.cut()
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _serve(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        up_reader, up_writer = await asyncio.open_connection(
            settings.REDIS_HOST, _REDIS_PORT
        )
        self._writers |= {writer, up_writer}
        for source, sink in ((reader, up_writer), (up_reader, writer)):
            task = asyncio.create_task(self._pump(source, sink))
            self._tasks.add(task)

    async def _pump(
        self, source: asyncio.StreamReader, sink: asyncio.StreamWriter
    ) -> None:
        with contextlib.suppress(OSError):
            while data := await source.read(4096):
                if not self.frozen:
                    sink.write(data)
                    await sink.drain()
        sink.close()


# Read before any test points settings.REDIS_PORT at the relay
_REDIS_PORT = settings.REDIS_PORT


async def _until(condition: Callable[[], bool], within: float = 8) -> None:
    async with asyncio.timeout(within):
        while not condition():  # noqa: ASYNC110 - nothing to await for a plain flag
            await asyncio.sleep(0.02)


@pytest.fixture
async def relay(monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[Relay, None]:
    relay = Relay()
    await relay.restore()
    monkeypatch.setattr(settings, "REDIS_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "REDIS_PORT", relay.port)
    yield relay
    await relay.stop()


@pytest.fixture
async def received() -> AsyncGenerator[Callable[[], list[str]], None]:
    """The types of the messages one connected SSE client has been sent, in order."""
    manager._sse_subscribers.clear()
    queue = manager.subscribe_sse()
    seen: list[str] = []

    def drain() -> list[str]:
        while not queue.empty():
            seen.append(json.loads(queue.get_nowait())["type"])
        return seen

    yield drain
    manager.unsubscribe_sse(queue)


@pytest.fixture
async def listener(relay: Relay) -> AsyncGenerator[asyncio.Task[None], None]:
    task = asyncio.create_task(redis_listener(main_module.app))
    yield task
    task.cancel()
    await task


async def _publish(kind: str) -> None:
    client = redis.from_url(f"redis://127.0.0.1:{_REDIS_PORT}")
    await client.publish("updates", json.dumps({"type": kind}))
    await client.aclose()


async def test_first_subscription_at_startup_sends_no_resync(
    received: Callable[[], list[str]], listener: asyncio.Task[None]
) -> None:
    await _until(lambda: manager.live)

    await _publish("probe")
    await _until(lambda: "probe" in received())

    assert received() == ["probe"]


async def test_a_lost_subscription_is_told_and_recovery_sends_one_resync(
    relay: Relay, received: Callable[[], list[str]], listener: asyncio.Task[None]
) -> None:
    await _until(lambda: manager.live)

    await relay.cut()
    await _until(lambda: not manager.live)
    await _publish("lost")  # into the gap: nobody is subscribed

    await relay.restore()
    await _until(lambda: manager.live)
    await _publish("after")
    await _until(lambda: "after" in received())

    assert received() == ["resync", "after"]


async def test_each_loss_is_its_own_episode(
    relay: Relay, received: Callable[[], list[str]], listener: asyncio.Task[None]
) -> None:
    await _until(lambda: manager.live)

    for episode in (1, 2):
        relay.drop_connections()
        await _until(lambda n=episode: received().count("resync") == n)  # type: ignore[misc]

    await _publish("after")
    await _until(lambda: "after" in received())
    assert received() == ["resync", "resync", "after"]


async def test_a_resubscription_inside_get_message_also_sends_a_resync(
    relay: Relay,
    received: Callable[[], list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With retries configured redis-py reconnects and resubscribes without raising, so the
    listener's ``except`` never runs. The version pinned by today's install retries zero
    times, but ``requirements.txt`` leaves the version open."""
    from_url = redis.from_url
    monkeypatch.setattr(
        main_module.redis,
        "from_url",
        lambda url, **kw: from_url(url, retry=Retry(NoBackoff(), 5), **kw),
    )
    errors: list[str] = []
    task = asyncio.create_task(redis_listener(main_module.app))
    try:
        await _until(lambda: manager.live)
        monkeypatch.setattr(
            main_module.asyncio, "sleep", _record_backoff(errors, asyncio.sleep)
        )
        relay.drop_connections()
        await _until(lambda: "resync" in received())
        await _publish("after")
        await _until(lambda: "after" in received())
    finally:
        task.cancel()
        await task

    assert errors == []  # it never went through the except branch
    assert received() == ["resync", "after"]


def _record_backoff(errors: list[str], sleep):  # type: ignore[no-untyped-def]
    async def recording(seconds: float) -> None:
        if seconds >= 1:
            errors.append(f"backoff {seconds}")
        await sleep(seconds)

    return recording


async def test_a_redis_that_stops_answering_counts_as_lost(
    relay: Relay,
    received: Callable[[], list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A hung Redis or a dropped route closes nothing: only silence gives it away."""
    monkeypatch.setattr(main_module, "REDIS_PING_SECONDS", 0.2)
    task = asyncio.create_task(redis_listener(main_module.app))
    try:
        await _until(lambda: manager.live)
        await asyncio.sleep(1)  # idle but answering: pings keep it alive
        assert manager.live
        assert received() == []

        relay.frozen = True
        await _until(lambda: not manager.live)

        relay.frozen = False
        await _until(lambda: manager.live, within=15)
        await _until(lambda: "resync" in received())
    finally:
        task.cancel()
        await task


async def test_redis_missing_at_startup_then_found_sends_a_resync(
    relay: Relay, received: Callable[[], list[str]]
) -> None:
    """Pages opened meanwhile have missed whatever was published before it came up."""
    await relay.cut()
    task = asyncio.create_task(redis_listener(main_module.app))
    try:
        await asyncio.sleep(0.2)
        assert not manager.live
        await relay.restore()
        await _until(lambda: manager.live)
        await _until(lambda: "resync" in received())
    finally:
        task.cancel()
        await task
    assert not manager.live
