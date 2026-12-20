"""Post-MVP frontier item 13, phase 2: display names on Gone and shopping rows.

Operator ruling (2026-10-02): the system gets a selectable display language; receipts and
their printed text stay as scanned. Phase 1 (#162) carried a product's per-language name onto
inventory items (`product_display_names`); this is the same carry onto the two other places a
product's name shows up read-only - the consumption log (Gone) and the shopping list.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product_master import ProductMaster
from app.schemas.runout import RunoutProduct
from app.services.catalog_estimates import Estimate


async def _product(
    client: AsyncClient, name: str = "Milk", *, category: str = "dairy"
) -> dict:
    response = await client.post(
        "/api/products",
        json={
            "canonical_name": name,
            "category": category,
            "storage_type": "refrigerator",
            "default_shelf_life_days": 7,
            "unit_type": "volume",
            "default_unit": "dl",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _set_finnish_name(client: AsyncClient, product_id: str, name: str) -> None:
    response = await client.patch(
        f"/api/products/{product_id}", json={"display_names": {"fi": name}}
    )
    assert response.status_code == 200, response.text


class TestShoppingItemDisplayNames:
    async def test_an_item_linked_to_a_named_product_carries_its_display_names(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client)
        await _set_finnish_name(client, product["id"], "Maito")

        response = await client.post(
            "/api/shopping/",
            json={
                "product_master_id": product["id"],
                "name": product["canonical_name"],
                "quantity": "2",
                "unit": "dl",
            },
        )

        assert response.status_code == 201, response.text
        assert response.json()["product_display_names"] == {"fi": "Maito"}

    async def test_a_free_text_item_carries_an_empty_map(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        response = await client.post(
            "/api/shopping/",
            json={"name": "Tin foil", "quantity": "1", "unit": "pcs"},
        )

        assert response.status_code == 201, response.text
        assert response.json()["product_display_names"] == {}

    async def test_an_item_whose_product_has_no_display_name_carries_an_empty_map(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client, "Oat milk")

        response = await client.post(
            "/api/shopping/",
            json={
                "product_master_id": product["id"],
                "name": product["canonical_name"],
                "quantity": "1",
                "unit": "dl",
            },
        )

        assert response.status_code == 201, response.text
        assert response.json()["product_display_names"] == {}

    async def test_a_cook_renamed_item_keeps_an_empty_map_so_its_own_wording_is_kept(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        """A row whose `name` no longer matches the product's canonical name - the cook
        retyped it - must not have a translation substituted over that wording."""
        product = await _product(client)
        await _set_finnish_name(client, product["id"], "Maito")

        response = await client.post(
            "/api/shopping/",
            json={
                "product_master_id": product["id"],
                "name": "Semi-skimmed, the good one",
                "quantity": "2",
                "unit": "dl",
            },
        )

        assert response.status_code == 201, response.text
        assert response.json()["product_display_names"] == {}
        assert response.json()["name"] == "Semi-skimmed, the good one"

    async def test_the_names_still_show_reading_the_list_back(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client)
        await _set_finnish_name(client, product["id"], "Maito")
        created = await client.post(
            "/api/shopping/",
            json={
                "product_master_id": product["id"],
                "name": product["canonical_name"],
                "quantity": "2",
                "unit": "dl",
            },
        )
        assert created.status_code == 201, created.text

        listed = await client.get("/api/shopping/")
        assert listed.status_code == 200
        (item,) = [row for row in listed.json() if row["id"] == created.json()["id"]]
        assert item["product_display_names"] == {"fi": "Maito"}

    async def test_the_names_still_show_after_an_update(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client)
        await _set_finnish_name(client, product["id"], "Maito")
        created = await client.post(
            "/api/shopping/",
            json={
                "product_master_id": product["id"],
                "name": product["canonical_name"],
                "quantity": "2",
                "unit": "dl",
            },
        )
        assert created.status_code == 201, created.text

        updated = await client.patch(
            f"/api/shopping/{created.json()['id']}", json={"quantity": "3"}
        )

        assert updated.status_code == 200, updated.text
        assert updated.json()["product_display_names"] == {"fi": "Maito"}


class TestConsumptionLogDisplayNames:
    async def test_a_discarded_items_row_carries_its_products_display_names(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client, "Yoghurt")
        await _set_finnish_name(client, product["id"], "Jogurtti")

        created = await client.post(
            "/api/inventory",
            json={
                "product_master_id": product["id"],
                "initial_quantity": 10,
                "current_quantity": 10,
                "unit": "dl",
                "expiry_date": str(date.today() + timedelta(days=7)),
            },
        )
        assert created.status_code == 201, created.text

        discarded = await client.patch(
            f"/api/inventory/{created.json()['id']}", json={"status": "discarded"}
        )
        assert discarded.status_code == 200, discarded.text

        logged = await client.get("/api/consumption-log")
        assert logged.status_code == 200
        (row,) = [
            entry
            for entry in logged.json()
            if entry["inventory_item_id"] == created.json()["id"]
        ]
        assert row["product_display_names"] == {"fi": "Jogurtti"}

    async def test_a_row_whose_product_has_no_display_name_carries_an_empty_map(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client, "Rye bread")

        created = await client.post(
            "/api/inventory",
            json={
                "product_master_id": product["id"],
                "initial_quantity": 10,
                "current_quantity": 10,
                "unit": "dl",
                "expiry_date": str(date.today() + timedelta(days=7)),
            },
        )
        assert created.status_code == 201, created.text

        discarded = await client.patch(
            f"/api/inventory/{created.json()['id']}", json={"status": "discarded"}
        )
        assert discarded.status_code == 200, discarded.text

        logged = await client.get("/api/consumption-log")
        (row,) = [
            entry
            for entry in logged.json()
            if entry["inventory_item_id"] == created.json()["id"]
        ]
        assert row["product_display_names"] == {}


class TestReceiptDisplayNames:
    async def test_receipt_and_audit_carry_display_names_at_response_time(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        from uuid import uuid4

        from app.models.inventory_item import InventoryItem
        from app.models.receipt import Receipt

        milk = await _product(client, "Milk")
        pie = await _product(client, "Karelian pie")
        plain = await _product(client, "Butter")
        await _set_finnish_name(client, milk["id"], "Maito")
        await _set_finnish_name(client, pie["id"], "Karjalanpiirakka")

        receipt_id = uuid4()
        receipt = Receipt(
            id=receipt_id,
            store_chain="s-group",
            purchase_date=date.today(),
            image_path="data/receipts/none.jpg",
            processing_status="completed",
            items_extracted=3,
            items_matched=1,
            ocr_structured={
                "lines": [
                    {
                        "name": "MAITO 1L",
                        "generic_name": "Milk",
                        "quantity": 1,
                        "unit": "pcs",
                        "category": "dairy",
                        "product_id": milk["id"],
                        "product_name": "Milk",
                        "match_source": "alias",
                        "resolution": {
                            "product_id": milk["id"],
                            "source": "alias",
                            "verified": True,
                            "suggestion": None,
                        },
                    },
                    {
                        "name": "RIISIPIIRAKKA",
                        "generic_name": "Rice pie",
                        "quantity": 1,
                        "unit": "pcs",
                        "category": "bread",
                        "product_id": None,
                        "product_name": None,
                        "match_source": "none",
                        "resolution": {
                            "product_id": None,
                            "source": "none",
                            "verified": False,
                            "suggestion": {
                                "product_id": pie["id"],
                                "product_name": "Karelian pie",
                                "reason": "selected",
                            },
                        },
                    },
                    {
                        "name": "VOI 500G",
                        "generic_name": "Butter",
                        "quantity": 1,
                        "unit": "pcs",
                        "category": "dairy",
                        "product_id": plain["id"],
                        "product_name": "Butter",
                        "match_source": "alias",
                        "resolution": {
                            "product_id": plain["id"],
                            "source": "alias",
                            "verified": True,
                            "suggestion": None,
                        },
                    },
                ]
            },
        )
        seeded_db.add(receipt)
        seeded_db.add(
            InventoryItem(
                id=uuid4(),
                product_master_id=milk["id"],
                receipt_id=receipt_id,
                receipt_line_index=0,
                receipt_line_text="MAITO 1L",
                initial_quantity=1,
                current_quantity=1,
                unit="pcs",
                expiry_date=date.today() + timedelta(days=7),
            )
        )
        await seeded_db.commit()

        got = await client.get(f"/api/receipts/{receipt_id}")
        assert got.status_code == 200, got.text
        items = got.json()["items"]
        assert items[0]["product_display_names"] == {"fi": "Maito"}
        assert items[1]["product_display_names"] == {}
        assert items[1]["suggestion"]["product_display_names"] == {
            "fi": "Karjalanpiirakka"
        }
        assert items[2]["product_display_names"] == {}

        # Updating the Finnish name afterwards is reflected immediately (not stored on the line)
        await _set_finnish_name(client, milk["id"], "Täysmaito")
        got_again = await client.get(f"/api/receipts/{receipt_id}")
        assert got_again.status_code == 200
        assert got_again.json()["items"][0]["product_display_names"] == {
            "fi": "Täysmaito"
        }

        receipt.processing_status = "confirmed"
        await seeded_db.commit()
        audit = await client.get(f"/api/receipts/{receipt_id}/audit")
        assert audit.status_code == 200, audit.text
        assert audit.json()["lines"][0]["items"][0]["product_display_names"] == {
            "fi": "Täysmaito"
        }


@contextmanager
def _statements(db: AsyncSession) -> Iterator[list[str]]:
    """Every SQL statement sent while the block runs."""
    sent: list[str] = []
    engine = db.bind.sync_engine

    def record(conn, cursor, statement, *args) -> None:
        sent.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield sent
    finally:
        event.remove(engine, "before_cursor_execute", record)


class TestUndoDisplayNames:
    """FI3: the header's Undo names the food in the cook's language."""

    async def _item(self, client: AsyncClient, product: dict) -> str:
        response = await client.post(
            "/api/inventory",
            json={
                "product_master_id": product["id"],
                "initial_quantity": 10,
                "current_quantity": 10,
                "unit": "dl",
                "expiry_date": str(date.today() + timedelta(days=7)),
            },
        )
        assert response.status_code == 201, response.text
        return str(response.json()["id"])

    async def _discard(self, client: AsyncClient, ids: list[str]) -> None:
        response = await client.post("/api/inventory/discard", json={"ids": ids})
        assert response.status_code == 200, response.text

    async def test_a_step_carries_the_products_names_beside_its_own(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client)
        await _set_finnish_name(client, product["id"], "Maito")
        await self._discard(client, [await self._item(client, product)])

        step = (await client.get("/api/inventory/undo")).json()["steps"][0]

        assert step["product_name"] == "Milk"
        assert step["product_display_names"] == {"fi": "Maito"}

    async def test_a_product_without_a_name_sends_an_empty_map(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        await self._discard(
            client, [await self._item(client, await _product(client, "Cream"))]
        )

        step = (await client.get("/api/inventory/undo")).json()["steps"][0]

        assert step["product_display_names"] == {}

    async def test_a_cleared_shelf_asks_no_more_than_one_item_does(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        async def preview_after_discarding(count: int) -> tuple[int, int]:
            ids = []
            for index in range(count):
                product = await _product(client, f"Shelf {count} {index}")
                await _set_finnish_name(client, product["id"], f"Hylly {count} {index}")
                ids.append(await self._item(client, product))
            await self._discard(client, ids)
            seeded_db.expunge_all()
            with _statements(seeded_db) as sent:
                steps = (await client.get("/api/inventory/undo")).json()["steps"]
            assert all(step["product_display_names"] for step in steps)
            return len(steps), len(sent)

        one, asked_for_one = await preview_after_discarding(1)
        six, asked_for_six = await preview_after_discarding(6)

        assert (one, six) == (1, 6)
        assert asked_for_six == asked_for_one


class TestGenerateDisplayNames:
    """FI3: the list generator's lines, as the sheet shows them before anything is added."""

    async def _short(self, client: AsyncClient, name: str, finnish: str | None) -> dict:
        product = await _product(client, name)
        if finnish:
            await _set_finnish_name(client, product["id"], finnish)
        response = await client.patch(
            f"/api/products/{product['id']}", json={"min_stock_quantity": 5}
        )
        assert response.status_code == 200, response.text
        return product

    async def _generate(
        self, client: AsyncClient, sources: list[str], *, dry_run: bool = True
    ) -> dict:
        response = await client.post(
            "/api/shopping/generate", json={"sources": sources, "dry_run": dry_run}
        )
        assert response.status_code == 200, response.text
        return response.json()

    async def test_a_low_stock_line_carries_the_products_names(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        await self._short(client, "Milk", "Maito")
        await self._short(client, "Cream", None)

        for dry_run in (True, False):
            body = await self._generate(client, ["low_stock"], dry_run=dry_run)
            lines = {line["name"]: line for line in body["added"]}

            assert lines["Milk"]["product_display_names"] == {"fi": "Maito"}
            assert lines["Cream"]["product_display_names"] == {}

    async def test_a_run_out_line_carries_them_too(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        product = await _product(client)
        await _set_finnish_name(client, product["id"], "Maito")
        forecast = RunoutProduct(
            product_id=product["id"],
            name="Milk",
            unit="dl",
            active_stock=Decimal(2),
            daily_rate=Decimal(1),
            days_left=2,
            expires_first=False,
            runs_out_on=date.today() + timedelta(days=2),
            status="forecast",
        )

        with patch(
            "app.services.runout.forecast",
            new_callable=AsyncMock,
            return_value=[forecast],
        ):
            body = await self._generate(client, ["runout"])

        assert body["added"][0]["product_display_names"] == {"fi": "Maito"}

    async def test_the_names_add_no_query_per_line(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        async def names_asked_for(expected: int) -> int:
            seeded_db.expunge_all()
            with _statements(seeded_db) as sent:
                body = await self._generate(client, ["low_stock"])
            assert len(body["added"]) == expected
            return sum("FROM product_display_name" in statement for statement in sent)

        await self._short(client, "Short 0", "Lyhyt 0")
        one = await names_asked_for(1)
        for index in range(1, 6):
            await self._short(client, f"Short {index}", f"Lyhyt {index}")

        assert await names_asked_for(6) == one


class TestEstimateDisplayNames:
    """FI3: the products page's proposal, which names products the search may have hidden."""

    async def test_a_proposed_change_carries_the_products_names(
        self, client: AsyncClient, seeded_db: AsyncSession
    ) -> None:
        # A product whose shelf life is a category placeholder, as a receipt creates it
        product = await _product(client)
        await _set_finnish_name(client, product["id"], "Maito")
        await seeded_db.execute(
            update(ProductMaster).values(shelf_life_source="category")
        )
        await seeded_db.commit()

        with patch(
            "app.services.catalog_estimates.estimate_shelf_lives",
            new_callable=AsyncMock,
            return_value=[
                Estimate(
                    id=product["id"], shelf_life_days=3, opened_shelf_life_days=None
                )
            ],
        ):
            response = await client.post("/api/products/estimate")

        assert response.status_code == 200, response.text
        change = response.json()["changes"][0]
        assert change["canonical_name"] == "Milk"
        assert change["product_display_names"] == {"fi": "Maito"}
