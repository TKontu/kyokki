"""Recipe availability and cookability evaluation (RC3).

Computes per-ingredient stock status (``available | partial | missing | unlinked``),
shortage amounts, cookability ratios, and expiring-stock priority scores from exact
product links only (swaps from RC6 are never folded into cookability).
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.crud.inventory_item import INACTIVE_STATUSES
from app.domain.units import canonical_factor
from app.models.inventory_item import InventoryItem
from app.models.recipe import (
    Ingredient,
    LinkSource,
    Recipe,
    RecipeIngredient,
    RecipeSwap,
)
from app.schemas.recipe import (
    ConfirmedSwapAvailability,
    CookableStrategy,
    IngredientAvailabilityResponse,
    IngredientAvailabilityStatus,
    RecipeAvailabilityResponse,
)
from app.services.recipes import RecipeNotFoundError, _scale_amount
from app.services.shopping_generate import _factor as _same_canonical_factor
from app.services.shopping_generate import _Incompatible

#: Household timezone, shared with ``services.runout`` and ``services.waste_stats``.
TZ = ZoneInfo("Europe/Helsinki")

_CENT = Decimal("0.01")

#: Millilitres per canonical DEC-1 volume unit (metric kitchen measures).
_VOLUME_ML: dict[str, Decimal] = {
    "dl": Decimal("100"),
    "tbsp": Decimal("15"),
    "tsp": Decimal("5"),
}


def _quantise(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _convert_amount(
    quantity: Decimal,
    from_unit: str,
    to_unit: str,
    *,
    avg_piece_grams: Decimal | None = None,
) -> Decimal | None:
    """Convert ``quantity`` from ``from_unit`` into ``to_unit``, or return None if incompatible.

    Supports exact canonical matches (via ``shopping_generate._factor``), metric volume
    conversions across ``dl``/``tbsp``/``tsp``, and ``pcs <-> g`` via ``avg_piece_grams``.
    """
    try:
        factor = _same_canonical_factor(from_unit, to_unit)
        return quantity * factor
    except _Incompatible:
        pass

    try:
        from_factor, from_canonical = canonical_factor(from_unit)
        to_factor, to_canonical = canonical_factor(to_unit)
    except ValueError:
        return None

    from_base = quantity * from_factor

    if from_canonical in _VOLUME_ML and to_canonical in _VOLUME_ML:
        ml = from_base * _VOLUME_ML[from_canonical]
        to_base = ml / _VOLUME_ML[to_canonical]
        return to_base / to_factor

    if avg_piece_grams is not None and avg_piece_grams > 0:
        piece_g = Decimal(str(avg_piece_grams))
        if from_canonical == "pcs" and to_canonical == "g":
            return (from_base * piece_g) / to_factor
        if from_canonical == "g" and to_canonical == "pcs":
            return (from_base / piece_g) / to_factor

    return None


def effective_expiry_date(item: Any, product: Any | None) -> date:
    """Effective expiry date of an active inventory item.

    Respects the opened clock (``opened_date + opened_shelf_life_days``) for packaged
    non-frozen items, taking the earlier of that date and ``item.expiry_date``.
    """
    expiry: date = item.expiry_date
    if (
        item.opened_date is not None
        and str(item.location) != "freezer"
        and str(item.expiry_source) != "frozen"
        and product is not None
        and product.avg_piece_grams is None
        and product.opened_shelf_life_days is not None
    ):
        opened_expiry = item.opened_date + timedelta(
            days=int(product.opened_shelf_life_days)
        )
        if opened_expiry < expiry:
            expiry = opened_expiry
    return expiry


def _expiry_weight(days_left: int) -> float:
    """Urgency weight in ``(0, 1]``: expired/today = 1.0, strictly decreasing with days left."""
    return 1.0 / (max(0, days_left) + 1)


def _resolve_effective_link(
    ri: Any,
) -> tuple[UUID | None, Any | None, LinkSource | None]:
    """Effective product link: per-recipe override if set, else shared ingredient link."""
    if ri.product_master_id is not None:
        return (
            cast(UUID, ri.product_master_id),
            ri.product_master,
            LinkSource(ri.link_source) if ri.link_source else None,
        )
    shared = ri.ingredient
    if shared is not None and shared.product_master_id is not None:
        return (
            cast(UUID, shared.product_master_id),
            shared.product_master,
            LinkSource(shared.link_source) if shared.link_source else None,
        )
    return None, None, None


def _evaluate_ingredient(
    ri: Any,
    *,
    factor: Decimal | None,
    active_items: Sequence[Any],
    today: date,
) -> tuple[IngredientAvailabilityResponse, float]:
    """Evaluate one recipe ingredient and return ``(response, expiring_contribution)``."""
    required_amount = _scale_amount(ri.amount, factor)
    unit = str(ri.unit) if ri.unit is not None else None
    product_id, product, link_source = _resolve_effective_link(ri)
    product_name = str(product.canonical_name) if product is not None else None

    if product_id is None:
        return (
            IngredientAvailabilityResponse(
                ingredient_id=ri.id,
                name=str(ri.name),
                optional=bool(ri.optional),
                status="unlinked",
                required_amount=required_amount,
                unit=unit,
                available_amount=None,
                shortage_amount=None,
                unit_mismatch=False,
                product_id=None,
                product_name=None,
                link_source=None,
                earliest_expiry=None,
            ),
            0.0,
        )

    avg_piece_grams = (
        Decimal(str(product.avg_piece_grams))
        if product is not None and product.avg_piece_grams is not None
        else None
    )

    positive_items = [
        item for item in active_items if Decimal(str(item.current_quantity)) > 0
    ]

    # Case 1: unquantified ingredient with no unit ("Salt, to taste").
    if required_amount is None and unit is None:
        if not positive_items:
            return (
                IngredientAvailabilityResponse(
                    ingredient_id=ri.id,
                    name=str(ri.name),
                    optional=bool(ri.optional),
                    status="missing",
                    required_amount=None,
                    unit=None,
                    available_amount=None,
                    shortage_amount=None,
                    unit_mismatch=False,
                    product_id=product_id,
                    product_name=product_name,
                    link_source=link_source,
                    earliest_expiry=None,
                ),
                0.0,
            )
        earliest = min(effective_expiry_date(it, product) for it in positive_items)
        return (
            IngredientAvailabilityResponse(
                ingredient_id=ri.id,
                name=str(ri.name),
                optional=bool(ri.optional),
                status="available",
                required_amount=None,
                unit=None,
                available_amount=None,
                shortage_amount=None,
                unit_mismatch=False,
                product_id=product_id,
                product_name=product_name,
                link_source=link_source,
                earliest_expiry=earliest,
            ),
            _expiry_weight((earliest - today).days),
        )

    # Case 2: ingredient has a unit (with or without a required amount).
    assert unit is not None
    convertible: list[tuple[date, Decimal]] = []
    had_incompatible = False
    for item in positive_items:
        converted = _convert_amount(
            Decimal(str(item.current_quantity)),
            str(item.unit),
            unit,
            avg_piece_grams=avg_piece_grams,
        )
        if converted is None:
            had_incompatible = True
        elif converted > 0:
            convertible.append((effective_expiry_date(item, product), converted))

    convertible.sort(key=lambda pair: pair[0])
    total_exact = sum((qty for _, qty in convertible), Decimal(0))
    total_quantised = _quantise(total_exact)
    earliest_expiry = convertible[0][0] if convertible else None

    status: IngredientAvailabilityStatus
    available_amount: Decimal
    shortage_amount: Decimal | None
    unit_mismatch = False
    expiring_contribution = 0.0

    if required_amount is None:
        if total_quantised > 0:
            status = "available"
            available_amount = total_quantised
            shortage_amount = None
            assert earliest_expiry is not None
            expiring_contribution = _expiry_weight((earliest_expiry - today).days)
        else:
            status = "missing"
            available_amount = Decimal("0.00")
            shortage_amount = None
            unit_mismatch = had_incompatible
    elif total_quantised >= required_amount:
        status = "available"
        available_amount = total_quantised
        shortage_amount = None
        expiring_contribution = _fefo_expiring_score(
            convertible, required_amount, today
        )
    elif total_quantised > 0:
        status = "partial"
        available_amount = total_quantised
        shortage_amount = _quantise(required_amount - total_quantised)
        expiring_contribution = _fefo_expiring_score(
            convertible, required_amount, today
        )
    else:
        status = "missing"
        available_amount = Decimal("0.00")
        shortage_amount = required_amount
        unit_mismatch = had_incompatible

    return (
        IngredientAvailabilityResponse(
            ingredient_id=ri.id,
            name=str(ri.name),
            optional=bool(ri.optional),
            status=status,
            required_amount=required_amount,
            unit=unit,
            available_amount=available_amount,
            shortage_amount=shortage_amount,
            unit_mismatch=unit_mismatch,
            product_id=product_id,
            product_name=product_name,
            link_source=link_source,
            earliest_expiry=earliest_expiry if total_quantised > 0 else None,
        ),
        expiring_contribution,
    )


def _fefo_expiring_score(
    convertible_sorted: Sequence[tuple[date, Decimal]],
    required_amount: Decimal,
    today: date,
) -> float:
    """Quantity-weighted urgency score across the items consumed FEFO for ``required_amount``."""
    if required_amount <= 0:
        return 0.0
    remaining = required_amount
    score = 0.0
    for exp_date, qty in convertible_sorted:
        if remaining <= 0:
            break
        take = min(remaining, qty)
        fraction = float(take / required_amount)
        score += fraction * _expiry_weight((exp_date - today).days)
        remaining -= take
    return score


def _evaluate_confirmed_swaps(
    ri: Any,
    *,
    required_amount: Decimal | None,
    unit: str | None,
    active_items_by_product: Mapping[UUID, Sequence[Any]],
) -> list[ConfirmedSwapAvailability]:
    """Evaluate confirmed swaps saved on ``ri`` against active stock (RC6).

    Never mutates exact-link status; purely reports swap coverage beside it.
    """
    swaps = getattr(ri, "swaps", None) or ()
    results: list[ConfirmedSwapAvailability] = []
    for swap in swaps:
        swap_product_id = cast(UUID, swap.product_master_id)
        swap_product = getattr(swap, "product_master", None)
        swap_name = str(swap_product.canonical_name) if swap_product is not None else ""
        display_names = (
            getattr(swap_product, "display_names", None)
            if swap_product is not None
            else None
        )
        swap_name_fi = (
            str(display_names["fi"])
            if isinstance(display_names, dict) and display_names.get("fi")
            else None
        )
        ratio = Decimal(str(swap.ratio))
        items = active_items_by_product.get(swap_product_id, ())
        positive_items = [
            item for item in items if Decimal(str(item.current_quantity)) > 0
        ]
        in_stock = bool(positive_items)
        earliest = (
            min(effective_expiry_date(it, swap_product) for it in positive_items)
            if positive_items
            else None
        )

        available_amount: Decimal | None = None
        covers_requirement = False
        if in_stock:
            if required_amount is None and unit is None:
                covers_requirement = True
            else:
                assert unit is not None
                avg_piece_grams = (
                    Decimal(str(swap_product.avg_piece_grams))
                    if swap_product is not None
                    and swap_product.avg_piece_grams is not None
                    else None
                )
                total_exact = Decimal(0)
                for item in positive_items:
                    converted = _convert_amount(
                        Decimal(str(item.current_quantity)),
                        str(item.unit),
                        unit,
                        avg_piece_grams=avg_piece_grams,
                    )
                    if converted is not None and converted > 0:
                        total_exact += converted
                available_amount = _quantise(total_exact)
                if required_amount is None:
                    covers_requirement = available_amount > 0
                else:
                    needed = _quantise(required_amount * ratio)
                    covers_requirement = available_amount >= needed

        results.append(
            ConfirmedSwapAvailability(
                swap_id=swap.id,
                product_id=swap_product_id,
                product_name=swap_name,
                product_name_fi=swap_name_fi,
                ratio=ratio,
                in_stock=in_stock,
                available_amount=available_amount,
                unit=unit,
                covers_requirement=covers_requirement,
                earliest_expiry_date=earliest,
            )
        )

    results.sort(
        key=lambda s: (
            not s.covers_requirement,
            not s.in_stock,
            s.earliest_expiry_date or date.max,
            s.product_name.casefold(),
        )
    )
    return results


def evaluate_recipe_availability(
    recipe: Any,
    active_items_by_product: Mapping[UUID, Sequence[Any]],
    *,
    servings: Decimal | None = None,
    today: date | None = None,
) -> RecipeAvailabilityResponse:
    """Evaluate availability and expiring score for one recipe from preloaded stock."""
    eval_today = today or datetime.now(UTC).astimezone(TZ).date()
    base_servings = Decimal(str(recipe.servings))
    factor: Decimal | None = None
    scaled_servings: Decimal | None = None
    if servings is not None:
        scaled_servings = _quantise(Decimal(str(servings)))
        factor = Decimal(str(servings)) / base_servings

    ingredient_responses: list[IngredientAvailabilityResponse] = []
    required_count = 0
    available_count = 0
    partial_count = 0
    missing_count = 0
    unlinked_count = 0
    swaps_covered_count = 0
    expiring_score = 0.0

    for ri in recipe.ingredients:
        product_id, _, _ = _resolve_effective_link(ri)
        stock_items = (
            active_items_by_product.get(product_id, ())
            if product_id is not None
            else ()
        )
        ing_resp, contrib = _evaluate_ingredient(
            ri,
            factor=factor,
            active_items=stock_items,
            today=eval_today,
        )
        confirmed_swaps = _evaluate_confirmed_swaps(
            ri,
            required_amount=ing_resp.required_amount,
            unit=ing_resp.unit,
            active_items_by_product=active_items_by_product,
        )
        if confirmed_swaps:
            ing_resp = ing_resp.model_copy(update={"confirmed_swaps": confirmed_swaps})
        ingredient_responses.append(ing_resp)
        expiring_score += contrib

        if not ing_resp.optional:
            required_count += 1
            if ing_resp.status == "available":
                available_count += 1
            else:
                if ing_resp.status == "partial":
                    partial_count += 1
                elif ing_resp.status == "missing":
                    missing_count += 1
                else:
                    unlinked_count += 1
                if any(s.covers_requirement for s in confirmed_swaps):
                    swaps_covered_count += 1

    if required_count == 0:
        available_ratio = 1.0
        cookable = True
    else:
        available_ratio = round(available_count / required_count, 4)
        cookable = available_count == required_count

    cookable_with_swaps = cookable or (
        available_count + swaps_covered_count == required_count
    )
    swaps_needed_count = 0 if cookable else swaps_covered_count

    return RecipeAvailabilityResponse(
        recipe_id=recipe.id,
        recipe_name=str(recipe.name),
        servings=base_servings,
        scaled_servings=scaled_servings,
        cookable=cookable,
        available_ratio=available_ratio,
        required_count=required_count,
        available_count=available_count,
        partial_count=partial_count,
        missing_count=missing_count,
        unlinked_count=unlinked_count,
        expiring_score=round(expiring_score, 4),
        cookable_with_swaps=cookable_with_swaps,
        swaps_needed_count=swaps_needed_count,
        ingredients=ingredient_responses,
    )


def rank_recipes_availability(
    recipes: Sequence[Any],
    active_items_by_product: Mapping[UUID, Sequence[Any]],
    *,
    servings: Decimal | None = None,
    strategy: CookableStrategy = "all",
    now: datetime | None = None,
) -> list[RecipeAvailabilityResponse]:
    """Evaluate and rank recipes by ``strategy`` (``all`` or ``expiring``)."""
    today = (now or datetime.now(UTC)).astimezone(TZ).date()
    results = [
        evaluate_recipe_availability(
            recipe,
            active_items_by_product,
            servings=servings,
            today=today,
        )
        for recipe in recipes
    ]
    if strategy == "expiring":
        results.sort(
            key=lambda r: (
                -r.expiring_score,
                -r.available_ratio,
                r.recipe_name.casefold(),
                r.recipe_name,
            )
        )
    else:
        results.sort(
            key=lambda r: (
                -r.available_ratio,
                not r.cookable,
                r.recipe_name.casefold(),
                r.recipe_name,
            )
        )
    return results


def _availability_load_options() -> tuple[Any, ...]:
    """Eager-load only what availability evaluation needs (ingredients, products, swaps)."""
    return (
        selectinload(Recipe.ingredients).selectinload(RecipeIngredient.product_master),
        selectinload(Recipe.ingredients)
        .selectinload(RecipeIngredient.ingredient)
        .selectinload(Ingredient.product_master),
        selectinload(Recipe.ingredients)
        .selectinload(RecipeIngredient.swaps)
        .selectinload(RecipeSwap.product_master),
    )


async def _load_active_items_by_product(
    db: AsyncSession, product_ids: set[UUID]
) -> dict[UUID, list[InventoryItem]]:
    """Fetch all active inventory items for ``product_ids`` in a single bulk query."""
    if not product_ids:
        return {}
    result = await db.execute(
        select(InventoryItem).where(
            InventoryItem.product_master_id.in_(product_ids),
            InventoryItem.status.notin_(INACTIVE_STATUSES),
            InventoryItem.current_quantity > 0,
        )
    )
    grouped: dict[UUID, list[InventoryItem]] = defaultdict(list)
    for item in result.scalars().all():
        grouped[cast(UUID, item.product_master_id)].append(item)
    return grouped


def _collect_product_ids(recipes: Sequence[Recipe]) -> set[UUID]:
    ids: set[UUID] = set()
    for recipe in recipes:
        for ri in recipe.ingredients:
            pid, _, _ = _resolve_effective_link(ri)
            if pid is not None:
                ids.add(pid)
            for swap in getattr(ri, "swaps", None) or ():
                ids.add(cast(UUID, swap.product_master_id))
    return ids


async def get_recipe_availability(
    db: AsyncSession,
    recipe_id: UUID,
    *,
    servings: Decimal | None = None,
    now: datetime | None = None,
) -> RecipeAvailabilityResponse:
    """Compute stock availability for a single recipe. Raises ``RecipeNotFoundError`` if missing."""
    result = await db.execute(
        select(Recipe)
        .options(*_availability_load_options())
        .where(Recipe.id == recipe_id)
    )
    recipe = result.scalars().first()
    if recipe is None:
        raise RecipeNotFoundError(f"Recipe '{recipe_id}' not found")

    product_ids = _collect_product_ids([recipe])
    active_items = await _load_active_items_by_product(db, product_ids)
    today = (now or datetime.now(UTC)).astimezone(TZ).date()
    return evaluate_recipe_availability(
        recipe,
        active_items,
        servings=servings,
        today=today,
    )


async def list_cookable_recipes(
    db: AsyncSession,
    *,
    servings: Decimal | None = None,
    strategy: CookableStrategy = "all",
    now: datetime | None = None,
) -> list[RecipeAvailabilityResponse]:
    """Evaluate and rank all recipes using a fixed number of queries (no N+1)."""
    result = await db.execute(select(Recipe).options(*_availability_load_options()))
    recipes = list(result.scalars().all())
    if not recipes:
        return []

    product_ids = _collect_product_ids(recipes)
    active_items = await _load_active_items_by_product(db, product_ids)
    return rank_recipes_availability(
        recipes,
        active_items,
        servings=servings,
        strategy=strategy,
        now=now,
    )
