"""Unit tests for recipe swaps neighbour matching and honest swap availability (RC6)."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.services.recipe_availability import evaluate_recipe_availability
from app.services.recipe_swaps import match_neighbour_groups


def _product(
    name: str,
    *,
    fi_name: str | None = None,
    avg_piece_grams: Decimal | None = None,
    opened_shelf_life_days: int | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        canonical_name=name,
        display_names={"fi": fi_name} if fi_name else {},
        avg_piece_grams=avg_piece_grams,
        opened_shelf_life_days=opened_shelf_life_days,
    )


def _item(
    product: SimpleNamespace,
    qty: str | Decimal,
    unit: str,
    *,
    expiry_date: date | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        product_master_id=product.id,
        current_quantity=Decimal(str(qty)),
        unit=unit,
        expiry_date=expiry_date or (date(2026, 12, 25)),
        opened_date=None,
        location="refrigerator",
        expiry_source="label",
    )


def _swap(product: SimpleNamespace, *, ratio: str | Decimal = "1") -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        product_master_id=product.id,
        product_master=product,
        ratio=Decimal(str(ratio)),
    )


def _ingredient(
    name: str,
    *,
    amount: str | Decimal | None = "2",
    unit: str | None = "dl",
    product: SimpleNamespace | None = None,
    optional: bool = False,
    swaps: list[SimpleNamespace] | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        name=name,
        amount=Decimal(str(amount)) if amount is not None else None,
        unit=unit,
        optional=optional,
        product_master_id=product.id if product is not None else None,
        product_master=product,
        link_source="exact_key" if product is not None else None,
        ingredient=None,
        swaps=swaps or [],
    )


class TestNeighbourGroupMatching:
    def test_finnish_and_english_cultured_dairy_share_group(self) -> None:
        sour_cream = match_neighbour_groups(["Sour cream"])
        ranskankerma = match_neighbour_groups(["Valio Ranskankerma 200g"])
        greek = match_neighbour_groups(["Greek yoghurt"])
        rahka = match_neighbour_groups(["Maitorahka"])

        assert "Cultured dairy" in sour_cream
        assert "Cultured dairy" in ranskankerma
        assert "Cultured dairy" in greek
        assert "Cultured dairy" in rahka

    def test_milk_and_oat_drink_share_group(self) -> None:
        assert "Milk & plant drinks" in match_neighbour_groups(["Kevytmaito"])
        assert "Milk & plant drinks" in match_neighbour_groups(["Oat drink"])
        assert "Milk & plant drinks" in match_neighbour_groups(["Kaurajuoma"])

    def test_word_boundaries_prevent_false_compound_matches(self) -> None:
        # "voi" must not match "voileipä"; "kana" must not match "kananmuna"
        assert "Cooking fats" not in match_neighbour_groups(["Voileipä"])
        assert "Poultry & plant protein" not in match_neighbour_groups(["Kananmuna"])
        assert "Cooking fats" in match_neighbour_groups(["Voi"])
        assert "Poultry & plant protein" in match_neighbour_groups(["Kana"])


class TestAvailabilitySwapHonesty:
    def test_confirmed_swap_in_stock_reports_separately_without_mutating_cookable(
        self,
    ) -> None:
        today = date(2026, 12, 21)
        flour = _product("Wheat flour")
        sour_cream = _product("Sour cream")
        greek_yogurt = _product("Greek yoghurt", fi_name="Kreikkalainen jogurtti")

        recipe = SimpleNamespace(
            id=uuid4(),
            name="Blini",
            servings=Decimal("2"),
            ingredients=[
                _ingredient("Wheat flour", amount="200", unit="g", product=flour),
                _ingredient(
                    "Sour cream",
                    amount="2",
                    unit="dl",
                    product=sour_cream,
                    swaps=[_swap(greek_yogurt, ratio="1")],
                ),
            ],
        )

        stock = {
            flour.id: [
                _item(flour, "500", "g", expiry_date=today + timedelta(days=30))
            ],
            greek_yogurt.id: [
                _item(greek_yogurt, "3", "dl", expiry_date=today + timedelta(days=4))
            ],
        }

        avail = evaluate_recipe_availability(recipe, stock, today=today)

        # Exact-link cookability stays strictly honest
        assert avail.cookable is False
        assert avail.available_ratio == 0.5
        assert avail.available_count == 1
        assert avail.missing_count == 1
        assert avail.ingredients[1].status == "missing"

        # Confirmed swap is reported beside exact-link availability
        assert avail.cookable_with_swaps is True
        assert avail.swaps_needed_count == 1
        assert len(avail.ingredients[1].confirmed_swaps) == 1
        swap_info = avail.ingredients[1].confirmed_swaps[0]
        assert swap_info.product_id == greek_yogurt.id
        assert swap_info.product_name_fi == "Kreikkalainen jogurtti"
        assert swap_info.in_stock is True
        assert swap_info.covers_requirement is True
        assert swap_info.available_amount == Decimal("3.00")
        assert swap_info.earliest_expiry_date == today + timedelta(days=4)

    def test_confirmed_swap_respects_ratio_when_checking_coverage(self) -> None:
        today = date(2026, 12, 21)
        butter = _product("Butter")
        oil = _product("Olive oil")

        recipe = SimpleNamespace(
            id=uuid4(),
            name="Cake",
            servings=Decimal("1"),
            ingredients=[
                _ingredient(
                    "Butter",
                    amount="100",
                    unit="g",
                    product=butter,
                    swaps=[_swap(oil, ratio="1.5")],  # needs 150g oil
                ),
            ],
        )

        # Only 120g oil in stock -> does NOT cover 150g
        stock = {
            oil.id: [_item(oil, "120", "g", expiry_date=today + timedelta(days=10))]
        }
        avail = evaluate_recipe_availability(recipe, stock, today=today)
        assert avail.cookable is False
        assert avail.cookable_with_swaps is False
        assert avail.swaps_needed_count == 0
        assert avail.ingredients[0].confirmed_swaps[0].in_stock is True
        assert avail.ingredients[0].confirmed_swaps[0].covers_requirement is False

        # 150g oil in stock -> covers 150g
        stock[oil.id] = [_item(oil, "150", "g", expiry_date=today + timedelta(days=10))]
        avail2 = evaluate_recipe_availability(recipe, stock, today=today)
        assert avail2.cookable is False
        assert avail2.cookable_with_swaps is True
        assert avail2.swaps_needed_count == 1
        assert avail2.ingredients[0].confirmed_swaps[0].covers_requirement is True

    def test_already_cookable_recipe_needs_zero_swaps(self) -> None:
        today = date(2026, 12, 21)
        milk = _product("Milk")
        oat = _product("Oat drink")

        recipe = SimpleNamespace(
            id=uuid4(),
            name="Porridge",
            servings=Decimal("1"),
            ingredients=[
                _ingredient(
                    "Milk",
                    amount="2",
                    unit="dl",
                    product=milk,
                    swaps=[_swap(oat, ratio="1")],
                ),
            ],
        )
        stock = {
            milk.id: [_item(milk, "5", "dl", expiry_date=today + timedelta(days=3))],
            oat.id: [_item(oat, "5", "dl", expiry_date=today + timedelta(days=5))],
        }
        avail = evaluate_recipe_availability(recipe, stock, today=today)
        assert avail.cookable is True
        assert avail.cookable_with_swaps is True
        assert avail.swaps_needed_count == 0
        assert len(avail.ingredients[0].confirmed_swaps) == 1

    def test_unlinked_ingredient_with_confirmed_swap_stays_unlinked(self) -> None:
        today = date(2026, 12, 21)
        oat = _product("Oat drink")
        recipe = SimpleNamespace(
            id=uuid4(),
            name="Smoothie",
            servings=Decimal("1"),
            ingredients=[
                _ingredient(
                    "Mystery milk",
                    amount="2",
                    unit="dl",
                    product=None,
                    swaps=[_swap(oat, ratio="1")],
                ),
            ],
        )
        stock = {oat.id: [_item(oat, "4", "dl", expiry_date=today + timedelta(days=5))]}
        avail = evaluate_recipe_availability(recipe, stock, today=today)
        assert avail.cookable is False
        assert avail.unlinked_count == 1
        assert avail.ingredients[0].status == "unlinked"
        assert avail.cookable_with_swaps is True
        assert avail.swaps_needed_count == 1
