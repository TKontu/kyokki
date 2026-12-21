"""RC5: recipe sources in shopping list generation (services/shopping_generate.py)."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed_categories import seed_categories
from app.models.consumption_log import ConsumptionLog
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.recipe import Ingredient, LinkSource, Recipe, RecipeIngredient
from app.models.shopping_list_item import ShoppingListItem
from app.services import shopping_generate
from app.services.shopping_generate import InvalidGenerate, RecipeSourceNotFound

TODAY = date.today()
STEADY = [8, 6, 4, 2, 0]


@pytest.fixture
async def db(db_session: AsyncSession) -> AsyncSession:
    await seed_categories(db_session)
    await db_session.commit()
    return db_session


async def _product(
    db: AsyncSession,
    name: str,
    *,
    unit: str = "dl",
    min_stock: str | None = None,
    reorder: str | None = None,
    avg_piece_grams: str | None = None,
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
        reorder_quantity=Decimal(reorder) if reorder is not None else None,
        avg_piece_grams=(
            Decimal(avg_piece_grams) if avg_piece_grams is not None else None
        ),
    )
    db.add(product)
    await db.commit()
    return product


async def _stock(
    db: AsyncSession,
    product: ProductMaster,
    quantity: str,
    *,
    unit: str = "dl",
    status: str = "sealed",
) -> InventoryItem:
    item = InventoryItem(
        id=uuid4(),
        product_master_id=product.id,
        initial_quantity=Decimal(quantity),
        current_quantity=Decimal(quantity),
        unit=unit,
        status=status,
        expiry_date=TODAY + timedelta(days=7),
        location="main_fridge",
    )
    db.add(item)
    await db.commit()
    return item


async def _open_item(
    db: AsyncSession,
    *,
    product: ProductMaster | None = None,
    name: str | None = None,
    quantity: str = "1",
    unit: str = "dl",
    source: str = "manual",
    purchased: bool = False,
) -> ShoppingListItem:
    item = ShoppingListItem(
        id=uuid4(),
        product_master_id=product.id if product is not None else None,
        name=name or (product.canonical_name if product is not None else "Item"),
        quantity=Decimal(quantity),
        unit=unit,
        priority="normal",
        source=source,
        is_purchased=purchased,
    )
    db.add(item)
    await db.commit()
    return item


async def _recipe(
    db: AsyncSession,
    name: str,
    *,
    servings: str = "4",
    ingredients: list[dict],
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
        ri = RecipeIngredient(
            id=uuid4(),
            recipe_id=recipe.id,
            order=idx,
            name=spec["name"],
            amount=Decimal(spec["amount"]) if spec.get("amount") is not None else None,
            unit=spec.get("unit"),
            optional=spec.get("optional", False),
            product_master_id=spec.get("product_master_id"),
            ingredient_id=spec.get("ingredient_id"),
            link_source=(
                LinkSource.COOK.value
                if spec.get("product_master_id") is not None
                else None
            ),
        )
        db.add(ri)
    await db.commit()
    return recipe


async def _shared_ingredient(
    db: AsyncSession,
    name: str,
    *,
    product: ProductMaster | None = None,
) -> Ingredient:
    ing = Ingredient(
        id=uuid4(),
        source="manual",
        preferred_name=name,
        product_master_id=product.id if product is not None else None,
        link_source=LinkSource.COOK.value if product is not None else None,
    )
    db.add(ing)
    await db.commit()
    return ing


async def _used(
    db: AsyncSession,
    product: ProductMaster,
    *,
    days_ago: list[int],
    quantity: str,
    unit: str = "dl",
) -> None:
    now = datetime.now(UTC)
    for ago in days_ago:
        db.add(
            ConsumptionLog(
                inventory_item_id=None,
                product_master_id=product.id,
                action="use_partial",
                quantity_consumed=Decimal(quantity),
                quantity_after=Decimal("0"),
                unit=unit,
                batch_id=uuid4(),
                previous={},
                logged_at=now - timedelta(days=ago),
            )
        )
    await db.commit()


async def _items(db: AsyncSession) -> list[ShoppingListItem]:
    rows = await db.execute(
        select(ShoppingListItem).execution_options(populate_existing=True)
    )
    return list(rows.scalars().all())


async def _count(db: AsyncSession) -> int:
    return int(
        (await db.execute(select(func.count()).select_from(ShoppingListItem))).scalar()
    )


class TestSingleRecipe:
    async def test_adds_net_shortage_for_linked_ingredients(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl")
        flour = await _product(db, "Flour", unit="g")
        eggs = await _product(db, "Eggs", unit="pcs")
        await _stock(db, milk, "2", unit="dl")
        await _stock(db, eggs, "6", unit="pcs")

        recipe = await _recipe(
            db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "5",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
                {
                    "name": "Flour",
                    "amount": "300",
                    "unit": "g",
                    "product_master_id": flour.id,
                },
                {
                    "name": "Eggs",
                    "amount": "4",
                    "unit": "pcs",
                    "product_master_id": eggs.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        assert result.dry_run is False
        assert result.updated == result.unchanged == result.skipped == []
        by_pid = {line.product_id: line for line in result.added}
        assert set(by_pid) == {milk.id, flour.id}
        assert (
            by_pid[milk.id].need,
            by_pid[milk.id].on_hand,
            by_pid[milk.id].unit,
        ) == (
            Decimal("3"),
            Decimal("2"),
            "dl",
        )
        assert by_pid[milk.id].reason == "for recipe: Pancakes"
        assert (
            by_pid[flour.id].need,
            by_pid[flour.id].on_hand,
            by_pid[flour.id].unit,
        ) == (Decimal("300"), Decimal("0"), "g")
        assert by_pid[flour.id].reason == "for recipe: Pancakes"

        items = {it.product_master_id: it for it in await _items(db)}
        assert items[milk.id].source == "recipe"
        assert items[milk.id].quantity == Decimal("3")
        assert items[flour.id].source == "recipe"
        assert items[flour.id].quantity == Decimal("300")

    async def test_scales_by_requested_servings(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl")
        await _stock(db, milk, "2", unit="dl")
        recipe = await _recipe(
            db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "4",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id), "servings": 6}}], dry_run=False
        )

        [line] = result.added
        # 4 dl * (6/4) = 6 dl required, 2 dl on hand -> 4 dl shortage.
        assert (line.need, line.on_hand, line.unit) == (
            Decimal("4"),
            Decimal("2"),
            "dl",
        )

    async def test_excludes_optional_ingredients(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl")
        butter = await _product(db, "Butter", unit="g")
        recipe = await _recipe(
            db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "4",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
                {
                    "name": "Butter",
                    "amount": "50",
                    "unit": "g",
                    "product_master_id": butter.id,
                    "optional": True,
                },
                {
                    "name": "Fresh mint",
                    "amount": "1",
                    "unit": "pcs",
                    "optional": True,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        assert [line.product_id for line in result.added] == [milk.id]
        assert await _count(db) == 1

    async def test_uses_shared_ingredient_link_and_per_recipe_override(
        self, db
    ) -> None:
        cream = await _product(db, "Cream", unit="dl")
        oat_cream = await _product(db, "Oat Cream", unit="dl")
        shared = await _shared_ingredient(db, "cream", product=cream)
        recipe = await _recipe(
            db,
            "Pasta",
            servings="2",
            ingredients=[
                {
                    "name": "Heavy cream",
                    "amount": "2",
                    "unit": "dl",
                    "ingredient_id": shared.id,
                },
                {
                    "name": "Vegan cream",
                    "amount": "1",
                    "unit": "dl",
                    "ingredient_id": shared.id,
                    "product_master_id": oat_cream.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        by_pid = {line.product_id: line for line in result.added}
        assert set(by_pid) == {cream.id, oat_cream.id}
        assert by_pid[cream.id].need == Decimal("2")
        assert by_pid[oat_cream.id].need == Decimal("1")

    async def test_converts_pcs_and_grams_using_avg_piece_grams(self, db) -> None:
        onion = await _product(db, "Onion", unit="pcs", avg_piece_grams="150")
        await _stock(db, onion, "150", unit="g")  # 1 pcs worth of onion
        recipe = await _recipe(
            db,
            "Soup",
            servings="4",
            ingredients=[
                {
                    "name": "Onion",
                    "amount": "300",
                    "unit": "g",
                    "product_master_id": onion.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        [line] = result.added
        assert (line.product_id, line.need, line.on_hand, line.unit) == (
            onion.id,
            Decimal("1"),
            Decimal("1"),
            "pcs",
        )

    async def test_converts_metric_volume_units(self, db) -> None:
        oil = await _product(db, "Olive Oil", unit="dl")
        await _stock(db, oil, "0.3", unit="dl")  # 30 ml = 2 tbsp
        recipe = await _recipe(
            db,
            "Salad",
            servings="2",
            ingredients=[
                {
                    "name": "Olive oil",
                    "amount": "4",
                    "unit": "tbsp",  # 60 ml = 0.6 dl
                    "product_master_id": oil.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        [line] = result.added
        assert (line.need, line.on_hand, line.unit) == (
            Decimal("0.3"),
            Decimal("0.3"),
            "dl",
        )

    async def test_unquantified_linked_ingredient_added_only_when_out_of_stock(
        self, db
    ) -> None:
        salt = await _product(db, "Salt", unit="g")
        pepper = await _product(db, "Pepper", unit="g")
        await _stock(db, pepper, "50", unit="g")
        recipe = await _recipe(
            db,
            "Seasoning",
            servings="2",
            ingredients=[
                {"name": "Salt", "product_master_id": salt.id},
                {"name": "Pepper", "product_master_id": pepper.id},
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        [line] = result.added
        assert (line.product_id, line.need, line.unit) == (salt.id, Decimal("1"), "g")

    async def test_incompatible_stock_unit_skips_linked_ingredient(self, db) -> None:
        eggs = await _product(db, "Eggs", unit="pcs")  # no avg_piece_grams
        await _stock(db, eggs, "300", unit="g")
        recipe = await _recipe(
            db,
            "Omelette",
            servings="2",
            ingredients=[
                {
                    "name": "Eggs",
                    "amount": "3",
                    "unit": "pcs",
                    "product_master_id": eggs.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        assert result.added == []
        [line] = result.skipped
        assert line.product_id == eggs.id
        assert line.reason and "g" in line.reason and "pcs" in line.reason

    async def test_incompatible_open_item_unit_skips_linked_ingredient(
        self, db
    ) -> None:
        milk = await _product(db, "Milk", unit="dl")
        open_item = await _open_item(db, product=milk, quantity="500", unit="g")
        recipe = await _recipe(
            db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "4",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        assert result.added == result.updated == result.unchanged == []
        [line] = result.skipped
        assert line.item_id == open_item.id
        assert line.reason == (
            "the open list item is in g, which cannot hold a need in dl"
        )


class TestMultipleRecipes:
    async def test_sums_cumulative_shortage_across_recipes(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl")
        await _stock(db, milk, "2", unit="dl")
        r1 = await _recipe(
            db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "3",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )
        r2 = await _recipe(
            db,
            "Waffles",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "4",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db,
            [{"recipe": {"id": str(r1.id)}}, {"recipe": {"id": str(r2.id)}}],
            dry_run=False,
        )

        [line] = result.added
        # Total required: 3 + 4 = 7 dl, on hand 2 dl -> shortage 5 dl.
        assert (line.product_id, line.need, line.on_hand) == (
            milk.id,
            Decimal("5"),
            Decimal("2"),
        )
        assert line.reason == "for recipes: Pancakes, Waffles"
        assert await _count(db) == 1

    async def test_incompatible_units_across_recipes_for_same_product_are_skipped(
        self, db
    ) -> None:
        eggs = await _product(db, "Eggs", unit="pcs")  # no avg_piece_grams
        r1 = await _recipe(
            db,
            "Cake",
            servings="4",
            ingredients=[
                {
                    "name": "Eggs",
                    "amount": "2",
                    "unit": "pcs",
                    "product_master_id": eggs.id,
                },
            ],
        )
        r2 = await _recipe(
            db,
            "Custard",
            servings="4",
            ingredients=[
                {
                    "name": "Eggs",
                    "amount": "150",
                    "unit": "g",
                    "product_master_id": eggs.id,
                },
            ],
        )

        result = await shopping_generate.generate(
            db,
            [{"recipe": {"id": str(r1.id)}}, {"recipe": {"id": str(r2.id)}}],
            dry_run=False,
        )

        assert result.added == []
        [line] = result.skipped
        assert line.product_id == eggs.id
        assert line.reason and "pcs" in line.reason and "g" in line.reason


class TestMixedSources:
    async def test_takes_max_when_recipe_shortage_exceeds_low_stock(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl", min_stock="10")
        await _stock(db, milk, "4", unit="dl")  # low_stock need = 6
        recipe = await _recipe(
            db,
            "Big Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "12",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )  # recipe shortage = 12 - 4 = 8

        result = await shopping_generate.generate(
            db,
            ["low_stock", {"recipe": {"id": str(recipe.id)}}],
            dry_run=False,
        )

        assert result.updated == result.unchanged == result.skipped == []
        [line] = result.added
        assert (line.product_id, line.need) == (milk.id, Decimal("8"))
        assert line.reason and "Big Pancakes" in line.reason
        [item] = await _items(db)
        assert item.quantity == Decimal("8")

    async def test_keeps_low_stock_need_when_larger_than_recipe_shortage(
        self, db
    ) -> None:
        milk = await _product(db, "Milk", unit="dl", min_stock="10")
        await _stock(db, milk, "4", unit="dl")  # low_stock need = 6
        recipe = await _recipe(
            db,
            "Small Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "7",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )  # recipe shortage = 3

        result = await shopping_generate.generate(
            db,
            ["low_stock", {"recipe": {"id": str(recipe.id)}}],
            dry_run=False,
        )

        [line] = result.added
        assert (line.product_id, line.need) == (milk.id, Decimal("6"))
        assert line.reason and "Small Pancakes" in line.reason
        [item] = await _items(db)
        assert item.quantity == Decimal("6")

    async def test_promotes_unchanged_low_stock_row_when_recipe_needs_more(
        self, db
    ) -> None:
        milk = await _product(db, "Milk", unit="dl", min_stock="10")
        await _stock(db, milk, "4", unit="dl")  # low_stock need = 6
        open_item = await _open_item(db, product=milk, quantity="7", unit="dl")
        recipe = await _recipe(
            db,
            "Big Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "13",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )  # recipe shortage = 9 > open 7

        result = await shopping_generate.generate(
            db,
            ["low_stock", {"recipe": {"id": str(recipe.id)}}],
            dry_run=False,
        )

        assert result.added == result.unchanged == result.skipped == []
        [line] = result.updated
        assert (line.item_id, line.need) == (open_item.id, Decimal("9"))
        [item] = await _items(db)
        assert item.quantity == Decimal("9")

    async def test_combines_runout_and_recipe_into_one_line(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl")
        await _stock(db, milk, "3", unit="dl")
        await _used(db, milk, days_ago=STEADY, quantity="2", unit="dl")  # runout = 9
        recipe = await _recipe(
            db,
            "Feast",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "15",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
            ],
        )  # recipe shortage = 12

        result = await shopping_generate.generate(
            db,
            ["runout", {"recipe": {"id": str(recipe.id)}}],
            dry_run=False,
        )

        [line] = result.added
        assert (line.product_id, line.need) == (milk.id, Decimal("12"))
        assert line.runs_out_on is not None
        assert line.reason and "Feast" in line.reason
        assert await _count(db) == 1


class TestUnlinkedIngredients:
    async def test_adds_unlinked_as_free_text_and_deduplicates_on_repeat(
        self, db
    ) -> None:
        recipe = await _recipe(
            db,
            "Pesto",
            servings="4",
            ingredients=[
                {"name": "Fresh Basil", "amount": "50", "unit": "g"},
                {"name": "Pinch of nutmeg"},
            ],
        )

        first = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        assert len(first.added) == 2
        by_name = {line.name: line for line in first.added}
        assert by_name["Fresh Basil"].product_id is None
        assert (by_name["Fresh Basil"].need, by_name["Fresh Basil"].unit) == (
            Decimal("50"),
            "g",
        )
        assert by_name["Fresh Basil"].reason == "for recipe: Pesto"
        assert (by_name["Pinch of nutmeg"].need, by_name["Pinch of nutmeg"].unit) == (
            Decimal("1"),
            "pcs",
        )
        assert await _count(db) == 2

        # Repeat with same servings: deduplicated into unchanged.
        second = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )
        assert second.added == second.updated == []
        assert len(second.unchanged) == 2
        assert await _count(db) == 2

        # Repeat with double servings: raises existing free-text row.
        third = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id), "servings": 8}}], dry_run=False
        )
        assert third.added == []
        assert [line.name for line in third.updated] == ["Fresh Basil"]
        assert third.updated[0].need == Decimal("100")
        assert [line.name for line in third.unchanged] == ["Pinch of nutmeg"]
        assert await _count(db) == 2

    async def test_deduplicates_case_insensitively_and_skips_incompatible_unit(
        self, db
    ) -> None:
        open_basil = await _open_item(
            db, name="fresh basil", quantity="20", unit="g", source="manual"
        )
        open_lemon = await _open_item(
            db, name="Lemon", quantity="2", unit="pcs", source="manual"
        )
        recipe = await _recipe(
            db,
            "Pasta",
            servings="4",
            ingredients=[
                {"name": "Fresh Basil", "amount": "50", "unit": "g"},
                {"name": "lemon", "amount": "1", "unit": "dl"},
            ],
        )

        result = await shopping_generate.generate(
            db, [{"recipe": {"id": str(recipe.id)}}], dry_run=False
        )

        assert result.added == []
        assert [line.item_id for line in result.updated] == [open_basil.id]
        assert [line.item_id for line in result.skipped] == [open_lemon.id]
        assert result.skipped[0].reason and "pcs" in result.skipped[0].reason


class TestDryRunAndLock:
    async def test_dry_run_writes_nothing_and_takes_no_lock(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl")
        recipe = await _recipe(
            db,
            "Pancakes",
            servings="4",
            ingredients=[
                {
                    "name": "Milk",
                    "amount": "5",
                    "unit": "dl",
                    "product_master_id": milk.id,
                },
                {"name": "Vanilla bean", "amount": "1", "unit": "pcs"},
            ],
        )
        recipe_id = str(recipe.id)

        taken: list[str] = []
        real_execute = db.execute

        async def spy(statement, *args, **kwargs):
            taken.append(str(statement))
            return await real_execute(statement, *args, **kwargs)

        with patch.object(db, "execute", side_effect=spy):
            plan = await shopping_generate.generate(
                db, [{"recipe": {"id": recipe_id}}], dry_run=True
            )

        assert plan.dry_run is True
        assert len(plan.added) == 2
        assert all(line.item_id is None for line in plan.added)
        assert not any("pg_advisory" in sql for sql in taken)
        assert await _count(db) == 0


class TestValidationAndNotFound:
    @pytest.mark.parametrize(
        "sources",
        [
            [{"recipe": {}}],
            [{"recipe": {"id": "not-a-uuid"}}],
            [{"recipe": {"id": str(uuid4()), "servings": 0}}],
            [{"recipe": {"id": str(uuid4()), "servings": -2}}],
            [{"recipe": {"id": str(uuid4()), "servings": True}}],
            [{"recipe": {"id": str(uuid4()), "servings": "2"}}],
            [{"recipe": {"id": str(uuid4()), "extra": 1}}],
            [{"recipe": {"id": str(uuid4())}, "extra": 1}],
            [{"recipe": "not-a-dict"}],
        ],
    )
    async def test_invalid_recipe_source_shapes_raise_invalid_generate(
        self, db, sources
    ) -> None:
        with pytest.raises(InvalidGenerate) as refused:
            await shopping_generate.generate(db, sources, dry_run=False)
        assert "low_stock" in str(refused.value)

    async def test_unknown_recipe_raises_not_found_and_writes_nothing(self, db) -> None:
        milk = await _product(db, "Milk", unit="dl", min_stock="10")
        await _stock(db, milk, "2", unit="dl")
        missing_id = str(uuid4())

        with pytest.raises(RecipeSourceNotFound) as exc_info:
            await shopping_generate.generate(
                db,
                ["low_stock", {"recipe": {"id": missing_id}}],
                dry_run=False,
            )

        assert missing_id in str(exc_info.value)
        assert await _count(db) == 0
