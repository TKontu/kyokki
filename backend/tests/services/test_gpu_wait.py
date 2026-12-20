"""Reading the receipt worker's "waiting for the GPU" note (GQ2).

The worker writes it, so the raw values here are the pinned contract, not this reader's own
output: `kyokki:gpu_wait:receipts`, JSON with `state`, `since` and `predicted_start`.
"""

import asyncio
import json
from datetime import UTC, datetime

import pytest

from app.core.config import settings
from app.services import gpu_wait
from app.services.broadcast_helpers import get_redis_client
from tests.support import FakeRedis

KEY = "kyokki:gpu_wait:receipts"
WAITING = {
    "state": "waiting",
    "since": "2026-12-20T12:00:00+00:00",
    "predicted_start": "2026-12-20T14:10:00+00:00",
}


@pytest.fixture
def redis(monkeypatch) -> FakeRedis:
    fake = FakeRedis()
    monkeypatch.setattr(gpu_wait, "get_redis_client", fake.client)
    return fake


async def test_reads_a_wait_with_its_expected_start(redis):
    redis.values[KEY] = json.dumps(WAITING).encode()

    wait = await gpu_wait.current()

    assert wait is not None
    assert wait.state == "waiting"
    assert wait.since == datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    assert wait.predicted_start == datetime(2026, 12, 20, 14, 10, tzinfo=UTC)


async def test_reads_a_refusal_without_a_start(redis):
    redis.values[KEY] = json.dumps(
        {**WAITING, "state": "refused", "predicted_start": None}
    ).encode()

    wait = await gpu_wait.current()

    assert wait is not None
    assert (wait.state, wait.predicted_start) == ("refused", None)


async def test_no_key_means_not_waiting(redis):
    assert await gpu_wait.current() is None


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"not json",
        b"\xff\xfe",
        b"[]",
        b"null",
        json.dumps({**WAITING, "state": "paused"}).encode(),
        json.dumps({**WAITING, "since": "a while ago"}).encode(),
        json.dumps({**WAITING, "predicted_start": "soon"}).encode(),
        # No offset: which 14:10 it means would be a guess
        json.dumps({**WAITING, "predicted_start": "2026-12-20T14:10:00"}).encode(),
        json.dumps({"state": "waiting"}).encode(),
    ],
)
async def test_an_unreadable_value_means_not_waiting(redis, raw):
    redis.values[KEY] = raw

    assert await gpu_wait.current() is None


async def test_redis_refusing_connections_means_not_waiting(monkeypatch, unused_port):
    monkeypatch.setattr(settings, "REDIS_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "REDIS_PORT", unused_port)

    assert await gpu_wait.current() is None


async def test_a_redis_that_never_answers_does_not_hold_the_caller(redis, monkeypatch):
    async def hang(key):
        await asyncio.Event().wait()

    monkeypatch.setattr(redis, "get", hang)
    monkeypatch.setattr(gpu_wait, "READ_TIMEOUT_SECONDS", 0.05)

    async with asyncio.timeout(5):
        assert await gpu_wait.current() is None


@pytest.fixture
def unused_port() -> int:
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


async def test_the_key_round_trips_through_the_real_redis():
    """The app's own client, the pinned key and its TTL: nothing here is faked."""
    client = await get_redis_client()
    try:
        await client.ping()
    except Exception:
        pytest.skip("Redis is not reachable")
    await client.set(KEY, json.dumps(WAITING), ex=120)
    try:
        wait = await gpu_wait.current()
        assert wait is not None and wait.state == "waiting"
    finally:
        await client.delete(KEY)
    assert await gpu_wait.current() is None
