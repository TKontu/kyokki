"""RC5: POST /api/shopping/generate with recipe sources end to end."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.idempotency_key import IdempotencyKey
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.recipe import LinkSource, Recipe, RecipeIngredient
from app.models.shopping_list_item import ShoppingListItem

URL = "/api/shopping/generate"
TODAY = date.today()


@pytest.fixture(autouse=True)
def broadcast():
    with patch(
        "app.api.endpoints.shopping.broadcast_shopping_list_update",
        new_callable=AsyncMock,
    ) as mock:
        yield mock


async def _product(
    db: AsyncSession,
    name: str,
    *,
    unit: str = "dl",
    min_stock: str | None = None,
) -> ProductMaster:
    unit_type = {"dl": "volume", "g": "weight", "pcs": "count"}[unit]
    product = ProductMaster(
        id=uuid4(),
        canonical_name=name,
        category="dairy",
        storage_type="refrigerator",
        default_shelf_life_days=7,
        unit_type=unit_type,
        default_unit=unit,
        min_stock_quantity=Decimal(min_stock) if min_stock is not None else None,
    )
    db.add(product)
    await db.commit()
    return product


async def _stock(
    db: AsyncSession, product: ProductMaster, quantity: str, *, unit: str = "dl"
) -> None:
    db.add(
        InventoryItem(
            id=uuid4(),
            product_master_id=product.id,
            initial_quantity=Decimal(quantity),
            current_quantity=Decimal(quantity),
            unit=unit,
            status="sealed",
            expiry_date=TODAY + timedelta(days=7),
            location="main_fridge",
        )
    )
    await db.commit()


async def _recipe(
    db: AsyncSession, name: str, *, servings: str = "4", ingredients: list[dict]
) -> Recipe:
    recipe = Recipe(
        id=uuid4(),
        name=name,
        servings=Decimal(servings),
        source="manual",
        language="en",
    )
    db.add(recipe)
    await db.flush()
    for idx, spec in enumerate(ingredients, start=1):
        db.add(
            RecipeIngredient(
                id=uuid4(),
                recipe_id=recipe.id,
                order=idx,
                name=spec["name"],
                amount=(
                    Decimal(spec["amount"]) if spec.get("amount") is not None else None
                ),
                unit=spec.get("unit"),
                optional=spec.get("optional", False),
                product_master_id=spec.get("product_master_id"),
                link_source=(
                    LinkSource.COOK.value
                    if spec.get("product_master_id") is not None
                    else None
                ),
            )
        )
    await db.commit()
    return recipe


async def _count(db: AsyncSession, model) -> int:
    return int((await db.execute(select(func.count()).select_from(model))).scalar())


class TestGenerateFromRecipes:
    async def test_single_recipe_adds_linked_and_unlinked_and_broadcasts(
        self, client: AsyncClient, seeded_db, broadcast
    ) -> None:
        milk = await _product(seeded_db, "Milk", unit="dl")
        milk_id = str(milk.id)
        await _stock(seeded_db, milk, "2", unit="dl")
        recipe = await _recipe(
            seeded_db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "6",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
                {"name": "Cardamom", "amount": "2", "unit": "tsp"},
                {
                    "name": "Optional garnish",
                    "amount": "1",
                    "unit": "pcs",
                    "optional": True,
                },
            ],
        )

        response = await client.post(
            URL, json={"sources": [{"recipe": {"id": str(recipe.id), "servings": 6}}]}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["dry_run"] is False
        assert len(body["added"]) == 2
        by_name = {line["name"]: line for line in body["added"]}
        # Milk: 6 * 1.5 = 9 dl required - 2 dl on hand = 7 dl.
        assert by_name["Milk"]["product_id"] == milk_id
        assert (by_name["Milk"]["need"], by_name["Milk"]["on_hand"]) == (7, 2)
        assert by_name["Milk"]["reason"] == "for recipe: Pancakes"
        # Cardamom: 2 * 1.5 = 3 tsp unlinked free-text.
        assert by_name["Cardamom"]["product_id"] is None
        assert (by_name["Cardamom"]["need"], by_name["Cardamom"]["unit"]) == (3, "tsp")
        assert by_name["Cardamom"]["reason"] == "for recipe: Pancakes"
        assert await _count(seeded_db, ShoppingListItem) == 2
        assert broadcast.await_count == 2

    async def test_multiple_recipes_and_low_stock_combined(
        self, client: AsyncClient, seeded_db, broadcast
    ) -> None:
        milk = await _product(seeded_db, "Milk", unit="dl", min_stock="6")
        await _stock(seeded_db, milk, "2", unit="dl")  # low_stock = 4
        r1 = await _recipe(
            seeded_db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "5",
                    "unit": "dl",
                    "product_master_id": milk.id,
                }
            ],
        )
        r2 = await _recipe(
            seeded_db,
            "Waffles",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "4",
                    "unit": "dl",
                    "product_master_id": milk.id,
                }
            ],
        )

        response = await client.post(
            URL,
            json={
                "sources": [
                    "low_stock",
                    {"recipe": {"id": str(r1.id)}},
                    {"recipe": {"id": str(r2.id)}},
                ]
            },
        )

        assert response.status_code == 200
        body = response.json()
        [line] = body["added"]
        # Recipes need 5 + 4 = 9 dl, on hand 2 -> shortage 7 > low_stock 4.
        assert line["need"] == 7
        assert "Pancakes" in line["reason"] and "Waffles" in line["reason"]
        assert await _count(seeded_db, ShoppingListItem) == 1
        broadcast.assert_awaited_once()

    async def test_dry_run_writes_and_broadcasts_nothing(
        self, client: AsyncClient, seeded_db, broadcast
    ) -> None:
        milk = await _product(seeded_db, "Milk", unit="dl")
        recipe = await _recipe(
            seeded_db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "5",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
                {"name": "Nutmeg", "amount": "1", "unit": "tsp"},
            ],
        )

        response = await client.post(
            URL,
            json={"sources": [{"recipe": {"id": str(recipe.id)}}], "dry_run": True},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["dry_run"] is True
        assert len(body["added"]) == 2
        assert all(line["item_id"] is None for line in body["added"])
        assert await _count(seeded_db, ShoppingListItem) == 0
        broadcast.assert_not_awaited()

    async def test_idempotency_key_replays_and_detects_conflict(
        self, client: AsyncClient, seeded_db, broadcast
    ) -> None:
        milk = await _product(seeded_db, "Milk", unit="dl")
        recipe = await _recipe(
            seeded_db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "4",
                    "unit": "dl",
                    "product_master_id": milk.id,
                }
            ],
        )
        headers = {"Idempotency-Key": "recipe-gen-1"}
        payload = {"sources": [{"recipe": {"id": str(recipe.id), "servings": 4}}]}

        first = await client.post(URL, json=payload, headers=headers)
        second = await client.post(URL, json=payload, headers=headers)

        assert (first.status_code, second.status_code) == (200, 200)
        assert second.json() == first.json()
        assert second.headers.get("Idempotent-Replayed") == "true"
        assert await _count(seeded_db, ShoppingListItem) == 1
        assert await _count(seeded_db, IdempotencyKey) == 1
        assert broadcast.await_count == 1

        conflict = await client.post(
            URL,
            json={"sources": [{"recipe": {"id": str(recipe.id), "servings": 8}}]},
            headers=headers,
        )
        assert conflict.status_code == 409
        assert conflict.json()["detail"]["code"] == "conflict"

    @pytest.mark.parametrize(
        "sources",
        [
            [{"recipe": {}}],
            [{"recipe": {"id": "not-a-uuid"}}],
            [{"recipe": {"id": str(uuid4()), "servings": 0}}],
            [{"recipe": {"id": str(uuid4()), "servings": -1}}],
            [{"recipe": {"id": str(uuid4()), "servings": False}}],
            [{"recipe": {"id": str(uuid4()), "servings": "4"}}],
            [{"recipe": {"id": str(uuid4()), "unknown": 1}}],
            [{"recipe": {"id": str(uuid4())}, "extra": True}],
        ],
    )
    async def test_invalid_recipe_sources_return_400_invalid(
        self, client: AsyncClient, seeded_db, broadcast, sources
    ) -> None:
        response = await client.post(URL, json={"sources": sources})

        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "invalid"
        assert await _count(seeded_db, ShoppingListItem) == 0
        broadcast.assert_not_awaited()

    async def test_unknown_recipe_id_returns_404_not_found(
        self, client: AsyncClient, seeded_db, broadcast
    ) -> None:
        milk = await _product(seeded_db, "Milk", unit="dl", min_stock="10")
        await _stock(seeded_db, milk, "2", unit="dl")
        missing_id = str(uuid4())

        response = await client.post(
            URL, json={"sources": ["low_stock", {"recipe": {"id": missing_id}}]}
        )

        assert response.status_code == 404
        detail = response.json()["detail"]
        assert detail["code"] == "not_found"
        assert missing_id in detail["message"]
        assert await _count(seeded_db, ShoppingListItem) == 0
        broadcast.assert_not_awaited()
