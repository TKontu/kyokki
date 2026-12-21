"""DB-backed API tests for /api/recipes/cookable and /api/recipes/{id}/availability (RC3)."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_tokens import hash_secret
from app.core.config import settings
from app.crud.product_name import learn_product_name
from app.db.seed_categories import seed_categories
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.recipe import Ingredient, LinkSource

READ_SECRET = "recipes-avail-read-secret-0123456789"


async def _make_product(
    db: AsyncSession,
    name: str,
    *,
    category: str = "pantry",
    default_unit: str = "g",
    unit_type: str = "weight",
    avg_piece_grams: Decimal | None = None,
    opened_shelf_life_days: int | None = None,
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
        opened_date=opened_date,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


class TestRecipeAvailabilityAPI:
    async def test_cookable_route_does_not_hit_uuid_parsing_when_empty(
        self, client: AsyncClient
    ) -> None:
        resp = await client.get("/api/recipes/cookable")
        assert resp.status_code == 200, resp.text
        assert resp.json() == []

    async def test_availability_404_and_invalid_query_params(
        self, client: AsyncClient
    ) -> None:
        resp_404 = await client.get(f"/api/recipes/{uuid4()}/availability")
        assert resp_404.status_code == 404

        resp_bad_servings = await client.get("/api/recipes/cookable?servings=0")
        assert resp_bad_servings.status_code == 422

        resp_bad_strategy = await client.get("/api/recipes/cookable?strategy=invalid")
        assert resp_bad_strategy.status_code == 422

    async def test_availability_statuses_units_scaling_and_inactive_ignored(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        milk = await _make_product(
            test_db,
            "Whole milk",
            category="dairy",
            default_unit="dl",
            unit_type="volume",
        )
        onion = await _make_product(
            test_db,
            "Yellow onion",
            category="produce",
            default_unit="g",
            unit_type="weight",
            avg_piece_grams=Decimal("150"),
        )
        cheese = await _make_product(
            test_db, "Cheddar", category="dairy", default_unit="g", unit_type="weight"
        )
        butter = await _make_product(
            test_db, "Butter", category="dairy", default_unit="g", unit_type="weight"
        )

        # Active stock: 3 dl milk, 150 g onion (= 1 pcs), 200 g cheese (incompatible with pcs).
        # Inactive stock (discarded/empty) of butter must be ignored.
        await _add_stock(test_db, milk, "3", "dl")
        await _add_stock(test_db, onion, "150", "g")
        await _add_stock(test_db, cheese, "200", "g")
        await _add_stock(test_db, butter, "500", "g", status="discarded")
        await _add_stock(test_db, butter, "500", "g", status="empty")

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            create_resp = await client.post(
                "/api/recipes",
                json={
                    "name": "Creamy Onion Bake",
                    "servings": 2,
                    "ingredients": [
                        # 10 tbsp = 1.5 dl <= 3 dl -> available
                        {"name": "Whole milk", "amount": 10, "unit": "tbsp"},
                        # 2 pcs with avg_piece_grams=150 -> have 1 pcs, short 1 pcs -> partial
                        {"name": "Yellow onion", "amount": 2, "unit": "pcs"},
                        # 2 pcs with no avg_piece_grams -> missing with unit_mismatch=True
                        {"name": "Cheddar", "amount": 2, "unit": "pcs"},
                        # Only discarded/empty stock -> missing, unit_mismatch=False
                        {"name": "Butter", "amount": 50, "unit": "g"},
                        # No matching product -> unlinked
                        {"name": "Fresh thyme", "amount": 1, "unit": "tsp"},
                        # Optional unlinked -> excluded from required counts
                        {"name": "Black pepper", "optional": True},
                    ],
                },
            )
        assert create_resp.status_code == 201, create_resp.text
        recipe_id = create_resp.json()["id"]

        resp = await client.get(f"/api/recipes/{recipe_id}/availability")
        assert resp.status_code == 200, resp.text
        data = resp.json()

        assert data["recipe_id"] == recipe_id
        assert data["recipe_name"] == "Creamy Onion Bake"
        assert data["cookable"] is False
        assert data["required_count"] == 5
        assert data["available_count"] == 1
        assert data["partial_count"] == 1
        assert data["missing_count"] == 2
        assert data["unlinked_count"] == 1
        assert data["available_ratio"] == 0.2
        assert len(data["ingredients"]) == 6

        by_name = {ing["name"]: ing for ing in data["ingredients"]}
        assert by_name["Whole milk"]["status"] == "available"
        assert by_name["Whole milk"]["shortage_amount"] is None

        assert by_name["Yellow onion"]["status"] == "partial"
        assert by_name["Yellow onion"]["available_amount"] == 1.0
        assert by_name["Yellow onion"]["shortage_amount"] == 1.0
        assert by_name["Yellow onion"]["unit_mismatch"] is False

        assert by_name["Cheddar"]["status"] == "missing"
        assert by_name["Cheddar"]["unit_mismatch"] is True
        assert by_name["Cheddar"]["shortage_amount"] == 2.0

        assert by_name["Butter"]["status"] == "missing"
        assert by_name["Butter"]["unit_mismatch"] is False
        assert by_name["Butter"]["shortage_amount"] == 50.0

        assert by_name["Fresh thyme"]["status"] == "unlinked"
        assert by_name["Black pepper"]["optional"] is True
        assert by_name["Black pepper"]["status"] == "unlinked"

        # Scaling down to 1 serving: Yellow onion needs 1 pcs -> becomes available!
        scaled = await client.get(f"/api/recipes/{recipe_id}/availability?servings=1")
        assert scaled.status_code == 200
        scaled_data = scaled.json()
        assert scaled_data["scaled_servings"] == 1.0
        scaled_by_name = {ing["name"]: ing for ing in scaled_data["ingredients"]}
        assert scaled_by_name["Yellow onion"]["status"] == "available"
        assert scaled_data["available_count"] == 2

    async def test_cookable_all_vs_expiring_and_shared_ingredient_link(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        today = date.today()
        spinach = await _make_product(test_db, "Baby spinach", category="produce")
        rice = await _make_product(test_db, "Basmati rice", category="pantry")
        await _make_product(
            test_db, "Eggs", category="dairy", default_unit="pcs", unit_type="count"
        )

        # Shared ingredient linked to spinach
        shared_spinach = Ingredient(
            source="manual",
            preferred_name="Leafy spinach",
            product_master_id=spinach.id,
            link_source=LinkSource.COOK.value,
        )
        test_db.add(shared_spinach)
        await test_db.commit()
        await test_db.refresh(shared_spinach)

        # Spinach expires tomorrow, rice expires in 180 days, eggs not in stock
        await _add_stock(
            test_db, spinach, "200", "g", expiry_date=today + timedelta(days=1)
        )
        await _add_stock(
            test_db, rice, "1000", "g", expiry_date=today + timedelta(days=180)
        )

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            # Recipe 1: Plain Rice — 100% cookable, long expiry
            r1 = await client.post(
                "/api/recipes",
                json={
                    "name": "Plain Rice",
                    "servings": 2,
                    "ingredients": [
                        {"name": "Basmati rice", "amount": 200, "unit": "g"}
                    ],
                },
            )
            # Recipe 2: Spinach Omelette — 50% available (missing eggs), uses expiring spinach via shared ingredient
            r2 = await client.post(
                "/api/recipes",
                json={
                    "name": "Spinach Omelette",
                    "servings": 2,
                    "ingredients": [
                        {
                            "name": "Spinach leaves",
                            "amount": 100,
                            "unit": "g",
                            "ingredient_id": str(shared_spinach.id),
                        },
                        {"name": "Eggs", "amount": 3, "unit": "pcs"},
                    ],
                },
            )
        assert r1.status_code == 201
        assert r2.status_code == 201

        # strategy=all: Plain Rice (1.0) before Spinach Omelette (0.5)
        all_resp = await client.get("/api/recipes/cookable?strategy=all")
        assert all_resp.status_code == 200
        all_names = [r["recipe_name"] for r in all_resp.json()]
        assert all_names == ["Plain Rice", "Spinach Omelette"]

        # strategy=expiring: Spinach Omelette (uses tomorrow-expiring spinach) ranks above Plain Rice
        exp_resp = await client.get("/api/recipes/cookable?strategy=expiring")
        assert exp_resp.status_code == 200
        exp_data = exp_resp.json()
        assert [r["recipe_name"] for r in exp_data] == [
            "Spinach Omelette",
            "Plain Rice",
        ]
        assert exp_data[0]["expiring_score"] > exp_data[1]["expiring_score"]

    async def test_cookable_fixed_query_count_no_n_plus_1(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        products = [
            await _make_product(test_db, f"Item {i}", category="pantry")
            for i in range(5)
        ]
        for prod in products:
            await _add_stock(test_db, prod, "500", "g")

        async def _create_recipe(idx: int) -> None:
            with patch(
                "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
            ):
                resp = await client.post(
                    "/api/recipes",
                    json={
                        "name": f"Recipe {idx}",
                        "servings": 2,
                        "ingredients": [
                            {"name": f"Item {j}", "amount": 50, "unit": "g"}
                            for j in range(3)
                        ],
                    },
                )
            assert resp.status_code == 201

        async def _count_cookable_queries() -> int:
            bind = test_db.get_bind()
            sync_engine = getattr(bind, "sync_engine", bind)
            queries: list[str] = []

            def _before_cursor_execute(
                conn, cursor, statement, parameters, context, executemany
            ):
                queries.append(statement)

            event.listen(sync_engine, "before_cursor_execute", _before_cursor_execute)
            try:
                resp = await client.get("/api/recipes/cookable")
                assert resp.status_code == 200
            finally:
                event.remove(
                    sync_engine, "before_cursor_execute", _before_cursor_execute
                )
            return len(queries)

        await _create_recipe(1)
        queries_for_1 = await _count_cookable_queries()

        for idx in range(2, 6):
            await _create_recipe(idx)
        queries_for_5 = await _count_cookable_queries()

        assert queries_for_1 > 0
        assert queries_for_5 == queries_for_1

    async def test_auth_read_scope_enforced(
        self, client: AsyncClient, monkeypatch
    ) -> None:
        token_entry = [f"reader:read:{hash_secret(READ_SECRET)}"]
        monkeypatch.setattr(settings, "KYOKKI_API_TOKENS", token_entry)

        unauth = await client.get("/api/recipes/cookable")
        assert unauth.status_code == 401

        auth = await client.get(
            "/api/recipes/cookable",
            headers={"Authorization": f"Bearer {READ_SECRET}"},
        )
        assert auth.status_code == 200
