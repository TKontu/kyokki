"""Recipe cooking service: FEFO deduction, cooking_session persistence, and single-batch undo (RC4).

Cooking is consumption: every deduction goes through ``crud.inventory_item.apply_consumption``
inside one transaction sharing a single ``batch_id``, so item status, the opened clock,
consumption_log ``previous`` snapshots, general undo, and min-stock checks all apply unchanged.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.crud.inventory_item import INACTIVE_STATUSES, apply_consumption
from app.domain.item_status import ItemEvent, next_status, opens_the_pack
from app.domain.units import quantise
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.recipe import CookingSession, Recipe
from app.schemas.recipe import (
    CookShortageReason,
    RecipeCookDeduction,
    RecipeCookRequest,
    RecipeCookResponse,
    RecipeCookShortage,
    RecipeCookSwapIn,
)
from app.services import idempotency
from app.services.idempotency import IdempotencyClaim
from app.services.recipe_availability import (
    _availability_load_options,
    _convert_amount,
    _quantise,
    _resolve_effective_link,
    effective_expiry_date,
)
from app.services.recipes import (
    ProductNotFoundError,
    RecipeError,
    RecipeIngredientNotFoundError,
    RecipeNotFoundError,
    _scale_amount,
)

logger = get_logger(__name__)


class RecipeShortageError(RecipeError):
    """Required ingredients are short and ``allow_partial`` was not set."""

    def __init__(self, shortages: Sequence[RecipeCookShortage]) -> None:
        self.shortages = list(shortages)
        names = ", ".join(s.ingredient_name for s in self.shortages)
        super().__init__(f"Cannot cook recipe due to shortages: {names}")


@dataclass(frozen=True)
class CookPlan:
    """Pure FEFO cook plan computed from a recipe and its candidate active items."""

    servings: Decimal
    deductions: list[RecipeCookDeduction]
    shortages: list[RecipeCookShortage]
    item_totals: dict[UUID, Decimal]

    @property
    def blocking_shortages(self) -> list[RecipeCookShortage]:
        return [s for s in self.shortages if not s.optional]


@dataclass(frozen=True)
class TouchedInventoryItem:
    """Post-commit broadcast payload for one inventory item modified by a cook."""

    item_id: UUID
    current_quantity: Decimal
    status: str
    product_name: str


@dataclass(frozen=True)
class RecipeCookResult:
    """Service result for ``cook_recipe`` including post-commit broadcast metadata."""

    response: RecipeCookResponse
    touched_items: list[TouchedInventoryItem] = field(default_factory=list)
    touched_product_ids: list[UUID] = field(default_factory=list)


def _fefo_sort_key(item: Any, product: Any | None) -> tuple[Any, ...]:
    """FEFO order: effective expiry ascending (nulls last), then purchase_date, created_at, id."""
    eff = effective_expiry_date(item, product) if item.expiry_date is not None else None
    pdate = getattr(item, "purchase_date", None)
    return (
        eff is None,
        eff or date.max,
        pdate is None,
        pdate or date.max,
        item.created_at,
        item.id,
    )


def plan_recipe_cook(
    recipe: Any,
    active_items_by_product: Mapping[UUID, Sequence[Any]],
    request: RecipeCookRequest,
    *,
    swap_products: Mapping[UUID, Any],
) -> CookPlan:
    """Plan FEFO deductions and shortages without mutating any ORM objects."""
    base_servings = Decimal(str(recipe.servings))
    if request.servings is not None:
        cooked_servings = _quantise(Decimal(str(request.servings)))
        scale_factor: Decimal | None = Decimal(str(request.servings)) / base_servings
    else:
        cooked_servings = base_servings
        scale_factor = None

    swaps_by_ing: dict[UUID, RecipeCookSwapIn] = {
        s.recipe_ingredient_id: s for s in request.swaps
    }

    # Pre-sort items per product in FEFO order and track remaining mutable state in memory.
    sorted_items: dict[UUID, list[Any]] = {}
    remaining_qty: dict[UUID, Decimal] = {}
    current_status: dict[UUID, str] = {}
    current_opened: dict[UUID, bool] = {}

    for pid, items in active_items_by_product.items():
        positive = [it for it in items if Decimal(str(it.current_quantity)) > 0]
        positive.sort(
            key=lambda it: _fefo_sort_key(it, getattr(it, "product_master", None))
        )
        sorted_items[pid] = positive
        for it in positive:
            remaining_qty[it.id] = Decimal(str(it.current_quantity))
            current_status[it.id] = str(it.status)
            current_opened[it.id] = it.opened_date is not None

    deductions: list[RecipeCookDeduction] = []
    shortages: list[RecipeCookShortage] = []
    item_totals: dict[UUID, Decimal] = defaultdict(Decimal)

    for ri in recipe.ingredients:
        swap = swaps_by_ing.get(ri.id)
        if swap is not None:
            product_id: UUID | None = swap.product_id
            product: Any | None = swap_products.get(swap.product_id)
            swapped = True
        else:
            product_id, product, _ = _resolve_effective_link(ri)
            swapped = False

        product_name = str(product.canonical_name) if product is not None else None
        unit = str(ri.unit) if ri.unit is not None else None
        required_amount = _scale_amount(ri.amount, scale_factor)
        if swap is not None and required_amount is not None:
            required_amount = _quantise(required_amount * Decimal(str(swap.ratio)))

        if product_id is None:
            shortages.append(
                RecipeCookShortage(
                    recipe_ingredient_id=ri.id,
                    ingredient_name=str(ri.name),
                    optional=bool(ri.optional),
                    reason="unlinked",
                    required_amount=required_amount,
                    available_amount=None,
                    shortage_amount=required_amount,
                    unit=unit,
                    product_id=None,
                    product_name=None,
                )
            )
            continue

        avg_piece_grams = (
            Decimal(str(product.avg_piece_grams))
            if product is not None and product.avg_piece_grams is not None
            else None
        )
        candidates = sorted_items.get(product_id, [])

        # Unquantified ingredient (e.g. "Salt, to taste"): require presence, deduct nothing.
        if required_amount is None:
            has_usable = False
            had_incompatible = False
            for item in candidates:
                rem = remaining_qty[item.id]
                if rem <= 0:
                    continue
                if unit is None:
                    has_usable = True
                    break
                converted = _convert_amount(
                    rem, str(item.unit), unit, avg_piece_grams=avg_piece_grams
                )
                if converted is None:
                    had_incompatible = True
                elif converted > 0:
                    has_usable = True
                    break
            if not has_usable:
                reason: CookShortageReason = (
                    "unit_mismatch" if had_incompatible else "missing"
                )
                shortages.append(
                    RecipeCookShortage(
                        recipe_ingredient_id=ri.id,
                        ingredient_name=str(ri.name),
                        optional=bool(ri.optional),
                        reason=reason,
                        required_amount=None,
                        available_amount=Decimal("0.00") if unit is not None else None,
                        shortage_amount=None,
                        unit=unit,
                        product_id=product_id,
                        product_name=product_name,
                    )
                )
            continue

        assert unit is not None
        still_needed = required_amount
        had_incompatible = False

        for item in candidates:
            if still_needed <= 0:
                break
            rem_item = remaining_qty[item.id]
            if rem_item <= 0:
                continue

            avail_in_req = _convert_amount(
                rem_item, str(item.unit), unit, avg_piece_grams=avg_piece_grams
            )
            if avail_in_req is None:
                had_incompatible = True
                continue
            if avail_in_req <= 0:
                continue

            if avail_in_req <= still_needed:
                take_item = rem_item
                covered_req = avail_in_req
            else:
                converted_back = _convert_amount(
                    still_needed, unit, str(item.unit), avg_piece_grams=avg_piece_grams
                )
                if converted_back is None:
                    had_incompatible = True
                    continue
                take_item = min(_quantise(converted_back), rem_item)
                if take_item <= 0:
                    continue
                covered_req = still_needed

            new_rem = quantise(rem_item - take_item)
            new_status = next_status(
                current=current_status[item.id],
                event=ItemEvent.CONSUME,
                initial=Decimal(str(item.initial_quantity)),
                remaining=new_rem,
                opened=current_opened[item.id],
            )
            if opens_the_pack(current_status[item.id], new_status):
                current_opened[item.id] = True
            remaining_qty[item.id] = new_rem
            current_status[item.id] = str(new_status)

            item_totals[item.id] = quantise(item_totals[item.id] + take_item)
            deductions.append(
                RecipeCookDeduction(
                    recipe_ingredient_id=ri.id,
                    ingredient_name=str(ri.name),
                    inventory_item_id=item.id,
                    product_id=product_id,
                    product_name=product_name or "",
                    amount=take_item,
                    unit=str(item.unit),
                    remaining=new_rem,
                    status=str(new_status),
                    swapped=swapped,
                )
            )
            still_needed = _quantise(max(Decimal("0"), still_needed - covered_req))

        if still_needed > 0:
            available_amount = _quantise(
                max(Decimal("0"), required_amount - still_needed)
            )
            if available_amount > 0:
                shortage_reason: CookShortageReason = "partial"
            elif had_incompatible:
                shortage_reason = "unit_mismatch"
            else:
                shortage_reason = "missing"
            shortages.append(
                RecipeCookShortage(
                    recipe_ingredient_id=ri.id,
                    ingredient_name=str(ri.name),
                    optional=bool(ri.optional),
                    reason=shortage_reason,
                    required_amount=required_amount,
                    available_amount=available_amount,
                    shortage_amount=still_needed,
                    unit=unit,
                    product_id=product_id,
                    product_name=product_name,
                )
            )

    return CookPlan(
        servings=cooked_servings,
        deductions=deductions,
        shortages=shortages,
        item_totals=dict(item_totals),
    )


async def _load_active_items_for_cook(
    db: AsyncSession,
    product_ids: set[UUID],
    *,
    for_update: bool,
) -> tuple[dict[UUID, list[InventoryItem]], dict[UUID, InventoryItem]]:
    """Bulk-load active inventory items for all referenced products (row-locked on real cook)."""
    if not product_ids:
        return {}, {}
    query = (
        select(InventoryItem)
        .options(selectinload(InventoryItem.product_master))
        .where(
            InventoryItem.product_master_id.in_(product_ids),
            InventoryItem.status.notin_(INACTIVE_STATUSES),
            InventoryItem.current_quantity > 0,
        )
        .order_by(InventoryItem.id)
    )
    if for_update:
        query = query.with_for_update(of=InventoryItem).execution_options(
            populate_existing=True
        )
    items = list((await db.execute(query)).scalars().all())
    by_product: dict[UUID, list[InventoryItem]] = defaultdict(list)
    by_id: dict[UUID, InventoryItem] = {}
    for item in items:
        by_product[cast(UUID, item.product_master_id)].append(item)
        by_id[cast(UUID, item.id)] = item
    return by_product, by_id


async def cook_recipe(
    db: AsyncSession,
    recipe_id: UUID,
    request: RecipeCookRequest,
    *,
    claim: IdempotencyClaim | None = None,
) -> RecipeCookResult:
    """Dry-run or execute a recipe cook in a single database transaction.

    Raises:
        RecipeNotFoundError: Unknown ``recipe_id``.
        RecipeIngredientNotFoundError: A swap targets an ingredient not on this recipe.
        ProductNotFoundError: A swap targets an unknown ``product_id``.
        RecipeShortageError: Required ingredients are short and ``allow_partial`` is False.
    """
    try:
        result = await db.execute(
            select(Recipe)
            .options(*_availability_load_options())
            .where(Recipe.id == recipe_id)
        )
        recipe = result.scalars().first()
        if recipe is None:
            raise RecipeNotFoundError(f"Recipe '{recipe_id}' not found")

        ingredient_ids = {ri.id for ri in recipe.ingredients}
        for swap in request.swaps:
            if swap.recipe_ingredient_id not in ingredient_ids:
                raise RecipeIngredientNotFoundError(
                    f"Ingredient '{swap.recipe_ingredient_id}' not found on recipe '{recipe_id}'"
                )

        swap_product_ids = {swap.product_id for swap in request.swaps}
        swap_products: dict[UUID, ProductMaster] = {}
        if swap_product_ids:
            prod_rows = (
                (
                    await db.execute(
                        select(ProductMaster).where(
                            ProductMaster.id.in_(swap_product_ids)
                        )
                    )
                )
                .scalars()
                .all()
            )
            swap_products = {cast(UUID, p.id): p for p in prod_rows}
            missing_pids = swap_product_ids - set(swap_products)
            if missing_pids:
                missing_id = next(iter(missing_pids))
                raise ProductNotFoundError(f"Product '{missing_id}' not found")

        swaps_by_ing = {s.recipe_ingredient_id: s for s in request.swaps}
        needed_product_ids: set[UUID] = set()
        for ri in recipe.ingredients:
            if ri.id in swaps_by_ing:
                needed_product_ids.add(swaps_by_ing[ri.id].product_id)
            else:
                pid, _, _ = _resolve_effective_link(ri)
                if pid is not None:
                    needed_product_ids.add(pid)

        by_product, by_id = await _load_active_items_for_cook(
            db, needed_product_ids, for_update=not request.dry_run
        )

        plan = plan_recipe_cook(
            recipe,
            by_product,
            request,
            swap_products=swap_products,
        )

        if request.dry_run:
            response = RecipeCookResponse(
                session_id=None,
                recipe_id=recipe.id,
                recipe_name=str(recipe.name),
                servings=plan.servings,
                dry_run=True,
                batch_id=None,
                deductions=plan.deductions,
                shortages=plan.shortages,
                swaps=list(request.swaps),
                cooked_at=None,
            )
            return RecipeCookResult(response=response)

        if plan.blocking_shortages and not request.allow_partial:
            raise RecipeShortageError(plan.blocking_shortages)

        batch_id = uuid4() if plan.item_totals else None
        touched_items: list[TouchedInventoryItem] = []
        touched_product_ids: list[UUID] = []
        seen_products: set[UUID] = set()

        for item_id, total_amount in plan.item_totals.items():
            item = by_id[item_id]
            apply_consumption(db, item, total_amount, batch_id=batch_id)
            row: Any = item
            touched_items.append(
                TouchedInventoryItem(
                    item_id=item_id,
                    current_quantity=Decimal(str(row.current_quantity)),
                    status=str(row.status),
                    product_name=str(row.product_master.canonical_name),
                )
            )
            pid = cast(UUID, row.product_master_id)
            if pid not in seen_products:
                seen_products.add(pid)
                touched_product_ids.append(pid)

        cooked_at = datetime.now(UTC)
        session_row = CookingSession(
            recipe_id=recipe.id,
            servings=plan.servings,
            batch_id=batch_id,
            deductions=[d.model_dump(mode="json") for d in plan.deductions],
            swaps=[s.model_dump(mode="json") for s in request.swaps],
            cooked_at=cooked_at,
        )
        db.add(session_row)
        await db.flush()

        response = RecipeCookResponse(
            session_id=session_row.id,
            recipe_id=recipe.id,
            recipe_name=str(recipe.name),
            servings=plan.servings,
            dry_run=False,
            batch_id=batch_id,
            deductions=plan.deductions,
            shortages=plan.shortages,
            swaps=list(request.swaps),
            cooked_at=cooked_at,
        )
        if claim is not None:
            await idempotency.remember(db, claim, 200, response.model_dump(mode="json"))
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    logger.info(
        "Recipe cooked",
        extra={
            "recipe_id": str(recipe_id),
            "session_id": str(response.session_id),
            "batch_id": str(response.batch_id) if response.batch_id else None,
            "deductions": len(response.deductions),
            "shortages": len(response.shortages),
        },
    )
    return RecipeCookResult(
        response=response,
        touched_items=touched_items,
        touched_product_ids=touched_product_ids,
    )
