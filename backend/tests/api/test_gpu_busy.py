"""A screen never hangs on the GPU queue: it gets `gpu_busy` after a short wait (GQ1)."""

import asyncio
import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from httpx import AsyncClient

import app.db.session as app_session
from app.api.errors import ERROR_CODE_HEADER
from app.core.config import settings
from app.db.session import get_db
from app.main import app, lifespan
from app.models.product_master import ProductMaster
from app.models.receipt import Receipt
from app.services import catalog_estimates, gpuqueue, receipt_line_reanalyse

REAL_ESTIMATE = catalog_estimates.estimate_shelf_lives


@pytest.fixture
async def api(client: AsyncClient, committed_db_session, monkeypatch):
    async def its_own_session():
        async with app_session.AsyncSessionLocal() as db:
            yield db

    monkeypatch.setattr(catalog_estimates, "estimate_shelf_lives", REAL_ESTIMATE)
    monkeypatch.setattr(settings, "GPUQUEUE_INTERACTIVE_WAIT", 0.05)
    app.dependency_overrides[get_db] = its_own_session
    yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def paths(committed_db_session) -> dict[str, str]:
    from app.db.seed_categories import seed_categories

    db = committed_db_session
    await seed_categories(db)
    line_id, receipt_id = str(uuid4()), uuid4()
    db.add(
        Receipt(
            id=receipt_id,
            image_path="data/receipts/none.jpg",
            processing_status="completed",
            items_extracted=1,
            items_matched=0,
            ocr_structured={
                "lines": [{"line_id": line_id, "name": "MAITO", "quantity": 1}]
            },
        )
    )
    db.add(
        ProductMaster(
            id=uuid4(),
            canonical_name="Ground beef",
            category="meat",
            storage_type="refrigerator",
            default_shelf_life_days=5,
            shelf_life_source="category",
            unit_type="weight",
            default_unit="g",
        )
    )
    await db.commit()
    return {
        "read again": f"/api/receipts/{receipt_id}/lines/{line_id}/reanalyse",
        "estimate": "/api/products/estimate?apply=true",
    }


@pytest.mark.parametrize("button", ["read again", "estimate"])
class TestAScreenRequest:
    async def test_gives_up_after_the_short_wait_and_leaves_no_lease(
        self, api, paths, broker, gpu_host, button
    ) -> None:
        broker.grant = False
        response = await api.post(paths[button], json={"hint": None})
        assert response.status_code == 503, response.text
        assert response.headers[ERROR_CODE_HEADER] == "gpu_busy"
        assert broker.states() == ["cancelled"]
        assert gpu_host.seen == []
        assert [holder["service"] for holder in broker.holders()] == ["api"]

    async def test_says_so_when_the_queue_refuses(
        self, api, paths, broker, gpu_host, button
    ) -> None:
        broker.refuse = "every card is paused"
        response = await api.post(paths[button], json={"hint": None})
        assert response.status_code == 503, response.text
        assert response.headers[ERROR_CODE_HEADER] == "gpu_queue_refused"
        assert "every card is paused" in response.json()["detail"]
        assert gpu_host.seen == []


async def test_both_calls_of_read_again_share_one_lease(
    api, paths, broker, gpu_host
) -> None:
    """Two leases would unload the model between them."""
    gpu_host.answer = json.dumps({"g": "Milk", "c": "dairy"})
    resolve = receipt_line_reanalyse.ProductResolution.resolve
    under: list[list[str]] = []

    async def resolve_under_the_lease(self, *args, **kwargs):
        under.append(broker.granted_claims())
        return await resolve(self, *args, **kwargs)

    with patch.object(
        receipt_line_reanalyse.ProductResolution, "resolve", resolve_under_the_lease
    ):
        response = await api.post(paths["read again"], json={"hint": None})

    assert response.status_code == 200, response.text
    assert under == [[f"llm={settings.LLM_MODEL}"]]
    assert gpu_host.seen[0].claims == under[0]
    assert broker.states() == ["released"]


async def test_the_api_gives_its_leases_back_when_it_stops(broker, monkeypatch) -> None:
    async def listen(_app: object) -> None:
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            return

    monkeypatch.setattr("app.main.redis_listener", listen)
    monkeypatch.setattr("app.main.setup_logging", lambda: None)
    async with lifespan(app):
        request = gpuqueue.Request(["llm=x"], est=60, note="a background job")
        assert await request.step(1) is not None
        assert broker.states() == ["granted"]
    assert broker.states() == ["released"]
