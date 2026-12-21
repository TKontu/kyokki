"""Unit tests for recipe cooking planning logic (RC4)."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from app.schemas.recipe import RecipeCookRequest, RecipeCookSwapIn
from app.services.recipe_cook import plan_recipe_cook


def _product(
    name: str,
    *,
    default_unit: str = "g",
    avg_piece_grams: Decimal | None = None,
    opened_shelf_life_days: int | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        canonical_name=name,
        default_unit=default_unit,
        avg_piece_grams=avg_piece_grams,
        opened_shelf_life_days=opened_shelf_life_days,
    )


def _item(
    product: SimpleNamespace,
    quantity: str | Decimal,
    unit: str,
    *,
    expiry_date: date,
    purchase_date: date | None = None,
    created_at: datetime | None = None,
    status: str = "sealed",
    opened_date: date | None = None,
    location: str = "main_fridge",
    expiry_source: str = "calculated",
) -> SimpleNamespace:
    qty = Decimal(str(quantity))
    return SimpleNamespace(
        id=uuid4(),
        product_master_id=product.id,
        product_master=product,
        initial_quantity=qty,
        current_quantity=qty,
        unit=unit,
        status=status,
        expiry_date=expiry_date,
        purchase_date=purchase_date,
        created_at=created_at or datetime(2026, 12, 1, tzinfo=UTC),
        opened_date=opened_date,
        location=location,
        expiry_source=expiry_source,
    )


def _ingredient(
    name: str,
    *,
    amount: str | Decimal | None = None,
    unit: str | None = None,
    optional: bool = False,
    product: SimpleNamespace | None = None,
    shared_product: SimpleNamespace | None = None,
    order: int = 0,
) -> SimpleNamespace:
    shared = (
        SimpleNamespace(
            id=uuid4(),
            product_master_id=shared_product.id,
            product_master=shared_product,
            link_source="exact_key",
        )
        if shared_product is not None
        else None
    )
    return SimpleNamespace(
        id=uuid4(),
        order=order,
        name=name,
        amount=Decimal(str(amount)) if amount is not None else None,
        unit=unit,
        optional=optional,
        product_master_id=product.id if product is not None else None,
        product_master=product,
        link_source="cook" if product is not None else None,
        ingredient=shared,
    )


def _recipe(
    name: str,
    ingredients: list[SimpleNamespace],
    *,
    servings: str | Decimal = "2",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        name=name,
        servings=Decimal(str(servings)),
        ingredients=ingredients,
    )


class TestPlanRecipeCookFEFO:
    def test_fefo_orders_by_effective_expiry_then_purchase_date_then_created_at(
        self,
    ) -> None:
        today = date(2026, 12, 21)
        milk = _product("Whole milk", default_unit="dl", opened_shelf_life_days=3)
        # Item A has later printed expiry but was opened 2 days ago -> effective expiry = today + 1
        opened_soon = _item(
            milk,
            "2.00",
            "dl",
            expiry_date=today + timedelta(days=10),
            opened_date=today - timedelta(days=2),
            status="opened",
        )
        # Item B expires in 3 days, purchased earlier
        mid_earlier_purchase = _item(
            milk,
            "3.00",
            "dl",
            expiry_date=today + timedelta(days=3),
            purchase_date=today - timedelta(days=5),
            created_at=datetime(2026, 12, 18, tzinfo=UTC),
        )
        # Item C expires in 3 days, purchased later
        mid_later_purchase = _item(
            milk,
            "3.00",
            "dl",
            expiry_date=today + timedelta(days=3),
            purchase_date=today - timedelta(days=1),
            created_at=datetime(2026, 12, 17, tzinfo=UTC),
        )

        ing = _ingredient("Milk", amount="6.00", unit="dl", product=milk)
        recipe = _recipe("Pancakes", [ing], servings="2")

        plan = plan_recipe_cook(
            recipe,
            {milk.id: [mid_later_purchase, mid_earlier_purchase, opened_soon]},
            RecipeCookRequest(dry_run=True),
            swap_products={},
        )

        assert plan.shortages == []
        assert [d.inventory_item_id for d in plan.deductions] == [
            opened_soon.id,
            mid_earlier_purchase.id,
            mid_later_purchase.id,
        ]
        assert [d.amount for d in plan.deductions] == [
            Decimal("2.00"),
            Decimal("3.00"),
            Decimal("1.00"),
        ]
        assert [d.remaining for d in plan.deductions] == [
            Decimal("0.00"),
            Decimal("0.00"),
            Decimal("2.00"),
        ]
        assert [d.status for d in plan.deductions] == ["empty", "empty", "partial"]

    def test_unit_conversions_volume_and_piece_grams(self) -> None:
        today = date(2026, 12, 21)
        cream = _product("Cream", default_unit="dl")
        onion = _product(
            "Yellow onion", default_unit="g", avg_piece_grams=Decimal("150")
        )

        cream_item = _item(cream, "2.00", "dl", expiry_date=today + timedelta(days=4))
        onion_item = _item(onion, "500.00", "g", expiry_date=today + timedelta(days=8))

        # 2 tbsp = 30 ml = 0.30 dl; 2 pcs onion = 300 g
        ing_cream = _ingredient(
            "Cream", amount="2", unit="tbsp", product=cream, order=0
        )
        ing_onion = _ingredient("Onion", amount="2", unit="pcs", product=onion, order=1)
        recipe = _recipe("Sauce", [ing_cream, ing_onion], servings="2")

        plan = plan_recipe_cook(
            recipe,
            {cream.id: [cream_item], onion.id: [onion_item]},
            RecipeCookRequest(dry_run=True),
            swap_products={},
        )

        assert plan.shortages == []
        assert len(plan.deductions) == 2
        assert plan.deductions[0].amount == Decimal("0.30")
        assert plan.deductions[0].unit == "dl"
        assert plan.deductions[0].remaining == Decimal("1.70")
        assert plan.deductions[1].amount == Decimal("300.00")
        assert plan.deductions[1].unit == "g"
        assert plan.deductions[1].remaining == Decimal("200.00")

    def test_servings_scaling_and_duplicate_product_across_ingredients_aggregate(
        self,
    ) -> None:
        today = date(2026, 12, 21)
        butter = _product("Butter", default_unit="g")
        butter_item = _item(
            butter, "100.00", "g", expiry_date=today + timedelta(days=5)
        )

        ing1 = _ingredient(
            "Butter (dough)", amount="25", unit="g", product=butter, order=0
        )
        ing2 = _ingredient(
            "Butter (glaze)", amount="15", unit="g", product=butter, order=1
        )
        recipe = _recipe("Buns", [ing1, ing2], servings="2")

        # Double servings -> 50g + 30g = 80g total from one 100g item
        plan = plan_recipe_cook(
            recipe,
            {butter.id: [butter_item]},
            RecipeCookRequest(servings=Decimal("4"), dry_run=True),
            swap_products={},
        )

        assert plan.shortages == []
        assert len(plan.deductions) == 2
        assert plan.deductions[0].amount == Decimal("50.00")
        assert plan.deductions[0].remaining == Decimal("50.00")
        assert plan.deductions[1].amount == Decimal("30.00")
        assert plan.deductions[1].remaining == Decimal("20.00")
        assert plan.item_totals == {butter_item.id: Decimal("80.00")}

    def test_optional_shortages_do_not_block_and_swaps_override_product_with_ratio(
        self,
    ) -> None:
        today = date(2026, 12, 21)
        sour_cream = _product("Sour cream", default_unit="dl")
        yoghurt = _product("Greek yoghurt", default_unit="dl")
        yoghurt_item = _item(
            yoghurt, "5.00", "dl", expiry_date=today + timedelta(days=4)
        )

        ing_main = _ingredient(
            "Sour cream", amount="2.00", unit="dl", product=sour_cream, order=0
        )
        ing_opt_unlinked = _ingredient(
            "Fresh dill", amount="1", unit="tbsp", optional=True, order=1
        )
        recipe = _recipe("Dip", [ing_main, ing_opt_unlinked], servings="2")

        swap = RecipeCookSwapIn(
            recipe_ingredient_id=ing_main.id,
            product_id=yoghurt.id,
            ratio=Decimal("1.5"),
        )
        plan = plan_recipe_cook(
            recipe,
            {yoghurt.id: [yoghurt_item]},
            RecipeCookRequest(swaps=[swap], dry_run=True),
            swap_products={yoghurt.id: yoghurt},
        )

        # Required ingredient satisfied via swap (2 dl * 1.5 = 3 dl); optional unlinked is non-blocking
        assert len(plan.deductions) == 1
        assert plan.deductions[0].product_id == yoghurt.id
        assert plan.deductions[0].amount == Decimal("3.00")
        assert plan.deductions[0].swapped is True
        assert len(plan.shortages) == 1
        assert plan.shortages[0].optional is True
        assert plan.shortages[0].reason == "unlinked"
        assert plan.blocking_shortages == []
        # Original ingredient link untouched
        assert ing_main.product_master_id == sour_cream.id

    def test_unit_mismatch_and_partial_shortages_classified(self) -> None:
        today = date(2026, 12, 21)
        flour = _product("Flour", default_unit="g")
        eggs = _product("Eggs", default_unit="pcs")  # no avg_piece_grams

        flour_item = _item(flour, "100.00", "g", expiry_date=today + timedelta(days=30))
        eggs_item = _item(eggs, "6.00", "pcs", expiry_date=today + timedelta(days=10))

        ing_flour = _ingredient("Flour", amount="250", unit="g", product=flour, order=0)
        ing_eggs = _ingredient("Eggs", amount="100", unit="g", product=eggs, order=1)
        recipe = _recipe("Cake", [ing_flour, ing_eggs], servings="2")

        plan = plan_recipe_cook(
            recipe,
            {flour.id: [flour_item], eggs.id: [eggs_item]},
            RecipeCookRequest(dry_run=True),
            swap_products={},
        )

        assert len(plan.shortages) == 2
        by_id: dict[UUID, object] = {s.recipe_ingredient_id: s for s in plan.shortages}
        flour_short = by_id[ing_flour.id]
        eggs_short = by_id[ing_eggs.id]
        assert flour_short.reason == "partial"  # type: ignore[attr-defined]
        assert flour_short.shortage_amount == Decimal("150.00")  # type: ignore[attr-defined]
        assert eggs_short.reason == "unit_mismatch"  # type: ignore[attr-defined]
        assert len(plan.blocking_shortages) == 2
