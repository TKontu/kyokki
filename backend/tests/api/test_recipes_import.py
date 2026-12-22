"""API endpoint tests for POST /api/recipes/import (RC2)."""

import copy
import json
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_tokens import hash_secret
from app.core.config import settings
from app.crud.product_name import learn_product_name
from app.db.seed_categories import seed_categories
from app.models.product_master import ProductMaster
from app.models.recipe import Recipe

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "recipes"
READ_SECRET = "recipes-import-read-secret-0123456789"
WRITE_SECRET = "recipes-import-write-secret-9876543210"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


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


async def _count_products(db: AsyncSession) -> int:
    result = await db.execute(select(func.count(ProductMaster.id)))
    return int(result.scalar_one())


async def _count_recipes(db: AsyncSession) -> int:
    result = await db.execute(select(func.count(Recipe.id)))
    return int(result.scalar_one())


class TestRecipeImportAPI:
    @pytest.mark.parametrize(
        "fixture_name",
        [
            "scrambled-eggs-with-tomatoes.json",
            "clear-daikon-soup.json",
            "korean-bibimbap.json",
        ],
    )
    async def test_howtocook_dry_run_and_real_import_creates_zero_products(
        self, client: AsyncClient, test_db: AsyncSession, fixture_name: str
    ) -> None:
        payload = _load_fixture(fixture_name)
        products_before = await _count_products(test_db)

        with patch(
            "app.api.endpoints.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            dry_resp = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload, "dry_run": True},
            )
            assert dry_resp.status_code == 200, dry_resp.text
            dry_body = dry_resp.json()
            assert dry_body["action"] == "create"
            assert dry_body["dry_run"] is True
            assert dry_body["recipe"] is None
            assert dry_body["preview"]["source_id"] == payload["id"]
            assert len(dry_body["unlinked_ingredients"]) == len(payload["ingredients"])
            mock_broadcast.assert_not_awaited()
            assert await _count_recipes(test_db) == 0

            real_resp = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload, "dry_run": False},
            )
            assert real_resp.status_code == 200, real_resp.text
            real_body = real_resp.json()
            assert real_body["action"] == "create"
            assert real_body["dry_run"] is False
            assert real_body["recipe"] is not None
            assert real_body["recipe"]["source"] == "import"
            assert real_body["recipe"]["source_id"] == payload["id"]
            assert len(real_body["recipe"]["steps"]) == len(payload["steps"])
            mock_broadcast.assert_awaited_once()

        assert await _count_products(test_db) == products_before
        assert await _count_recipes(test_db) == 1

    async def test_json_ld_simple_and_graph_sections(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        simple = _load_fixture("json_ld_simple.json")
        graph = _load_fixture("json_ld_graph_sections.json")

        with patch(
            "app.api.endpoints.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            dry_resp = await client.post(
                "/api/recipes/import",
                json={"format": "json_ld", "payload": simple, "dry_run": True},
            )
            assert dry_resp.status_code == 200, dry_resp.text
            assert dry_resp.json()["dry_run"] is True
            assert dry_resp.json()["recipe"] is None
            mock_broadcast.assert_not_awaited()

            resp1 = await client.post(
                "/api/recipes/import",
                json={"format": "json_ld", "payload": simple, "dry_run": False},
            )
            assert resp1.status_code == 200, resp1.text
            body1 = resp1.json()
            assert body1["recipe"]["total_time_minutes"] == 30
            assert body1["recipe"]["active_time_minutes"] == 10

            resp2 = await client.post(
                "/api/recipes/import",
                json={"format": "json_ld", "payload": graph, "dry_run": False},
            )
            assert resp2.status_code == 200, resp2.text
            body2 = resp2.json()
            recipe2 = body2["recipe"]
            assert recipe2["language"] == "fi"
            assert [s["name"] for s in recipe2["sections"]] == ["Pohja", "Viimeistely"]
            sec_ids = {s["id"] for s in recipe2["sections"]}
            assert all(step["section_id"] in sec_ids for step in recipe2["steps"])
            assert mock_broadcast.await_count == 2

    async def test_exact_key_linking_and_karelian_rule(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        tomato = await _make_product(test_db, "Tomato", category="produce")
        tomato_id = str(tomato.id)
        await _make_product(test_db, "Karelian pie", category="pantry")
        products_before = await _count_products(test_db)

        payload = {
            "@context": "https://schema.org",
            "@type": "Recipe",
            "name": "Karelian Test Dish",
            "recipeIngredient": [
                "200 g tomato",
                "100 g Karelian stew",
            ],
            "recipeInstructions": ["Combine and cook."],
        }

        with patch(
            "app.api.endpoints.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            resp = await client.post(
                "/api/recipes/import",
                json={"format": "json_ld", "payload": payload, "dry_run": False},
            )

        assert resp.status_code == 200, resp.text
        body = resp.json()
        by_name = {i["name"]: i for i in body["recipe"]["ingredients"]}
        assert by_name["tomato"]["product_id"] == tomato_id
        assert by_name["tomato"]["link_source"] == "exact_key"

        # Karelian rule: "Karelian stew" never links to "Karelian pie"
        assert by_name["Karelian stew"]["product_id"] is None
        assert by_name["Karelian stew"]["link_source"] is None
        assert body["unlinked_ingredients"] == ["Karelian stew"]
        assert await _count_products(test_db) == products_before

    async def test_reimport_unchanged_update_preserves_cook_links_and_edited_conflict(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        custom_oil = await _make_product(test_db, "Olive oil", category="pantry")
        custom_oil_id = str(custom_oil.id)
        payload_v1 = _load_fixture("scrambled-eggs-with-tomatoes.json")

        with patch(
            "app.api.endpoints.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            # 1. Initial import
            r1 = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload_v1, "dry_run": False},
            )
            assert r1.status_code == 200
            recipe_id = r1.json()["recipe"]["id"]
            assert r1.json()["action"] == "create"
            assert mock_broadcast.await_count == 1

            # 2. Identical re-import -> unchanged, no duplicate, no broadcast
            r2 = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload_v1, "dry_run": False},
            )
            assert r2.status_code == 200
            assert r2.json()["action"] == "unchanged"
            assert r2.json()["recipe"]["id"] == recipe_id
            assert mock_broadcast.await_count == 1
            assert await _count_recipes(test_db) == 1

            # Cook explicitly links "cooking oil" -> "Olive oil" (does not edit recipe metadata)
            oil_ing_id = next(
                i["id"]
                for i in r1.json()["recipe"]["ingredients"]
                if i["name"] == "cooking oil"
            )
            with patch(
                "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
            ):
                link_resp = await client.put(
                    f"/api/recipes/{recipe_id}/ingredients/{oil_ing_id}/product",
                    json={"product_id": custom_oil_id},
                )
            assert link_resp.status_code == 200

            # 3. Upstream hash changes while recipe is unedited -> updates in place & preserves cook link
            payload_v2 = copy.deepcopy(payload_v1)
            payload_v2["description"] = "Updated upstream description v2."
            r3 = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload_v2, "dry_run": False},
            )
            assert r3.status_code == 200, r3.text
            assert r3.json()["action"] == "update"
            assert r3.json()["recipe"]["id"] == recipe_id
            assert (
                "Updated upstream description v2." in r3.json()["recipe"]["description"]
            )
            oil_after = next(
                i
                for i in r3.json()["recipe"]["ingredients"]
                if i["name"] == "cooking oil"
            )
            assert oil_after["product_id"] == custom_oil_id
            assert oil_after["link_source"] == "cook"
            assert mock_broadcast.await_count == 2

            # 4. A second unedited upstream update still works (automated update did not mark recipe edited)
            payload_v3 = copy.deepcopy(payload_v2)
            payload_v3["description"] = "Updated upstream description v3."
            r3b = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload_v3, "dry_run": False},
            )
            assert r3b.status_code == 200, r3b.text
            assert r3b.json()["action"] == "update"

            # 5. Manual edit in Kyokki bumps updated_at > created_at
            with patch(
                "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
            ):
                patch_resp = await client.patch(
                    f"/api/recipes/{recipe_id}",
                    json={"name": "My Edited Scrambled Eggs"},
                )
            assert patch_resp.status_code == 200

            payload_v4 = copy.deepcopy(payload_v3)
            payload_v4["description"] = "Upstream v4 after manual edit."

            # Dry run reports conflict_edited
            r_dry_conflict = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload_v4, "dry_run": True},
            )
            assert r_dry_conflict.status_code == 200
            assert r_dry_conflict.json()["action"] == "conflict_edited"

            # Real import without force returns 409 conflict
            r_conflict = await client.post(
                "/api/recipes/import",
                json={"format": "howtocook", "payload": payload_v4, "dry_run": False},
            )
            assert r_conflict.status_code == 409
            assert r_conflict.json()["detail"]["code"] == "conflict"

            # Real import with force=True overwrites
            r_force = await client.post(
                "/api/recipes/import",
                json={
                    "format": "howtocook",
                    "payload": payload_v4,
                    "dry_run": False,
                    "force": True,
                },
            )
            assert r_force.status_code == 200, r_force.text
            assert r_force.json()["action"] == "update"
            assert r_force.json()["recipe"]["name"] == "Scrambled Eggs with Tomatoes"

    async def test_idempotency_key_replay_and_conflict(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        payload = _load_fixture("clear-daikon-soup.json")
        headers = {"Idempotency-Key": "import-soup-key-1"}

        with patch(
            "app.api.endpoints.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ) as mock_broadcast:
            r1 = await client.post(
                "/api/recipes/import",
                headers=headers,
                json={"format": "howtocook", "payload": payload, "dry_run": False},
            )
            assert r1.status_code == 200
            assert r1.headers.get("Idempotent-Replayed") is None

            # Exact replay returns stored response without re-running or re-broadcasting
            r2 = await client.post(
                "/api/recipes/import",
                headers=headers,
                json={"format": "howtocook", "payload": payload, "dry_run": False},
            )
            assert r2.status_code == 200
            assert r2.headers.get("Idempotent-Replayed") == "true"
            assert r2.json() == r1.json()
            assert mock_broadcast.await_count == 1
            assert await _count_recipes(test_db) == 1

            # Different payload with same key -> 409 conflict
            other_payload = _load_fixture("korean-bibimbap.json")
            r3 = await client.post(
                "/api/recipes/import",
                headers=headers,
                json={
                    "format": "howtocook",
                    "payload": other_payload,
                    "dry_run": False,
                },
            )
            assert r3.status_code == 409
            assert r3.json()["detail"]["code"] == "conflict"

    async def test_malformed_payload_returns_400_invalid(
        self, client: AsyncClient
    ) -> None:
        r1 = await client.post(
            "/api/recipes/import",
            json={"format": "howtocook", "payload": {"format": 99, "id": "bad"}},
        )
        assert r1.status_code == 400
        assert r1.json()["detail"]["code"] == "invalid"

        r2 = await client.post(
            "/api/recipes/import",
            json={"format": "json_ld", "payload": "{not valid json"},
        )
        assert r2.status_code == 400
        assert r2.json()["detail"]["code"] == "invalid"

    async def test_import_requires_write_scope(
        self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            settings,
            "KYOKKI_API_TOKENS",
            [
                f"reader:read:{hash_secret(READ_SECRET)}",
                f"writer:write:{hash_secret(WRITE_SECRET)}",
            ],
        )

        payload = _load_fixture("clear-daikon-soup.json")
        r_read = await client.post(
            "/api/recipes/import",
            headers={"Authorization": f"Bearer {READ_SECRET}"},
            json={"format": "howtocook", "payload": payload, "dry_run": True},
        )
        assert r_read.status_code == 403

        r_write = await client.post(
            "/api/recipes/import",
            headers={"Authorization": f"Bearer {WRITE_SECRET}"},
            json={"format": "howtocook", "payload": payload, "dry_run": True},
        )
        assert r_write.status_code == 200
