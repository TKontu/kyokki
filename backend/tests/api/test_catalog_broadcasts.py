"""Category, icon-mark and product changes reach the other screens (LU2).

Each change sends one message, once the write is committed, and a request that is refused,
finds nothing or changes nothing sends none. Commits are real here (`committed_db_session`),
so `sent` can look at the database from a second connection while the message goes out.
"""

from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.db.seed_categories import seed_categories
from app.models.category import Category
from app.models.product_master import IconStatus, ProductMaster
from app.services.off_service import OffApiError, OffProductNotFoundError

BARCODE = "5901234123457"
ENRICHED = {
    "canonical_name": "Valio Whole Milk 1L",
    "category": "dairy",
    "off_product_id": BARCODE,
    "off_data": {"product_name": "Valio Whole Milk"},
}
NEW_PRODUCT = {
    "canonical_name": "Zyxwort paste",
    "category": "bread",
    "storage_type": "pantry",
    "default_shelf_life_days": 5,
    "unit_type": "count",
    "default_unit": "pcs",
}
NEW_CATEGORY = {
    "id": "baby_food",
    "display_name": "Baby Food",
    "default_shelf_life_days": 180,
}

Look = Callable[[AsyncSession], Awaitable[Any]]


class Sent:
    """What was published, and what a second connection saw at that moment."""

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []
        self.seen: list[Any] = []
        self.look: Look | None = None

    def brief(self) -> list[tuple[str, str, str]]:
        return [(m["type"], m["entity_id"], m["data"]["action"]) for m in self.messages]


@pytest.fixture
async def db(committed_db_session: AsyncSession) -> AsyncSession:
    await seed_categories(committed_db_session)
    await committed_db_session.commit()
    return committed_db_session


@pytest.fixture
def sent(db_engine, monkeypatch: pytest.MonkeyPatch) -> Sent:
    record = Sent()
    other_connection = async_sessionmaker(db_engine, class_=AsyncSession)

    async def publish(message: dict[str, Any]) -> None:
        record.messages.append(message)
        if record.look is not None:
            async with other_connection() as session:
                record.seen.append(await record.look(session))

    monkeypatch.setattr("app.services.broadcast_helpers.publish_message", publish)
    return record


@pytest.fixture(autouse=True)
def _no_background_jobs():
    """A new product's icon and name jobs announce their own results, later."""
    with (
        patch("app.api.endpoints.products.product_icons.schedule_icons"),
        patch("app.api.endpoints.products.display_names.schedule_display_names"),
    ):
        yield


async def _product(db: AsyncSession, **fields: Any) -> ProductMaster:
    product = ProductMaster(id=uuid4(), **{**NEW_PRODUCT, **fields})
    db.add(product)
    await db.commit()
    return product


def _category_name(category_id: str) -> Look:
    return lambda session: session.scalar(
        select(Category.display_name).where(Category.id == category_id)
    )


def _product_name(product_id: UUID | str) -> Look:
    return lambda session: session.scalar(
        select(ProductMaster.canonical_name).where(
            ProductMaster.id == UUID(str(product_id))
        )
    )


def _is_marked(product_id: UUID | str) -> Look:
    return lambda session: session.scalar(
        select(ProductMaster.icon_canonical_at.is_not(None)).where(
            ProductMaster.id == UUID(str(product_id))
        )
    )


def _open_food_facts(**kwargs: Any):
    return patch(
        "app.api.endpoints.products.enrich_product_from_off", new=AsyncMock(**kwargs)
    )


class TestCategories:
    async def test_create(self, client: AsyncClient, db, sent: Sent) -> None:
        sent.look = _category_name("baby_food")

        response = await client.post("/api/categories", json=NEW_CATEGORY)

        assert response.status_code == 201
        assert sent.brief() == [("category_update", "baby_food", "created")]
        assert sent.seen == ["Baby Food"]

    async def test_update(self, client: AsyncClient, db, sent: Sent) -> None:
        sent.look = _category_name("meat")

        response = await client.patch(
            "/api/categories/meat", json={"display_name": "Meat"}
        )

        assert response.status_code == 200
        assert sent.brief() == [("category_update", "meat", "updated")]
        assert sent.seen == ["Meat"]

    async def test_delete(self, client: AsyncClient, db, sent: Sent) -> None:
        sent.look = _category_name("snacks")

        response = await client.delete("/api/categories/snacks")

        assert response.status_code == 204
        assert sent.brief() == [("category_update", "snacks", "deleted")]
        assert sent.seen == [None]

    @pytest.mark.parametrize(
        ("method", "path", "body", "status"),
        [
            ("POST", "", {**NEW_CATEGORY, "id": "meat"}, 409),
            ("PATCH", "/nonexistent", {"display_name": "X"}, 404),
            ("PATCH", "/meat", {"display_name": None}, 400),
            ("DELETE", "/nonexistent", None, 404),
            ("DELETE", "/bread", None, 409),
        ],
        ids=["taken id", "no such", "refused value", "nothing to delete", "in use"],
    )
    async def test_nothing_when_refused(
        self,
        client: AsyncClient,
        db,
        sent: Sent,
        method: str,
        path: str,
        body: dict[str, Any] | None,
        status: int,
    ) -> None:
        await _product(db)  # in `bread`

        response = await client.request(method, f"/api/categories{path}", json=body)

        assert response.status_code == status
        assert sent.messages == []

    @pytest.mark.parametrize("body", [{}, {"display_name": "Meat & Poultry"}])
    async def test_nothing_when_the_update_changes_nothing(
        self, client: AsyncClient, db, sent: Sent, body: dict[str, Any]
    ) -> None:
        response = await client.patch("/api/categories/meat", json=body)

        assert response.status_code == 200
        assert sent.messages == []


