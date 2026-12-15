"""Post-MVP frontier item 13, phase 2: display names on Gone and shopping rows.

Operator ruling (2026-10-02): the system gets a selectable display language; receipts and
their printed text stay as scanned. Phase 1 (#162) carried a product's per-language name onto
inventory items (`product_display_names`); this is the same carry onto the two other places a
product's name shows up read-only - the consumption log (Gone) and the shopping list.
"""

from datetime import date, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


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
