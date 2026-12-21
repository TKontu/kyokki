"""DB-backed API tests for RC6 recipe ingredient substitutions."""

import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import httpx
from httpx import AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.product_master import set_display_name
from app.crud.product_name import learn_product_name
from app.db.seed_categories import seed_categories
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.product_name import ProductName
from app.models.recipe import RecipeIngredient, RecipeSwap
from app.models.store_product_alias import StoreProductAlias


async def _make_product(
    db: AsyncSession,
    name: str,
    *,
    category: str = "dairy",
    default_unit: str = "dl",
    unit_type: str = "volume",
    fi_name: str | None = None,
) -> ProductMaster:
    await seed_categories(db)
    product = ProductMaster(
        canonical_name=name,
        category=category,
        storage_type="refrigerator",
        default_shelf_life_days=14,
        unit_type=unit_type,
        default_unit=default_unit,
        default_quantity=Decimal("5"),
    )
    db.add(product)
    await db.flush()
    await learn_product_name(db, product, name, source="canonical")
    if fi_name is not None:
        await set_display_name(db, product, language="fi", name=fi_name, source="cook")
    await db.commit()
    await db.refresh(product)
    return product


async def _add_stock(
    db: AsyncSession,
    product: ProductMaster,
    quantity: Decimal | str,
    unit: str,
    *,
    expiry_date: date | None = None,
    status: str = "sealed",
) -> InventoryItem:
    item = InventoryItem(
        product_master_id=product.id,
        initial_quantity=Decimal(str(quantity)),
        current_quantity=Decimal(str(quantity)),
        unit=unit,
        status=status,
        expiry_date=expiry_date or (date.today() + timedelta(days=10)),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def _create_recipe(
    client: AsyncClient,
    name: str,
    ingredients: list[dict],
    *,
    servings: str = "2",
) -> dict:
    with patch("app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock):
        resp = await client.post(
            "/api/recipes",
            json={
                "name": name,
                "servings": servings,
                "ingredients": ingredients,
            },
        )
    assert resp.status_code == 201, resp.text
    return resp.json()


class TestConfirmAndDeleteSwaps:
    async def test_confirm_upsert_and_delete_never_mutate_links_or_aliases(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        sour_cream = await _make_product(test_db, "Sour cream", fi_name="Smetana")
        sour_cream_id = sour_cream.id
        greek = await _make_product(
            test_db, "Greek yoghurt", fi_name="Kreikkalainen jogurtti"
        )
        recipe = await _create_recipe(
            client,
            "Borscht",
            [{"name": "Sour cream", "amount": "2", "unit": "dl"}],
        )
        recipe_id = recipe["id"]
        ing = recipe["ingredients"][0]
        ing_id = ing["id"]
        assert ing["product_id"] == str(sour_cream.id)

        aliases_before = (
            (await test_db.execute(select(StoreProductAlias))).scalars().all()
        )
        names_before = (await test_db.execute(select(ProductName))).scalars().all()

        # Confirm swap with default ratio=1.0
        with patch(
            "app.services.recipe_swaps.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_bc:
            resp = await client.post(
                f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps",
                json={"product_id": str(greek.id)},
            )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["recipe_ingredient_id"] == ing_id
        assert body["product_id"] == str(greek.id)
        assert body["product_name"] == "Greek yoghurt"
        assert body["product_name_fi"] == "Kreikkalainen jogurtti"
        assert Decimal(str(body["ratio"])) == Decimal("1")
        mock_bc.assert_awaited_once()
        swap_id = body["id"]

        # Upsert same swap with new ratio=1.25
        with patch(
            "app.services.recipe_swaps.broadcast_recipe_update", new_callable=AsyncMock
        ):
            resp2 = await client.post(
                f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps",
                json={"product_id": str(greek.id), "ratio": "1.25"},
            )
        assert resp2.status_code == 201, resp2.text
        assert resp2.json()["id"] == swap_id
        assert Decimal(str(resp2.json()["ratio"])) == Decimal("1.25")

        # Verify recipe_ingredient.product_master_id, aliases, and product_name untouched
        test_db.expire_all()
        ri_row = await test_db.get(RecipeIngredient, UUID(ing_id))
        assert ri_row is not None
        assert ri_row.product_master_id == sour_cream_id
        assert ri_row.link_source == "exact_key"

        aliases_after = (
            (await test_db.execute(select(StoreProductAlias))).scalars().all()
        )
        names_after = (await test_db.execute(select(ProductName))).scalars().all()
        assert len(aliases_after) == len(aliases_before)
        assert len(names_after) == len(names_before)

        # Delete swap
        with patch(
            "app.services.recipe_swaps.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_del_bc:
            del_resp = await client.delete(
                f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps/{swap_id}"
            )
        assert del_resp.status_code == 204
        mock_del_bc.assert_awaited_once()

        assert await test_db.get(RecipeSwap, UUID(swap_id)) is None

        # Deleting again returns 404
        del_again = await client.delete(
            f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps/{swap_id}"
        )
        assert del_again.status_code == 404

    async def test_confirm_validates_not_found_and_positive_ratio(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        sour_cream = await _make_product(test_db, "Sour cream")
        recipe = await _create_recipe(
            client,
            "Soup",
            [{"name": "Sour cream", "amount": "1", "unit": "dl"}],
        )
        recipe_id = recipe["id"]
        ing_id = recipe["ingredients"][0]["id"]

        # Unknown product -> 404
        r_prod = await client.post(
            f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps",
            json={"product_id": str(uuid4())},
        )
        assert r_prod.status_code == 404

        # Unknown ingredient -> 404
        r_ing = await client.post(
            f"/api/recipes/{recipe_id}/ingredients/{uuid4()}/swaps",
            json={"product_id": str(sour_cream.id)},
        )
        assert r_ing.status_code == 404

        # Non-positive ratio -> 422
        r_bad = await client.post(
            f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps",
            json={"product_id": str(sour_cream.id), "ratio": "0"},
        )
        assert r_bad.status_code == 422


class TestListSwapsRankingAndModelSuggestion:
    async def test_ranking_confirmed_then_neighbour_by_expiry_then_same_category_and_no_llm(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        today = date.today()
        sour_cream = await _make_product(test_db, "Sour cream", category="dairy")
        # Confirmed swap (even if not a neighbour)
        confirmed_prod = await _make_product(test_db, "Coconut milk", category="pantry")
        # Neighbours in stock with different expiry dates
        quark_soon = await _make_product(
            test_db, "Quark", category="dairy", fi_name="Maitorahka"
        )
        greek_later = await _make_product(test_db, "Greek yoghurt", category="dairy")
        # Out-of-stock neighbour -> must NOT appear
        await _make_product(test_db, "Crème fraîche", category="dairy")
        # Same category (dairy) but not in cultured dairy neighbour group
        eggs_soon = await _make_product(
            test_db, "Eggs", category="dairy", default_unit="pcs", unit_type="count"
        )
        butter_later = await _make_product(
            test_db, "Butter", category="dairy", default_unit="g", unit_type="weight"
        )
        # Unrelated category in stock -> must NOT appear when suggest=false
        rice = await _make_product(
            test_db, "Rice", category="pantry", default_unit="g", unit_type="weight"
        )

        await _add_stock(
            test_db,
            confirmed_prod,
            "4",
            "dl",
            expiry_date=today + timedelta(days=30),
        )
        await _add_stock(
            test_db, quark_soon, "2", "dl", expiry_date=today + timedelta(days=2)
        )
        await _add_stock(
            test_db, greek_later, "5", "dl", expiry_date=today + timedelta(days=8)
        )
        await _add_stock(
            test_db, eggs_soon, "6", "pcs", expiry_date=today + timedelta(days=3)
        )
        await _add_stock(
            test_db, butter_later, "250", "g", expiry_date=today + timedelta(days=20)
        )
        await _add_stock(
            test_db, rice, "500", "g", expiry_date=today + timedelta(days=100)
        )

        recipe = await _create_recipe(
            client,
            "Dip",
            [{"name": "Sour cream", "amount": "2", "unit": "dl"}],
        )
        recipe_id = recipe["id"]
        ing_id = recipe["ingredients"][0]["id"]

        with patch(
            "app.services.recipe_swaps.broadcast_recipe_update", new_callable=AsyncMock
        ):
            c_resp = await client.post(
                f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps",
                json={"product_id": str(confirmed_prod.id), "ratio": "0.8"},
            )
        assert c_resp.status_code == 201

        with patch(
            "app.services.recipe_swaps.post_chat", new_callable=AsyncMock
        ) as mock_llm:
            resp = await client.get(
                f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps"
            )
        assert resp.status_code == 200, resp.text
        mock_llm.assert_not_awaited()

        candidates = resp.json()["candidates"]
        got = [(c["product_name"], c["source"]) for c in candidates]
        assert got == [
            ("Coconut milk", "confirmed"),
            ("Quark", "neighbour"),
            ("Greek yoghurt", "neighbour"),
            ("Eggs", "same_category"),
            ("Butter", "same_category"),
        ]
        assert candidates[0]["swap_id"] is not None
        assert Decimal(str(candidates[0]["ratio"])) == Decimal("0.8")
        assert candidates[1]["product_name_fi"] == "Maitorahka"
        assert all(c["product_id"] != str(sour_cream.id) for c in candidates)

    async def test_suggest_true_calls_llm_filters_to_in_stock_and_degrades_gracefully(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        today = date.today()
        await _make_product(test_db, "Parmesan", category="cheese")
        nutritional_yeast = await _make_product(
            test_db, "Nutritional yeast", category="pantry"
        )
        out_of_stock_pecorino = await _make_product(
            test_db, "Pecorino", category="cheese"
        )
        await _add_stock(
            test_db,
            nutritional_yeast,
            "100",
            "g",
            expiry_date=today + timedelta(days=60),
        )

        recipe = await _create_recipe(
            client,
            "Pesto",
            [{"name": "Parmesan", "amount": "50", "unit": "g"}],
        )
        recipe_id = recipe["id"]
        ing_id = recipe["ingredients"][0]["id"]

        # Model returns one valid in-stock product, one out-of-stock product, and one bogus UUID
        llm_payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "swaps": [
                                    {
                                        "product_id": str(nutritional_yeast.id),
                                        "ratio": 0.5,
                                        "reason": "Savoury umami substitute",
                                    },
                                    {
                                        "product_id": str(out_of_stock_pecorino.id),
                                        "ratio": 1.0,
                                        "reason": "Out of stock — must be filtered",
                                    },
                                    {
                                        "product_id": str(uuid4()),
                                        "ratio": 1.0,
                                        "reason": "Invented — must be filtered",
                                    },
                                ]
                            }
                        )
                    }
                }
            ]
        }
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=llm_payload)

        with patch(
            "app.services.recipe_swaps.post_chat",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_llm:
            resp = await client.get(
                f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps",
                params={"suggest": "true"},
            )
        assert resp.status_code == 200, resp.text
        mock_llm.assert_awaited_once()
        candidates = resp.json()["candidates"]
        assert len(candidates) == 1
        assert candidates[0]["product_id"] == str(nutritional_yeast.id)
        assert candidates[0]["source"] == "model"
        assert candidates[0]["in_stock"] is True
        assert Decimal(str(candidates[0]["ratio"])) == Decimal("0.5")
        assert candidates[0]["reason"] == "Savoury umami substitute"

        # Graceful degradation when LLM gateway fails
        with patch(
            "app.services.recipe_swaps.post_chat",
            new_callable=AsyncMock,
            side_effect=httpx.ConnectError("gateway down"),
        ):
            resp_fail = await client.get(
                f"/api/recipes/{recipe_id}/ingredients/{ing_id}/swaps",
                params={"suggest": "true"},
            )
        assert resp_fail.status_code == 200
        assert resp_fail.json()["candidates"] == []


class TestAvailabilityIntegrationWithSwaps:
    async def test_availability_and_cookable_report_confirmed_swaps_honestly(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        today = date.today()
        flour = await _make_product(
            test_db,
            "Wheat flour",
            category="pantry",
            default_unit="g",
            unit_type="weight",
        )
        milk = await _make_product(test_db, "Milk", category="dairy")
        oat = await _make_product(
            test_db, "Oat drink", category="dairy", fi_name="Kaurajuoma"
        )

        await _add_stock(
            test_db, flour, "500", "g", expiry_date=today + timedelta(days=90)
        )
        await _add_stock(
            test_db, oat, "10", "dl", expiry_date=today + timedelta(days=5)
        )

        recipe = await _create_recipe(
            client,
            "Pancakes",
            [
                {"name": "Wheat flour", "amount": "200", "unit": "g"},
                {"name": "Milk", "amount": "4", "unit": "dl"},
            ],
        )
        recipe_id = recipe["id"]
        milk_ing_id = next(
            i["id"] for i in recipe["ingredients"] if i["name"] == "Milk"
        )
        assert milk.id is not None

        # Confirm oat drink as swap for milk
        with patch(
            "app.services.recipe_swaps.broadcast_recipe_update", new_callable=AsyncMock
        ):
            swap_resp = await client.post(
                f"/api/recipes/{recipe_id}/ingredients/{milk_ing_id}/swaps",
                json={"product_id": str(oat.id), "ratio": "1"},
            )
        assert swap_resp.status_code == 201

        # Single-recipe availability
        avail_resp = await client.get(f"/api/recipes/{recipe_id}/availability")
        assert avail_resp.status_code == 200, avail_resp.text
        avail = avail_resp.json()
        assert avail["cookable"] is False
        assert avail["available_ratio"] == 0.5
        assert avail["cookable_with_swaps"] is True
        assert avail["swaps_needed_count"] == 1

        milk_avail = next(
            i for i in avail["ingredients"] if i["ingredient_id"] == milk_ing_id
        )
        assert milk_avail["status"] == "missing"
        assert len(milk_avail["confirmed_swaps"]) == 1
        assert milk_avail["confirmed_swaps"][0]["product_id"] == str(oat.id)
        assert milk_avail["confirmed_swaps"][0]["product_name_fi"] == "Kaurajuoma"
        assert milk_avail["confirmed_swaps"][0]["covers_requirement"] is True

        # Cookable list also reports it honestly with bounded queries (no N+1)
        for idx in range(3):
            await _create_recipe(
                client,
                f"Extra Recipe {idx}",
                [{"name": "Wheat flour", "amount": "100", "unit": "g"}],
            )

        statements: list[str] = []

        def _count(_conn, _cursor, statement, _params, _ctx, _many):
            statements.append(statement)

        conn = await test_db.connection()
        sync_conn = conn.sync_connection
        assert sync_conn is not None
        event.listen(sync_conn, "before_cursor_execute", _count)
        try:
            cookable_resp = await client.get("/api/recipes/cookable")
        finally:
            event.remove(sync_conn, "before_cursor_execute", _count)

        assert cookable_resp.status_code == 200
        # Bounded bulk queries (no N+1 across 4 recipes)
        assert len(statements) <= 12
        pancakes = next(r for r in cookable_resp.json() if r["recipe_id"] == recipe_id)
        assert pancakes["cookable"] is False
        assert pancakes["cookable_with_swaps"] is True
        assert pancakes["swaps_needed_count"] == 1