class TestIconMarks:
    @pytest.fixture(autouse=True)
    def _curation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "ICON_CURATION_ENABLED", True)

    async def _drawn(self, db: AsyncSession) -> ProductMaster:
        return await _product(
            db, icon_status=IconStatus.READY.value, icon_seed=42, icon_image=b"png"
        )

    async def test_mark_and_unmark(self, client: AsyncClient, db, sent: Sent) -> None:
        product = await self._drawn(db)
        sent.look = _is_marked(product.id)
        url = f"/api/icon-library/marks/{product.id}"

        assert (await client.put(url)).status_code == 200
        assert sent.brief() == [("product_update", str(product.id), "icon_marked")]

        assert (await client.delete(url)).status_code == 200
        assert sent.brief()[1:] == [
            ("product_update", str(product.id), "icon_unmarked")
        ]
        assert sent.seen == [True, False]

    async def test_nothing_when_refused(
        self, client: AsyncClient, db, sent: Sent, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        plain = await _product(db)
        marks = "/api/icon-library/marks"

        assert (await client.put(f"{marks}/{plain.id}")).status_code == 409
        assert (await client.put(f"{marks}/{uuid4()}")).status_code == 404
        assert (await client.delete(f"{marks}/{uuid4()}")).status_code == 404
        monkeypatch.setattr(settings, "ICON_CURATION_ENABLED", False)
        assert (await client.put(f"{marks}/{plain.id}")).status_code == 404
        assert (await client.delete(f"{marks}/{plain.id}")).status_code == 404

        assert sent.messages == []

    async def test_nothing_when_there_was_no_mark_to_drop(
        self, client: AsyncClient, db, sent: Sent
    ) -> None:
        product = await self._drawn(db)

        response = await client.delete(f"/api/icon-library/marks/{product.id}")

        assert response.status_code == 200
        assert sent.messages == []


class TestProducts:
    async def test_create(self, client: AsyncClient, db, sent: Sent) -> None:
        sent.look = lambda session: session.scalar(
            select(func.count()).select_from(ProductMaster)
        )

        response = await client.post("/api/products", json=NEW_PRODUCT)

        assert response.status_code == 201
        assert sent.brief() == [("product_update", response.json()["id"], "created")]
        assert sent.seen == [1]

    async def test_delete(self, client: AsyncClient, db, sent: Sent) -> None:
        product = await _product(db)
        sent.look = _product_name(product.id)

        response = await client.delete(f"/api/products/{product.id}")

        assert response.status_code == 204
        assert sent.brief() == [("product_update", str(product.id), "deleted")]
        assert sent.seen == [None]

    async def test_enrich_creates_then_updates(
        self, client: AsyncClient, db, sent: Sent
    ) -> None:
        sent.look = lambda session: session.scalar(select(ProductMaster.canonical_name))
        url = f"/api/products/enrich?barcode={BARCODE}"

        with _open_food_facts(return_value=ENRICHED):
            created = await client.post(url)
        with _open_food_facts(return_value={**ENRICHED, "canonical_name": "Milk 1L"}):
            updated = await client.post(url)

        assert (created.status_code, updated.status_code) == (201, 200)
        product_id = created.json()["id"]
        assert sent.brief() == [
            ("product_update", product_id, "created"),
            ("product_update", product_id, "updated"),
        ]
        assert sent.seen == ["Valio Whole Milk 1L", "Milk 1L"]

    async def test_nothing_when_enriching_changes_nothing(
        self, client: AsyncClient, db, sent: Sent
    ) -> None:
        with _open_food_facts(return_value=ENRICHED):
            await client.post(f"/api/products/enrich?barcode={BARCODE}")
            sent.messages.clear()

            response = await client.post(f"/api/products/enrich?barcode={BARCODE}")

        assert response.status_code == 200
        assert sent.messages == []

    @pytest.mark.parametrize(
        ("error", "status"),
        [(OffProductNotFoundError(BARCODE), 404), (OffApiError("down"), 503)],
    )
    async def test_nothing_when_open_food_facts_has_no_answer(
        self, client: AsyncClient, db, sent: Sent, error: Exception, status: int
    ) -> None:
        with _open_food_facts(side_effect=error):
            response = await client.post(f"/api/products/enrich?barcode={BARCODE}")

        assert response.status_code == status
        assert sent.messages == []

    async def test_nothing_when_refused(
        self, client: AsyncClient, db, sent: Sent
    ) -> None:
        with _open_food_facts(return_value=ENRICHED):
            milk = (await client.post(f"/api/products/enrich?barcode={BARCODE}")).json()
        await client.post(
            f"/api/products/{milk['id']}/names", json={"name": "whole milk"}
        )
        stock = await client.post(
            "/api/inventory",
            json={
                "product_master_id": milk["id"],
                "initial_quantity": 1,
                "current_quantity": 1,
                "unit": "pcs",
                "purchase_date": "2026-12-20",
                "expiry_date": "2026-12-27",
            },
        )
        assert stock.status_code == 201, stock.text
        sent.messages.clear()

        bad_category = await client.post(
            "/api/products", json={**NEW_PRODUCT, "category": "nonexistent"}
        )
        in_use = await client.delete(f"/api/products/{milk['id']}")
        missing = await client.delete(f"/api/products/{uuid4()}")

        assert bad_category.status_code in (400, 409)
        assert (in_use.status_code, missing.status_code) == (409, 404)
        assert sent.messages == []
