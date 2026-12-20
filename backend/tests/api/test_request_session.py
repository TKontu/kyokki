"""A request gives its database connection back before its background jobs run (GQ1).

FastAPI may close a `yield` dependency only after the background tasks (0.118 and later do), and
these jobs can wait hours for a GPU: 15 new products used to take the whole connection pool.
These tests go through the real `get_db`, unlike most, which replace it.
"""

import asyncio
from datetime import date
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as app_session
from app.core.config import settings
from app.db.seed_categories import seed_categories
from app.db.session import get_db
from app.models.product_master import ProductMaster
from app.models.receipt import Receipt
from tests.fake_gpu import until

BARCODE = "5901234123457"
FROM_OFF = {
    "canonical_name": "Gap drink 1L",
    "category": "dairy",
    "off_product_id": BARCODE,
    "off_data": {"product_name": "Gap drink"},
}
AMOUNT = {
    "quantity": 1,
    "unit": "pcs",
    "purchase_date": date(2026, 9, 1).isoformat(),
}
NEW_ITEM = {"name": "Gap food", "category": "produce", **AMOUNT}


@pytest.fixture
async def db(committed_db_session: AsyncSession) -> AsyncSession:
    await seed_categories(committed_db_session)
    await committed_db_session.commit()
    return committed_db_session


async def _product(db: AsyncSession) -> ProductMaster:
    product = ProductMaster(
        id=uuid4(),
        canonical_name="Old gap food",
        category="produce",
        storage_type="refrigerator",
        default_shelf_life_days=10,
        unit_type="count",
        default_unit="pcs",
    )
    db.add(product)
    await db.commit()
    return product


async def _create(db: AsyncSession, client: AsyncClient):
    return "/api/products", {
        "canonical_name": "Gap food",
        "category": "produce",
        "storage_type": "refrigerator",
        "default_shelf_life_days": 2,
        "unit_type": "count",
        "default_unit": "pcs",
    }


async def _enrich(db: AsyncSession, client: AsyncClient):
    return f"/api/products/enrich?barcode={BARCODE}", None


async def _split(db: AsyncSession, client: AsyncClient):
    product = await _product(db)
    item = await client.post(
        "/api/inventory/quick-add",
        json={"product_id": str(product.id), **AMOUNT},
    )
    assert item.status_code == 201, item.text
    return f"/api/products/{product.id}/split", {
        "item_ids": [item.json()["id"]],
        "target": {"new": {"name": "Gap food", "category": "produce"}},
    }


async def _quick_add(db: AsyncSession, client: AsyncClient):
    return "/api/inventory/quick-add", NEW_ITEM


async def _stock_add(db: AsyncSession, client: AsyncClient):
    return "/api/stock/add", NEW_ITEM


async def _confirm(db: AsyncSession, client: AsyncClient):
    receipt = Receipt(
        image_path="receipts/none.jpg",
        processing_status="completed",
        ocr_structured={"lines": []},
        items_extracted=0,
    )
    db.add(receipt)
    await db.commit()
    return f"/api/receipts/{receipt.id}/confirm", {"items": [NEW_ITEM]}


async def _regenerate(db: AsyncSession, client: AsyncClient):
    return f"/api/products/{(await _product(db)).id}/icon", {"hint": None}


@pytest.mark.parametrize(
    "prepare",
    [_create, _enrich, _split, _quick_add, _stock_add, _confirm, _regenerate],
    ids=lambda prepare: prepare.__name__.strip("_"),
)
async def test_no_connection_is_held_while_its_job_waits_for_a_gpu(
    client: AsyncClient, db, broker, gpu_host, monkeypatch, prepare
) -> None:
    monkeypatch.setattr(settings, "COMFYUI_BASE_URL", "http://comfyui.test")
    url, body = await prepare(db, client)
    held: list[int] = []
    broker.grant = False
    broker.on_wait = lambda: held.append(app_session.engine.pool.checkedout())
    with patch(
        "app.api.endpoints.products.enrich_product_from_off", return_value=FROM_OFF
    ):
        request = asyncio.create_task(client.post(url, json=body))
        await until(lambda: len(held) >= 3 or request.done())
        # The wait ends without a GPU, and so does the job
        broker.refuse = "every card is paused"
        broker.end("cancelled")
        response = await request

    assert response.is_success, response.text
    assert len(held) >= 3, "no job waited for a GPU"
    assert set(held) == {0}


async def test_jobs_still_run_when_the_connection_cannot_be_given_back(
    monkeypatch,
) -> None:
    """The first task of a request must not take the others down with it."""
    ran: list[str] = []
    tasks = BackgroundTasks()
    sessions = get_db(tasks)
    session = await anext(sessions)
    tasks.add_task(ran.append, "the job")

    async def broken() -> None:
        raise OSError("the connection is gone")

    with monkeypatch.context() as patched:
        patched.setattr(session, "close", broken)
        await tasks()
    await sessions.aclose()
    assert ran == ["the job"]
