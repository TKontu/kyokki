"""API endpoint tests for /api/recipes (RC1)."""

from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_tokens import hash_secret
from app.core.config import settings
from app.crud.product_name import learn_product_name
from app.db.seed_categories import seed_categories
from app.models.product_master import ProductMaster
from app.models.recipe import Ingredient, LinkSource

READ_SECRET = "recipes-read-secret-0123456789"
WRITE_SECRET = "recipes-write-secret-9876543210"


async def _make_product(
    db: AsyncSession, name: str, *, category: str = "pantry"
) -> ProductMaster:
    await seed_categories(db)
    product = ProductMaster(
        canonical_name=name,
        category=category,
        storage_type="pantry",
        default_shelf_life_days=30,
        unit_type="weight",
        default_unit="g",
        default_quantity=Decimal("500"),
    )
    db.add(product)
    await db.flush()
    await learn_product_name(db, product, name, source="canonical")
    await db.commit()
    await db.refresh(product)
    return product


class TestRecipesAPI:
    async def test_crud_unit_conversion_broadcasts_and_scaling(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        milk = await _make_product(test_db, "Whole milk", category="dairy")

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            create_resp = await client.post(
                "/api/recipes",
                json={
                    "name": "Finnish Pancakes",
                    "description": "Oven baked pannukakku",
                    "servings": 4,
                    "total_time_minutes": 45,
                    "active_time_minutes": 10,
                    "difficulty": "easy",
                    "tags": ["dessert", "finnish"],
                    "language": "en",
                    "sections": [{"name": "Batter", "order": 0}],
                    "steps": [
                        {
                            "order": 0,
                            "text": "Whisk ingredients and rest.",
                            "section_index": 0,
                            "timer_min_seconds": 1500,
                            "timer_max_seconds": 1800,
                            "completion_criterion": "Golden brown edges",
                        }
                    ],
                    "ingredients": [
                        {
                            "name": "Whole milk",
                            "amount": 0.8,
                            "unit": "l",
                            "section_index": 0,
                            "step_index": 0,
                        },
                        {
                            "name": "Wheat flour",
                            "amount": 0.25,
                            "unit": "kg",
                            "section_index": 0,
                        },
                        {
                            "name": "Salt",
                            "note": "a pinch",
                            "optional": True,
                        },
                    ],
                },
            )

        assert create_resp.status_code == 201, create_resp.text
        body = create_resp.json()
        recipe_id = body["id"]
        assert body["name"] == "Finnish Pancakes"
        assert body["servings"] == 4.0
        assert isinstance(body["servings"], float | int)
        assert body["scaled_servings"] is None
        assert len(body["sections"]) == 1
        assert len(body["steps"]) == 1
        assert body["steps"][0]["section_id"] == body["sections"][0]["id"]
        assert len(body["ingredients"]) == 3

        # DEC-1 conversion on write: 0.8 l -> 8.0 dl, 0.25 kg -> 250.0 g
        milk_ing = body["ingredients"][0]
        assert milk_ing["amount"] == 8.0
        assert milk_ing["unit"] == "dl"
        assert milk_ing["product_id"] == str(milk.id)
        assert milk_ing["product_name"] == "Whole milk"
        assert milk_ing["link_source"] == "exact_key"

        flour_ing = body["ingredients"][1]
        assert flour_ing["amount"] == 250.0
        assert flour_ing["unit"] == "g"
        assert flour_ing["product_id"] is None
        assert flour_ing["link_source"] is None

        salt_ing = body["ingredients"][2]
        assert salt_ing["amount"] is None
        assert salt_ing["unit"] is None
        assert salt_ing["optional"] is True

        mock_broadcast.assert_awaited_once()
        assert mock_broadcast.await_args.kwargs["action"] == "created"

        # GET with ?servings=2 scales by 0.5 without mutating
        scaled_resp = await client.get(f"/api/recipes/{recipe_id}?servings=2")
        assert scaled_resp.status_code == 200
        scaled = scaled_resp.json()
        assert scaled["servings"] == 4.0
        assert scaled["scaled_servings"] == 2.0
        assert scaled["ingredients"][0]["amount"] == 4.0
        assert scaled["ingredients"][1]["amount"] == 125.0
        assert scaled["ingredients"][2]["amount"] is None

        # PATCH metadata + broadcast
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            patch_resp = await client.patch(
                f"/api/recipes/{recipe_id}",
                json={"difficulty": "medium", "tags": ["finnish"]},
            )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["difficulty"] == "medium"
        assert patch_resp.json()["tags"] == ["finnish"]
        mock_broadcast.assert_awaited_once()
        assert mock_broadcast.await_args.kwargs["action"] == "updated"

        # DELETE + broadcast + 404 on repeat
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            del_resp = await client.delete(f"/api/recipes/{recipe_id}")
        assert del_resp.status_code == 204
        mock_broadcast.assert_awaited_once()
        assert mock_broadcast.await_args.kwargs["action"] == "deleted"

        assert (await client.delete(f"/api/recipes/{recipe_id}")).status_code == 404
        assert (await client.get(f"/api/recipes/{recipe_id}")).status_code == 404

    async def test_validation_rejects_bad_units_and_amounts(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        # Unknown unit
        r1 = await client.post(
            "/api/recipes",
            json={
                "name": "Bad Unit",
                "ingredients": [{"name": "Water", "amount": 2, "unit": "buckets"}],
            },
        )
        assert r1.status_code == 422

        # Amount without unit
        r2 = await client.post(
            "/api/recipes",
            json={
                "name": "No Unit",
                "ingredients": [{"name": "Water", "amount": 2}],
            },
        )
        assert r2.status_code == 422

        # Non-positive amount
        r3 = await client.post(
            "/api/recipes",
            json={
                "name": "Zero Amount",
                "ingredients": [{"name": "Water", "amount": 0, "unit": "dl"}],
            },
        )
        assert r3.status_code == 422

        # Non-positive servings
        r4 = await client.post(
            "/api/recipes",
            json={"name": "Zero Servings", "servings": 0},
        )
        assert r4.status_code == 422

    async def test_search_by_q_product_id_and_tag(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        tomato = await _make_product(test_db, "Tomato", category="produce")
        basil = await _make_product(test_db, "Basil", category="produce")

        shared_basil = Ingredient(
            source="manual",
            preferred_name="Fresh basil",
            product_master_id=basil.id,
            link_source=LinkSource.COOK,
        )
        test_db.add(shared_basil)
        await test_db.commit()

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            r1 = (
                await client.post(
                    "/api/recipes",
                    json={
                        "name": "Tomato Soup",
                        "description": "Warm winter soup",
                        "tags": ["soup", "quick"],
                        "ingredients": [
                            {"name": "Tomato", "amount": 500, "unit": "g"},
                            {
                                "name": "Basil leaves",
                                "amount": 10,
                                "unit": "g",
                                "ingredient_id": str(shared_basil.id),
                            },
                        ],
                    },
                )
            ).json()
            r2 = (
                await client.post(
                    "/api/recipes",
                    json={
                        "name": "Oat Porridge",
                        "tags": ["breakfast"],
                        "ingredients": [
                            {"name": "Rolled oats", "amount": 2, "unit": "dl"}
                        ],
                    },
                )
            ).json()

        # ?q= matches recipe name
        q_name = (await client.get("/api/recipes?q=porridge")).json()
        assert [r["id"] for r in q_name] == [r2["id"]]

        # ?q= matches ingredient name
        q_ing = (await client.get("/api/recipes?q=oats")).json()
        assert [r["id"] for r in q_ing] == [r2["id"]]

        # ?product_id= matches direct recipe_ingredient link
        p_direct = (await client.get(f"/api/recipes?product_id={tomato.id}")).json()
        assert [r["id"] for r in p_direct] == [r1["id"]]

        # ?product_id= matches shared ingredient link
        p_shared = (await client.get(f"/api/recipes?product_id={basil.id}")).json()
        assert [r["id"] for r in p_shared] == [r1["id"]]

        # ?tag= filters by tag
        by_tag = (await client.get("/api/recipes?tag=soup")).json()
        assert [r["id"] for r in by_tag] == [r1["id"]]

    async def test_explicit_link_and_unlink_endpoint(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        soy = await _make_product(test_db, "Light soy sauce")

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            recipe = (
                await client.post(
                    "/api/recipes",
                    json={
                        "name": "Noodles",
                        "ingredients": [
                            {"name": "secret sauce", "amount": 1, "unit": "tbsp"}
                        ],
                    },
                )
            ).json()

        ing_id = recipe["ingredients"][0]["id"]
        assert recipe["ingredients"][0]["product_id"] is None

        # Unknown product -> 404
        bad = await client.put(
            f"/api/recipes/{recipe['id']}/ingredients/{ing_id}/product",
            json={"product_id": str(uuid4())},
        )
        assert bad.status_code == 404

        # Link to product -> sets link_source='cook' and broadcasts
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            linked = await client.put(
                f"/api/recipes/{recipe['id']}/ingredients/{ing_id}/product",
                json={"product_id": str(soy.id)},
            )
        assert linked.status_code == 200
        assert linked.json()["product_id"] == str(soy.id)
        assert linked.json()["product_name"] == "Light soy sauce"
        assert linked.json()["link_source"] == "cook"
        mock_broadcast.assert_awaited_once()
        assert mock_broadcast.await_args.kwargs["action"] == "updated"

        # Unlink -> clears product_id and link_source
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            unlinked = await client.put(
                f"/api/recipes/{recipe['id']}/ingredients/{ing_id}/product",
                json={"product_id": None},
            )
        assert unlinked.status_code == 200
        assert unlinked.json()["product_id"] is None
        assert unlinked.json()["link_source"] is None
        mock_broadcast.assert_awaited_once()

    async def test_ag1_read_and_write_token_enforcement(
        self,
        client: AsyncClient,
        test_db: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            settings,
            "KYOKKI_API_TOKENS",
            [
                f"reader:read:{hash_secret(READ_SECRET)}",
                f"writer:write:{hash_secret(WRITE_SECRET)}",
            ],
        )

        # No token -> 401
        assert (await client.get("/api/recipes")).status_code == 401

        # Read token -> GET allowed, POST forbidden (403)
        read_headers = {"Authorization": f"Bearer {READ_SECRET}"}
        assert (
            await client.get("/api/recipes", headers=read_headers)
        ).status_code == 200
        assert (
            await client.post(
                "/api/recipes", json={"name": "Blocked"}, headers=read_headers
            )
        ).status_code == 403

        # Write token -> POST allowed
        write_headers = {"Authorization": f"Bearer {WRITE_SECRET}"}
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            created = await client.post(
                "/api/recipes", json={"name": "Allowed"}, headers=write_headers
            )
        assert created.status_code == 201
