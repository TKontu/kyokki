"""`gpu_wait` on the receipt responses: why a queued receipt is not being read (GQ2)."""

import json
from uuid import uuid4

import pytest

from app.core.config import settings
from app.models.receipt import Receipt
from app.schemas.receipt import ReceiptStatus
from app.services import gpu_wait
from tests.support import FakeRedis

KEY = "kyokki:gpu_wait:receipts"
WAIT = {
    "state": "waiting",
    "since": "2026-12-20T12:00:00Z",
    "predicted_start": "2026-12-20T14:10:00Z",
}


@pytest.fixture
def redis(monkeypatch) -> FakeRedis:
    fake = FakeRedis()
    fake.values[KEY] = json.dumps(WAIT).encode()
    monkeypatch.setattr(gpu_wait, "get_redis_client", fake.client)
    return fake


async def _receipt(db, status: str) -> str:
    receipt = Receipt(
        id=uuid4(),
        image_path=f"data/receipts/{uuid4()}.pdf",
        processing_status=status,
        items_extracted=0,
        items_matched=0,
    )
    db.add(receipt)
    await db.commit()
    return str(receipt.id)


async def _both(client, receipt_id: str) -> list[dict]:
    """The receipt as the detail and as the list return it."""
    detail = await client.get(f"/api/receipts/{receipt_id}")
    listed = await client.get("/api/receipts")
    assert (detail.status_code, listed.status_code) == (200, 200)
    (row,) = [r for r in listed.json() if r["id"] == receipt_id]
    return [detail.json(), row]


async def test_a_queued_receipt_says_what_it_waits_for(client, test_db, redis):
    receipt_id = await _receipt(test_db, ReceiptStatus.QUEUED)

    for body in await _both(client, receipt_id):
        assert body["gpu_wait"] == WAIT


async def test_a_refusal_and_an_unknown_start_are_passed_on(client, test_db, redis):
    refused = {**WAIT, "state": "refused", "predicted_start": None}
    redis.values[KEY] = json.dumps(refused).encode()
    receipt_id = await _receipt(test_db, ReceiptStatus.QUEUED)

    for body in await _both(client, receipt_id):
        assert body["gpu_wait"] == refused


@pytest.mark.parametrize("status", [s for s in ReceiptStatus if s != "queued"])
async def test_no_other_status_waits_or_costs_a_read(client, test_db, redis, status):
    receipt_id = await _receipt(test_db, status)

    for body in await _both(client, receipt_id):
        assert body["gpu_wait"] is None
    assert redis.reads == []


@pytest.mark.parametrize("raw", [None, b"not json"])
async def test_without_a_readable_key_nothing_waits(client, test_db, redis, raw):
    redis.values.pop(KEY)
    if raw is not None:
        redis.values[KEY] = raw
    receipt_id = await _receipt(test_db, ReceiptStatus.QUEUED)

    for body in await _both(client, receipt_id):
        assert body["gpu_wait"] is None


async def test_redis_down_leaves_the_receipts_readable(client, test_db, monkeypatch):
    receipt_id = await _receipt(test_db, ReceiptStatus.QUEUED)
    # Port 1 refuses: the app's own client, with no Redis behind it
    monkeypatch.setattr(settings, "REDIS_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "REDIS_PORT", 1)

    for body in await _both(client, receipt_id):
        assert body["processing_status"] == "queued"
        assert body["gpu_wait"] is None


async def test_a_list_reads_the_key_once_and_marks_only_the_queued(
    client, test_db, redis
):
    queued = {await _receipt(test_db, ReceiptStatus.QUEUED) for _ in range(3)}
    await _receipt(test_db, ReceiptStatus.COMPLETED)

    rows = (await client.get("/api/receipts")).json()

    assert {row["id"] for row in rows if row["gpu_wait"]} == queued
    assert redis.reads == [KEY]
