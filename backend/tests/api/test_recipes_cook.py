"""DB-backed API tests for POST /api/recipes/{id}/cook (RC4)."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.product_name import learn_product_name
from app.db.seed_categories import seed_categories
from app.models.consumption_log import ConsumptionLog
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.recipe import CookingSession, RecipeIngredient


async def _make_product(
    db: AsyncSession,
    name: str,
    *,
    category: str = "pantry",
    default_unit: str = "g",
    unit_type: str = "weight",
    avg_piece_grams: Decimal | None = None,
    opened_shelf_life_days: int | None = None,
    min_stock_quantity: Decimal | None = None,
) -> ProductMaster:
    await seed_categories(db)
    product = ProductMaster(
        canonical_name=name,
        category=category,
        storage_type="pantry",
        default_shelf_life_days=30,
        unit_type=unit_type,
        default_unit=default_unit,
        default_quantity=Decimal("500"),
        avg_piece_grams=avg_piece_grams,
        opened_shelf_life_days=opened_shelf_life_days,
        min_stock_quantity=min_stock_quantity,
    )
    db.add(product)
    await db.flush()
    await learn_product_name(db, product, name, source="canonical")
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
    purchase_date: date | None = None,
    status: str = "sealed",
    opened_date: date | None = None,
) -> InventoryItem:
    item = InventoryItem(
        product_master_id=product.id,
        initial_quantity=Decimal(str(quantity)),
        current_quantity=Decimal(str(quantity)),
        unit=unit,
        status=status,
        expiry_date=expiry_date or (date.today() + timedelta(days=10)),
        purchase_date=purchase_date,
        opened_date=opened_date,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


class TestRecipeCookAPI:
    async def test_unknown_recipe_returns_404(self, client: AsyncClient) -> None:
        resp = await client.post(f"/api/recipes/{uuid4()}/cook", json={})
        assert resp.status_code == 404

    async def test_dry_run_plans_fefo_without_mutating_db_or_broadcasting(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        milk = await _make_product(
            test_db,
            "Whole milk",
            category="dairy",
            default_unit="dl",
            unit_type="volume",
        )
        early = await _add_stock(
            test_db, milk, "2.00", "dl", expiry_date=date.today() + timedelta(days=2)
        )
        late = await _add_stock(
            test_db, milk, "5.00", "dl", expiry_date=date.today() + timedelta(days=8)
        )

        created = await client.post(
            "/api/recipes",
            json={
                "name": "Porridge",
                "servings": 2,
                "ingredients": [
                    {
                        "name": "Whole milk",
                        "amount": 4,
                        "unit": "dl",
                        "product_id": str(milk.id),
                    }
                ],
            },
        )
        assert created.status_code == 201, created.text
        recipe_id = created.json()["id"]

        with (
            patch(
                "app.api.endpoints.recipes.broadcast_inventory_update",
                new_callable=AsyncMock,
            ) as inv_bcast,
            patch(
                "app.api.endpoints.recipes.broadcast_recipe_update",
                new_callable=AsyncMock,
            ) as rec_bcast,
        ):
            resp = await client.post(
                f"/api/recipes/{recipe_id}/cook",
                json={"dry_run": True},
                headers={"Idempotency-Key": "dry-run-key-1"},
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["dry_run"] is True
        assert data["session_id"] is None
        assert data["batch_id"] is None
        assert data["shortages"] == []
        assert [d["inventory_item_id"] for d in data["deductions"]] == [
            str(early.id),
            str(late.id),
        ]
        assert [d["amount"] for d in data["deductions"]] == [2.0, 2.0]
        inv_bcast.assert_not_awaited()
        rec_bcast.assert_not_awaited()

        # Nothing mutated in DB
        await test_db.refresh(early)
        await test_db.refresh(late)
        assert early.current_quantity == Decimal("2.00")
        assert late.current_quantity == Decimal("5.00")
        logs = (await test_db.execute(select(ConsumptionLog))).scalars().all()
        sessions = (await test_db.execute(select(CookingSession))).scalars().all()
        assert logs == []
        assert sessions == []

    async def test_shortage_returns_409_unless_allow_partial(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        pasta = await _make_product(test_db, "Spaghetti", default_unit="g")
        item = await _add_stock(test_db, pasta, "100.00", "g")

        created = await client.post(
            "/api/recipes",
            json={
                "name": "Pasta",
                "servings": 2,
                "ingredients": [
                    {
                        "name": "Spaghetti",
                        "amount": 250,
                        "unit": "g",
                        "product_id": str(pasta.id),
                    }
                ],
            },
        )
        recipe_id = created.json()["id"]

        refused = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={"dry_run": False, "allow_partial": False},
        )
        assert refused.status_code == 409, refused.text
        detail = refused.json()["detail"]
        assert detail["code"] == "conflict"
        assert len(detail["shortages"]) == 1
        assert detail["shortages"][0]["reason"] == "partial"

        await test_db.refresh(item)
        assert item.current_quantity == Decimal("100.00")

        # allow_partial=True succeeds and deducts what is available
        allowed = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={"dry_run": False, "allow_partial": True},
        )
        assert allowed.status_code == 200, allowed.text
        body = allowed.json()
        assert body["session_id"] is not None
        assert body["batch_id"] is not None
        assert len(body["deductions"]) == 1
        assert body["deductions"][0]["amount"] == 100.0
        assert len(body["shortages"]) == 1

        await test_db.refresh(item)
        assert item.current_quantity == Decimal("0.00")
        assert item.status == "empty"

    async def test_cook_records_session_shares_batch_id_and_general_undo_reverses_all(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        milk = await _make_product(
            test_db,
            "Oat milk",
            category="dairy",
            default_unit="dl",
            unit_type="volume",
            opened_shelf_life_days=5,
        )
        flour = await _make_product(test_db, "Wheat flour", default_unit="g")

        milk_early = await _add_stock(
            test_db, milk, "2.00", "dl", expiry_date=date.today() + timedelta(days=3)
        )
        milk_late = await _add_stock(
            test_db, milk, "5.00", "dl", expiry_date=date.today() + timedelta(days=12)
        )
        flour_item = await _add_stock(
            test_db, flour, "500.00", "g", expiry_date=date.today() + timedelta(days=30)
        )

        created = await client.post(
            "/api/recipes",
            json={
                "name": "Crepes",
                "servings": 2,
                "ingredients": [
                    {
                        "name": "Oat milk",
                        "amount": 4,
                        "unit": "dl",
                        "product_id": str(milk.id),
                    },
                    {
                        "name": "Wheat flour",
                        "amount": 200,
                        "unit": "g",
                        "product_id": str(flour.id),
                    },
                ],
            },
        )
        recipe_id = created.json()["id"]

        with (
            patch(
                "app.api.endpoints.recipes.broadcast_inventory_update",
                new_callable=AsyncMock,
            ) as inv_bcast,
            patch(
                "app.api.endpoints.recipes.broadcast_recipe_update",
                new_callable=AsyncMock,
            ) as rec_bcast,
        ):
            cook_resp = await client.post(
                f"/api/recipes/{recipe_id}/cook",
                json={"servings": 2, "dry_run": False},
            )

        assert cook_resp.status_code == 200, cook_resp.text
        data = cook_resp.json()
        batch_id = UUID(data["batch_id"])
        session_id = UUID(data["session_id"])

        assert inv_bcast.await_count == 3
        rec_bcast.assert_awaited_once()

        # Verify cooking_session persisted
        session_row = await test_db.get(CookingSession, session_id)
        assert session_row is not None
        assert session_row.recipe_id == UUID(recipe_id)
        assert session_row.batch_id == batch_id
        assert len(session_row.deductions) == 3

        # Verify all consumption_log rows share ONE batch_id with previous snapshots
        logs = (
            (
                await test_db.execute(
                    select(ConsumptionLog).where(ConsumptionLog.batch_id == batch_id)
                )
            )
            .scalars()
            .all()
        )
        assert len(logs) == 3
        assert all(log.previous is not None for log in logs)

        # General undo preview shows the single batch
        preview = await client.get("/api/inventory/undo")
        assert preview.status_code == 200
        assert preview.json()["batch_id"] == str(batch_id)

        # General undo reverses EVERY item from the cook in ONE step
        undo_resp = await client.post(
            "/api/inventory/undo", json={"batch_id": str(batch_id)}
        )
        assert undo_resp.status_code == 200, undo_resp.text
        assert undo_resp.json()["undone"] == 3

        await test_db.refresh(milk_early)
        await test_db.refresh(milk_late)
        await test_db.refresh(flour_item)
        assert milk_early.current_quantity == Decimal("2.00")
        assert milk_early.status == "sealed"
        assert milk_late.current_quantity == Decimal("5.00")
        assert milk_late.status == "sealed"
        assert milk_late.opened_date is None
        assert flour_item.current_quantity == Decimal("500.00")
        assert flour_item.status == "sealed"

    async def test_swaps_deduct_swapped_product_without_modifying_ingredient_link(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        sour_cream = await _make_product(
            test_db,
            "Sour cream",
            category="dairy",
            default_unit="dl",
            unit_type="volume",
        )
        yoghurt = await _make_product(
            test_db,
            "Greek yoghurt",
            category="dairy",
            default_unit="dl",
            unit_type="volume",
        )
        yoghurt_item = await _add_stock(test_db, yoghurt, "5.00", "dl")

        created = await client.post(
            "/api/recipes",
            json={
                "name": "Herb dip",
                "servings": 2,
                "ingredients": [
                    {
                        "name": "Sour cream",
                        "amount": 2,
                        "unit": "dl",
                        "product_id": str(sour_cream.id),
                    }
                ],
            },
        )
        recipe = created.json()
        recipe_id = recipe["id"]
        ri_id = recipe["ingredients"][0]["id"]

        resp = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={
                "swaps": [
                    {
                        "recipe_ingredient_id": ri_id,
                        "product_id": str(yoghurt.id),
                        "ratio": 1.5,
                    }
                ]
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["deductions"][0]["product_id"] == str(yoghurt.id)
        assert body["deductions"][0]["amount"] == 3.0
        assert body["deductions"][0]["swapped"] is True

        await test_db.refresh(yoghurt_item)
        assert yoghurt_item.current_quantity == Decimal("2.00")

        # RecipeIngredient link must NOT be modified
        ri_row = await test_db.get(RecipeIngredient, UUID(ri_id))
        assert ri_row is not None
        assert ri_row.product_master_id == sour_cream.id

    async def test_idempotency_key_replays_and_conflicts_on_mismatch(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        rice = await _make_product(test_db, "Jasmine rice", default_unit="g")
        rice_item = await _add_stock(test_db, rice, "1000.00", "g")

        created = await client.post(
            "/api/recipes",
            json={
                "name": "Steamed rice",
                "servings": 2,
                "ingredients": [
                    {
                        "name": "Jasmine rice",
                        "amount": 200,
                        "unit": "g",
                        "product_id": str(rice.id),
                    }
                ],
            },
        )
        recipe_id = created.json()["id"]

        key = f"cook-{uuid4()}"
        first = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={"servings": 2},
            headers={"Idempotency-Key": key},
        )
        assert first.status_code == 200, first.text
        assert first.headers.get("Idempotent-Replayed") is None

        # Identical retry replays without deducting again
        replay = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={"servings": 2},
            headers={"Idempotency-Key": key},
        )
        assert replay.status_code == 200, replay.text
        assert replay.headers.get("Idempotent-Replayed") == "true"
        assert replay.json() == first.json()

        await test_db.refresh(rice_item)
        assert rice_item.current_quantity == Decimal("800.00")

        # Same key with different payload -> 409 conflict
        conflict = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={"servings": 4},
            headers={"Idempotency-Key": key},
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["detail"]["code"] == "conflict"

    async def test_duplicate_product_across_ingredients_undoes_in_one_step_and_session_survives_recipe_delete(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        butter = await _make_product(
            test_db,
            "Unsalted butter",
            category="dairy",
            default_unit="g",
            unit_type="weight",
            min_stock_quantity=Decimal("50"),
        )
        butter_item = await _add_stock(test_db, butter, "100.00", "g")

        created = await client.post(
            "/api/recipes",
            json={
                "name": "Brioche",
                "servings": 2,
                "ingredients": [
                    {
                        "name": "Butter (dough)",
                        "amount": 50,
                        "unit": "g",
                        "product_id": str(butter.id),
                    },
                    {
                        "name": "Butter (glaze)",
                        "amount": 30,
                        "unit": "g",
                        "product_id": str(butter.id),
                    },
                ],
            },
        )
        assert created.status_code == 201, created.text
        recipe_id = created.json()["id"]

        cook = await client.post(f"/api/recipes/{recipe_id}/cook", json={})
        assert cook.status_code == 200, cook.text
        data = cook.json()
        batch_id = UUID(data["batch_id"])
        session_id = UUID(data["session_id"])

        await test_db.refresh(butter_item)
        assert butter_item.current_quantity == Decimal("20.00")

        # Only ONE consumption_log row for the touched item so general undo works cleanly
        logs = (
            (
                await test_db.execute(
                    select(ConsumptionLog).where(ConsumptionLog.batch_id == batch_id)
                )
            )
            .scalars()
            .all()
        )
        assert len(logs) == 1
        assert logs[0].quantity_consumed == Decimal("80.00")
        assert logs[0].quantity_after == Decimal("20.00")

        # General undo restores full 100g in one step
        undo = await client.post(
            "/api/inventory/undo", json={"batch_id": str(batch_id)}
        )
        assert undo.status_code == 200, undo.text
        await test_db.refresh(butter_item)
        assert butter_item.current_quantity == Decimal("100.00")
        assert butter_item.status == "sealed"

        # Deleting the recipe keeps the cooking_session with recipe_id = NULL
        deleted = await client.delete(f"/api/recipes/{recipe_id}")
        assert deleted.status_code == 204
        test_db.expire_all()
        session_row = await test_db.get(CookingSession, session_id)
        assert session_row is not None
        assert session_row.recipe_id is None

    async def test_swap_validation_errors(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        salt = await _make_product(test_db, "Sea salt", default_unit="g")
        salt_id = str(salt.id)
        created = await client.post(
            "/api/recipes",
            json={
                "name": "Broth",
                "servings": 2,
                "ingredients": [
                    {
                        "name": "Sea salt",
                        "amount": 5,
                        "unit": "g",
                        "product_id": salt_id,
                    }
                ],
            },
        )
        recipe = created.json()
        recipe_id = recipe["id"]
        ri_id = recipe["ingredients"][0]["id"]

        # Unknown recipe_ingredient_id -> 404
        bad_ing = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={
                "swaps": [{"recipe_ingredient_id": str(uuid4()), "product_id": salt_id}]
            },
        )
        assert bad_ing.status_code == 404

        # Unknown swap product_id -> 404
        bad_prod = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={
                "swaps": [{"recipe_ingredient_id": ri_id, "product_id": str(uuid4())}]
            },
        )
        assert bad_prod.status_code == 404

        # Duplicate recipe_ingredient_id in swaps -> 422
        dup_swap = await client.post(
            f"/api/recipes/{recipe_id}/cook",
            json={
                "swaps": [
                    {"recipe_ingredient_id": ri_id, "product_id": salt_id},
                    {"recipe_ingredient_id": ri_id, "product_id": salt_id},
                ]
            },
        )
        assert dup_swap.status_code == 422
