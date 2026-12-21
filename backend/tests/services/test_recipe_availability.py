"""Unit tests for recipe availability and cookability scoring (RC3)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.models.recipe import LinkSource
from app.services.recipe_availability import (
    evaluate_recipe_availability,
    rank_recipes_availability,
)


def _product(
    name: str = "Milk",
    *,
    product_id: UUID | None = None,
    default_unit: str = "dl",
    avg_piece_grams: Decimal | None = None,
    opened_shelf_life_days: int | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=product_id or uuid4(),
        canonical_name=name,
        default_unit=default_unit,
        avg_piece_grams=avg_piece_grams,
        opened_shelf_life_days=opened_shelf_life_days,
    )


def _item(
    product_id: UUID,
    quantity: Decimal | str,
    unit: str,
    expiry_date: date,
    *,
    status: str = "sealed",
    opened_date: date | None = None,
    location: str = "main_fridge",
    expiry_source: str = "calculated",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        product_master_id=product_id,
        current_quantity=Decimal(str(quantity)),
        unit=unit,
        expiry_date=expiry_date,
        status=status,
        opened_date=opened_date,
        location=location,
        expiry_source=expiry_source,
    )


def _ingredient(
    name: str,
    *,
    amount: Decimal | str | None = None,
    unit: str | None = None,
    optional: bool = False,
    product: SimpleNamespace | None = None,
    link_source: str | None = None,
    shared_product: SimpleNamespace | None = None,
    shared_link_source: str | None = None,
) -> SimpleNamespace:
    shared = None
    if shared_product is not None:
        shared = SimpleNamespace(
            id=uuid4(),
            product_master_id=shared_product.id,
            product_master=shared_product,
            link_source=shared_link_source or LinkSource.EXACT_KEY.value,
        )
    return SimpleNamespace(
        id=uuid4(),
        name=name,
        amount=Decimal(str(amount)) if amount is not None else None,
        unit=unit,
        optional=optional,
        product_master_id=product.id if product is not None else None,
        product_master=product,
        link_source=(
            link_source
            if link_source is not None
            else (LinkSource.EXACT_KEY.value if product is not None else None)
        ),
        ingredient=shared,
    )


def _recipe(
    name: str,
    ingredients: list[SimpleNamespace],
    *,
    servings: Decimal | str = "4",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        name=name,
        servings=Decimal(str(servings)),
        ingredients=ingredients,
    )


class TestUnitConversionsAndStatus:
    def test_volume_conversions_dl_tbsp_tsp(self) -> None:
        oil = _product("Olive oil", default_unit="dl")
        recipe = _recipe(
            "Dressing",
            [
                _ingredient("Olive oil", amount="2", unit="tbsp", product=oil),
                _ingredient("Extra oil", amount="6", unit="tsp", product=oil),
            ],
            servings="2",
        )
        # 0.30 dl = 30 ml = 2 tbsp = 6 tsp
        items = {oil.id: [_item(oil.id, "0.30", "dl", date(2026, 12, 30))]}
        result = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))

        assert result.cookable is True
        assert result.available_ratio == 1.0
        assert result.ingredients[0].status == "available"
        assert result.ingredients[0].available_amount == Decimal("2.00")
        assert result.ingredients[0].shortage_amount is None
        assert result.ingredients[1].status == "available"
        assert result.ingredients[1].available_amount == Decimal("6.00")

    def test_partial_status_returns_available_and_shortage(self) -> None:
        milk = _product("Milk", default_unit="dl")
        recipe = _recipe(
            "Porridge",
            [_ingredient("Milk", amount="5", unit="dl", product=milk)],
            servings="2",
        )
        # 20 tbsp = 300 ml = 3 dl -> partial, short 2 dl
        items = {milk.id: [_item(milk.id, "20", "tbsp", date(2026, 12, 25))]}
        result = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))

        assert result.cookable is False
        assert result.available_ratio == 0.0
        assert result.partial_count == 1
        ing = result.ingredients[0]
        assert ing.status == "partial"
        assert ing.required_amount == Decimal("5")
        assert ing.available_amount == Decimal("3.00")
        assert ing.shortage_amount == Decimal("2.00")
        assert ing.unit_mismatch is False

    def test_pcs_and_grams_convert_via_avg_piece_grams(self) -> None:
        onion = _product("Onion", default_unit="g", avg_piece_grams=Decimal("150"))
        recipe = _recipe(
            "Soup",
            [
                _ingredient("Onion pieces", amount="2", unit="pcs", product=onion),
                _ingredient("Onion weight", amount="300", unit="g", product=onion),
            ],
            servings="2",
        )
        # 150 g + 1 pcs (150 g) = 300 g = 2 pcs
        items = {
            onion.id: [
                _item(onion.id, "150", "g", date(2026, 12, 28)),
                _item(onion.id, "1", "pcs", date(2026, 12, 29)),
            ]
        }
        result = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))

        assert result.cookable is True
        assert result.ingredients[0].status == "available"
        assert result.ingredients[0].available_amount == Decimal("2.00")
        assert result.ingredients[1].status == "available"
        assert result.ingredients[1].available_amount == Decimal("300.00")

    def test_incompatible_unit_without_avg_piece_grams_flags_unit_mismatch(
        self,
    ) -> None:
        cheese = _product("Cheese", default_unit="g", avg_piece_grams=None)
        recipe = _recipe(
            "Toast",
            [_ingredient("Cheese", amount="2", unit="pcs", product=cheese)],
            servings="1",
        )
        items = {cheese.id: [_item(cheese.id, "200", "g", date(2026, 12, 28))]}
        result = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))

        assert result.cookable is False
        ing = result.ingredients[0]
        assert ing.status == "missing"
        assert ing.unit_mismatch is True
        assert ing.available_amount == Decimal("0.00")
        assert ing.shortage_amount == Decimal("2")

    def test_unlinked_and_amount_none_rules(self) -> None:
        salt = _product("Salt", default_unit="g")
        pepper = _product("Pepper", default_unit="g")
        recipe = _recipe(
            "Seasoned",
            [
                _ingredient("Salt", amount=None, unit=None, product=salt),
                _ingredient("Pepper", amount=None, unit=None, product=pepper),
                _ingredient("Mystery spice", amount="1", unit="tsp", product=None),
            ],
            servings="2",
        )
        items = {salt.id: [_item(salt.id, "500", "g", date(2027, 6, 1))]}
        result = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))

        assert result.ingredients[0].status == "available"
        assert result.ingredients[0].shortage_amount is None
        assert result.ingredients[1].status == "missing"
        assert result.ingredients[1].shortage_amount is None
        assert result.ingredients[1].unit_mismatch is False
        assert result.ingredients[2].status == "unlinked"
        assert result.ingredients[2].available_amount is None
        assert result.ingredients[2].shortage_amount is None
        assert result.required_count == 3
        assert result.available_count == 1
        assert result.missing_count == 1
        assert result.unlinked_count == 1
        assert result.cookable is False

    def test_effective_link_falls_back_to_shared_ingredient_and_override_wins(
        self,
    ) -> None:
        shared_prod = _product("Shared Milk", default_unit="dl")
        override_prod = _product("Oat Milk", default_unit="dl")
        recipe = _recipe(
            "Latte",
            [
                _ingredient(
                    "Milk",
                    amount="2",
                    unit="dl",
                    product=None,
                    shared_product=shared_prod,
                ),
                _ingredient(
                    "Foam",
                    amount="1",
                    unit="dl",
                    product=override_prod,
                    link_source=LinkSource.COOK.value,
                    shared_product=shared_prod,
                ),
            ],
            servings="1",
        )
        items = {
            shared_prod.id: [_item(shared_prod.id, "5", "dl", date(2026, 12, 25))],
            # override_prod has no stock -> should be missing, not fall back to shared_prod
        }
        result = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))

        assert result.ingredients[0].status == "available"
        assert result.ingredients[0].product_id == shared_prod.id
        assert result.ingredients[1].status == "missing"
        assert result.ingredients[1].product_id == override_prod.id
        assert result.ingredients[1].link_source == LinkSource.COOK


class TestOptionalAndScaling:
    def test_optional_ingredients_excluded_from_ratio_and_cookable(self) -> None:
        pasta = _product("Pasta", default_unit="g")
        recipe = _recipe(
            "Simple Pasta",
            [
                _ingredient("Pasta", amount="200", unit="g", product=pasta),
                _ingredient(
                    "Truffle",
                    amount="10",
                    unit="g",
                    optional=True,
                    product=None,
                ),
            ],
            servings="2",
        )
        items = {pasta.id: [_item(pasta.id, "500", "g", date(2027, 1, 1))]}
        result = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))

        assert len(result.ingredients) == 2
        assert result.ingredients[1].optional is True
        assert result.ingredients[1].status == "unlinked"
        assert result.required_count == 1
        assert result.available_count == 1
        assert result.unlinked_count == 0
        assert result.available_ratio == 1.0
        assert result.cookable is True

    def test_zero_required_ingredients_is_cookable_with_ratio_one(self) -> None:
        recipe = _recipe(
            "Garnish Only",
            [_ingredient("Parsley", optional=True, product=None)],
            servings="1",
        )
        result = evaluate_recipe_availability(recipe, {}, today=date(2026, 12, 21))

        assert result.required_count == 0
        assert result.available_count == 0
        assert result.available_ratio == 1.0
        assert result.cookable is True

    def test_servings_scaling_affects_availability(self) -> None:
        flour = _product("Flour", default_unit="g")
        recipe = _recipe(
            "Bread",
            [_ingredient("Flour", amount="200", unit="g", product=flour)],
            servings="2",
        )
        items = {flour.id: [_item(flour.id, "300", "g", date(2027, 1, 1))]}

        base = evaluate_recipe_availability(recipe, items, today=date(2026, 12, 21))
        assert base.cookable is True
        assert base.scaled_servings is None

        doubled = evaluate_recipe_availability(
            recipe, items, servings=Decimal("4"), today=date(2026, 12, 21)
        )
        assert doubled.cookable is False
        assert doubled.scaled_servings == Decimal("4.00")
        assert doubled.ingredients[0].status == "partial"
        assert doubled.ingredients[0].required_amount == Decimal("400.00")
        assert doubled.ingredients[0].available_amount == Decimal("300.00")
        assert doubled.ingredients[0].shortage_amount == Decimal("100.00")


class TestRankingAndExpiring:
    def test_strategy_all_ordering(self) -> None:
        p1 = _product("P1", default_unit="g")
        p2 = _product("P2", default_unit="g")
        r_zeta = _recipe(
            "Zeta", [_ingredient("P1", amount="100", unit="g", product=p1)]
        )
        r_alpha = _recipe(
            "Alpha", [_ingredient("P1", amount="100", unit="g", product=p1)]
        )
        r_half = _recipe(
            "Beta Half",
            [
                _ingredient("P1", amount="100", unit="g", product=p1),
                _ingredient("P2", amount="100", unit="g", product=p2),
            ],
        )
        items = {p1.id: [_item(p1.id, "500", "g", date(2027, 1, 1))]}

        ranked = rank_recipes_availability(
            [r_zeta, r_half, r_alpha],
            items,
            strategy="all",
            now=datetime(2026, 12, 21, 12, 0, tzinfo=UTC),
        )
        assert [r.recipe_name for r in ranked] == ["Alpha", "Zeta", "Beta Half"]

    def test_strategy_expiring_uses_helsinki_date_and_effective_opened_expiry(
        self,
    ) -> None:
        # 2026-12-21 22:30 UTC is 2026-12-22 00:30 in Europe/Helsinki (UTC+2 in winter).
        now_utc = datetime(2026, 12, 21, 22, 30, tzinfo=UTC)

        cream = _product("Cream", default_unit="dl", opened_shelf_life_days=2)
        milk = _product("Milk", default_unit="dl")
        flour = _product("Flour", default_unit="g")

        # Cream has sealed expiry 2026-12-30, but opened on 2026-12-20 with 2-day opened life
        # -> effective expiry is 2026-12-22 (0 days left in Helsinki -> weight 1.0).
        r_cream = _recipe(
            "Cream Sauce", [_ingredient("Cream", amount="2", unit="dl", product=cream)]
        )
        # Milk expires 2026-12-24 (2 days left in Helsinki -> weight 1/3).
        r_milk = _recipe(
            "Milk Soup", [_ingredient("Milk", amount="2", unit="dl", product=milk)]
        )
        # Flour expires in a year -> very small weight.
        r_flour = _recipe(
            "Flatbread", [_ingredient("Flour", amount="200", unit="g", product=flour)]
        )

        items = {
            cream.id: [
                _item(
                    cream.id,
                    "2",
                    "dl",
                    date(2026, 12, 30),
                    status="opened",
                    opened_date=date(2026, 12, 20),
                )
            ],
            milk.id: [_item(milk.id, "2", "dl", date(2026, 12, 24))],
            flour.id: [_item(flour.id, "500", "g", date(2027, 12, 22))],
        }

        ranked = rank_recipes_availability(
            [r_flour, r_milk, r_cream],
            items,
            strategy="expiring",
            now=now_utc,
        )
        assert [r.recipe_name for r in ranked] == [
            "Cream Sauce",
            "Milk Soup",
            "Flatbread",
        ]
        assert ranked[0].ingredients[0].earliest_expiry == date(2026, 12, 22)
        assert ranked[0].expiring_score == pytest.approx(1.0)
        assert ranked[1].expiring_score == pytest.approx(1 / 3, rel=1e-3)
        assert (
            ranked[0].expiring_score
            > ranked[1].expiring_score
            > ranked[2].expiring_score
        )

    def test_already_expired_item_weighted_highest(self) -> None:
        p_expired = _product("Spinach", default_unit="g")
        p_soon = _product("Carrots", default_unit="g")

        r_expired = _recipe(
            "Spinach Omelette",
            [_ingredient("Spinach", amount="100", unit="g", product=p_expired)],
        )
        r_soon = _recipe(
            "Carrot Salad",
            [_ingredient("Carrots", amount="100", unit="g", product=p_soon)],
        )
        items = {
            p_expired.id: [_item(p_expired.id, "100", "g", date(2026, 12, 19))],
            p_soon.id: [_item(p_soon.id, "100", "g", date(2026, 12, 22))],
        }

        ranked = rank_recipes_availability(
            [r_soon, r_expired],
            items,
            strategy="expiring",
            now=datetime(2026, 12, 21, 10, 0, tzinfo=UTC),
        )
        assert ranked[0].recipe_name == "Spinach Omelette"
        assert ranked[0].expiring_score > ranked[1].expiring_score
