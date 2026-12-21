"""A shopping list from what the kitchen is short of (AG6, CL6, RC5), and the open list as text.

Three source kinds. ``low_stock``: every product with a ``min_stock_quantity`` whose active
stock is below it needs ``reorder_quantity``, or the shortfall when that is not set.
``runout`` (CL6): every product the run-out forecast (``services.runout``) says runs out
within ``RUNOUT_WITHIN_DAYS``, or that ran out after regular use, needs
``reorder_quantity``, or a week at its daily rate rounded up to whole units.
``{"recipe": {"id": "<uuid>", "servings"?: <number>}}`` (RC5, several allowed): computes
net ingredient shortages across all requested recipes minus active stock on hand, taking
``max(restock_need, recipe_shortage)`` when a product is also picked by ``low_stock`` or
``runout``, and adding unlinked ingredients as deduplicated free-text rows.

Needs merge into the open list: an open item for the product is raised to the need rather
than joined by a second one. Everything is written in one commit, together with the
remembered ``Idempotency-Key`` response; a dry run writes nothing. A real run holds a
transaction-scoped advisory lock from before it reads the open list until that commit, so
two at once serialise and the second merges into the first's items.

Also the single-item writes (create, purchase) with their ``Idempotency-Key`` response
stored straight after, and the open list as text.
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.crud.shopping_list_item import shopping_list_item as crud_shopping
from app.domain.units import canonical_factor, quantise
from app.models.product_master import ProductMaster
from app.models.recipe import Recipe
from app.models.shopping_list_item import ShoppingListItem
from app.schemas.runout import RunoutProduct
from app.schemas.shopping_list_item import (
    GENERATE_SOURCES,
    ShoppingGenerateLine,
    ShoppingGenerateResponse,
    ShoppingListItemCreate,
    ShoppingListItemResponse,
    ShoppingPriority,
    ShoppingSource,
)
from app.schemas.stock import StockRow
from app.services import idempotency
from app.services.idempotency import IdempotencyClaim
from app.services.recipes import _scale_amount
from app.services.stock import stock_summary

logger = get_logger(__name__)

LOW_STOCK = "low_stock"
RUNOUT = "runout"
#: The named sources `generate` understands, as the request schema publishes them.
#: Structured recipe sources ``{"recipe": {"id": uuid, "servings"?: number}}`` are also
#: accepted; ``meal_plan`` remains post-MVP backlog.
SOURCES = GENERATE_SOURCES

#: ``runout`` picks a product forecast to run out within this many days of today, and
#: buys this many days of it at its daily rate when it has no ``reorder_quantity``.
RUNOUT_WITHIN_DAYS = 7

#: The one advisory lock every real `generate` takes, whatever its sources.
GENERATE_LOCK = "kyokki:shopping-generate"

ExportFormat = Literal["text", "markdown"]
EXPORT_FORMATS: tuple[ExportFormat, ...] = ("text", "markdown")

GenerateResult = ShoppingGenerateResponse


class InvalidGenerate(ValueError):
    """``sources`` is not a non-empty list of known source names or recipe objects."""


class RecipeSourceNotFound(LookupError):
    """One or more requested recipe IDs do not exist."""


@dataclass(frozen=True)
class RecipeSourceSpec:
    """One validated ``{"recipe": {"id": ..., "servings": ...}}`` source entry."""

    recipe_id: UUID
    servings: Decimal | None = None


@dataclass
class _LinkedNeed:
    product: Any
    target_unit: str | None = None
    total_required: Decimal = Decimal("0")
    unquantified: bool = False
    recipe_names: list[str] = field(default_factory=list)
    incompatible_reason: str | None = None


@dataclass
class _UnlinkedNeed:
    name: str
    quantity: Decimal
    unit: str
    recipe_names: list[str] = field(default_factory=list)


class _Incompatible(Exception):
    """Two units measure different things (g against pcs), or one is unknown."""


def _factor(from_unit: str, to_unit: str) -> Decimal:
    """What one ``from_unit`` is in ``to_unit``, when both measure the same thing.

    Raises:
        _Incompatible: Different canonical units, or an unknown unit.
    """
    try:
        from_factor, from_canonical = canonical_factor(from_unit)
        to_factor, to_canonical = canonical_factor(to_unit)
    except ValueError as exc:
        raise _Incompatible(str(exc)) from exc
    if from_canonical != to_canonical:
        raise _Incompatible(f"{from_unit} is not {to_unit}")
    return from_factor / to_factor


def _amount(value: Decimal) -> Decimal:
    """At the precision the columns store, without trailing zeros (``6``, not ``6.00``)."""
    return quantise(value).normalize() + Decimal(0)


def _parse_recipe_source(entry: dict[str, Any], known: str) -> RecipeSourceSpec:
    """Validate one ``{"recipe": {"id": "<uuid>", "servings"?: <positive number>}}`` entry."""
    hint = (
        f"sources must be names ({known}) or "
        "{'recipe': {'id': '<uuid>', 'servings'?: <positive number>}}"
    )
    if set(entry.keys()) != {"recipe"}:
        raise InvalidGenerate(hint)
    spec = entry["recipe"]
    if not isinstance(spec, dict):
        raise InvalidGenerate(hint)
    if "id" not in spec or not set(spec.keys()).issubset({"id", "servings"}):
        raise InvalidGenerate(hint)
    raw_id = spec["id"]
    if not isinstance(raw_id, str):
        raise InvalidGenerate(f"recipe.id must be a UUID string; {hint}")
    try:
        recipe_id = UUID(raw_id)
    except ValueError as exc:
        raise InvalidGenerate(f"recipe.id must be a valid UUID; {hint}") from exc

    servings: Decimal | None = None
    raw_servings = spec.get("servings")
    if raw_servings is not None:
        if (
            isinstance(raw_servings, bool)
            or not isinstance(raw_servings, int | float)
            or not math.isfinite(raw_servings)
            or raw_servings <= 0
        ):
            raise InvalidGenerate(f"recipe.servings must be a positive number; {hint}")
        servings = Decimal(str(raw_servings))

    return RecipeSourceSpec(recipe_id=recipe_id, servings=servings)


def _check_sources(sources: object) -> tuple[list[str], list[RecipeSourceSpec]]:
    """Parse ``sources`` into ``(named_sources, recipe_specs)``.

    Takes any JSON value, so a bare string, invalid dict or unknown name is refused here
    with the stable 400 ``invalid`` error rather than by request validation.

    Raises:
        InvalidGenerate: Not a non-empty list of known source names and/or valid recipe objects.
    """
    known = ", ".join(SOURCES)
    if not isinstance(sources, list) or not sources:
        raise InvalidGenerate(
            f"sources must be a list naming at least one of: {known}, or a recipe object"
        )
    names: list[str] = []
    recipes: list[RecipeSourceSpec] = []
    unknown: set[str] = set()
    for entry in sources:
        if isinstance(entry, str):
            if entry not in SOURCES:
                unknown.add(entry)
            else:
                names.append(entry)
        elif isinstance(entry, dict):
            recipes.append(_parse_recipe_source(entry, known))
        else:
            raise InvalidGenerate(f"sources must be names ({known}) or recipe objects")
    if unknown:
        raise InvalidGenerate(
            f"Unknown source {', '.join(sorted(unknown))}; the sources are {known}"
        )
    return names, recipes


async def _restock_products(db: AsyncSession) -> list[Any]:
    # Any: the models declare untyped `Column`s, which mypy reads as Column[...], not values.
    rows = await db.execute(
        select(ProductMaster)
        .where(ProductMaster.min_stock_quantity.is_not(None))
        .order_by(ProductMaster.canonical_name)
    )
    return list(rows.scalars().all())


def _on_hand(product: Any, rows: list[StockRow]) -> Decimal:
    """Active stock in the product's unit.

    Raises:
        _Incompatible: Some of it is in a unit that cannot be counted in the product's.
    """
    unit = str(product.default_unit)
    total = Decimal(0)
    for row in rows:
        try:
            total += Decimal(row.total) * _factor(row.unit, unit)
        except _Incompatible as exc:
            raise _Incompatible(
                f"stock in {row.unit} cannot be counted against min_stock in {unit}"
            ) from exc
    return total


def _open_item_for(items: list[Any], unit: str) -> tuple[Any, Decimal] | None:
    """The first open item whose unit the need can be written in, with that factor."""
    for item in items:
        try:
            return item, _factor(unit, str(item.unit))
        except _Incompatible:
            continue
    return None


async def _low_stock(
    db: AsyncSession, response: ShoppingGenerateResponse, *, dry_run: bool
) -> None:
    by_product: dict[UUID, list[StockRow]] = defaultdict(list)
    for row in await stock_summary(db):
        by_product[row.product_id].append(row)

    for product in await _restock_products(db):
        unit = str(product.default_unit)
        min_stock = Decimal(product.min_stock_quantity)
        line: dict[str, Any] = {
            "product_id": product.id,
            "name": product.canonical_name,
            "product_display_names": product.display_names,
            "unit": unit,
            "min_stock": _amount(min_stock),
        }
        try:
            on_hand = _on_hand(product, by_product.get(product.id, []))
        except _Incompatible as exc:
            response.skipped.append(ShoppingGenerateLine(**line, reason=str(exc)))
            continue
        if on_hand >= min_stock:
            continue

        reorder = product.reorder_quantity
        need = _amount(Decimal(reorder) if reorder is not None else min_stock - on_hand)
        line.update(need=need, on_hand=_amount(on_hand))
        if need <= 0:
            continue
        await _merge(db, response, product, line, need, dry_run=dry_run)


async def _merge(
    db: AsyncSession,
    response: ShoppingGenerateResponse,
    product: Any,
    line: dict[str, Any],
    need: Decimal,
    *,
    dry_run: bool,
    unit: str | None = None,
    source: ShoppingSource = ShoppingSource.AUTO_RESTOCK,
) -> None:
    """Merge ``need`` (in ``unit``, defaulting to the product's unit) into the open list.

    An open item of the product is raised to the need (``updated``) or left alone when it
    already holds it (``unchanged``); without one a new item is added. An open item in a
    unit that cannot hold the need is left as it is and the product ``skipped``.
    """
    target_unit = unit if unit is not None else str(product.default_unit)
    open_items: list[Any] = await crud_shopping.get_by_product(
        db, product_master_id=product.id
    )
    existing = _open_item_for(open_items, target_unit)
    if existing is None and open_items:
        # This reason replaces a runout/recipe line's own: the item is why nothing happened.
        response.skipped.append(
            ShoppingGenerateLine(
                **{
                    **line,
                    "item_id": open_items[0].id,
                    "reason": (
                        f"the open list item is in {open_items[0].unit}, "
                        f"which cannot hold a need in {target_unit}"
                    ),
                }
            )
        )
        return

    if existing is None:
        item_id = None
        if not dry_run:
            item: Any = await crud_shopping.stage(
                db,
                obj_in=ShoppingListItemCreate(
                    product_master_id=product.id,
                    name=str(product.canonical_name),
                    quantity=need,
                    unit=target_unit,
                    priority=ShoppingPriority.NORMAL,
                    source=source,
                ),
            )
            item_id = item.id
        response.added.append(ShoppingGenerateLine(**line, item_id=item_id))
        return

    item, factor = existing
    wanted = quantise(need * factor)
    if Decimal(item.quantity) >= wanted:
        response.unchanged.append(ShoppingGenerateLine(**line, item_id=item.id))
        return
    if not dry_run:
        item.quantity = wanted
    response.updated.append(ShoppingGenerateLine(**line, item_id=item.id))


def _week_at(rate: Decimal) -> Decimal:
    """``RUNOUT_WITHIN_DAYS`` of use at ``rate``, rounded up to whole units (whole pieces
    for a count unit), at least one."""
    days = (rate * RUNOUT_WITHIN_DAYS).to_integral_value(rounding=ROUND_CEILING)
    return max(Decimal(1), days)


def _picked(response: ShoppingGenerateResponse) -> set[UUID]:
    lines = response.added + response.updated + response.unchanged + response.skipped
    return {line.product_id for line in lines if line.product_id is not None}


async def _runout(
    db: AsyncSession, response: ShoppingGenerateResponse, *, dry_run: bool
) -> None:
    """Products the forecast says run out within ``RUNOUT_WITHIN_DAYS``, or that ran out
    after regular use (``out`` with a daily rate; ``out`` without one, and
    ``insufficient_history``, are left alone)."""
    # Imported here: services.runout imports this module's unit helpers at its top.
    from app.services import runout

    # Low stock wins: a product it already filed a line for (added, raised, unchanged or
    # skipped) is not looked at again, so one run never gives a product two lines.
    already = _picked(response)
    now = datetime.now(UTC)
    today = now.astimezone(runout.TZ).date()
    forecasts: list[tuple[RunoutProduct, Decimal]] = [
        (f, Decimal(f.daily_rate))
        for f in await runout.forecast(db, now=now, include_out=True)
        if f.product_id not in already
        and f.daily_rate is not None
        and f.daily_rate > 0
        and f.days_left is not None
        and f.days_left <= RUNOUT_WITHIN_DAYS
    ]
    if not forecasts:
        return
    rows = await db.execute(
        select(ProductMaster).where(
            ProductMaster.id.in_([f.product_id for f, _ in forecasts])
        )
    )
    products: dict[UUID, Any] = {}
    found: Any
    for found in rows.scalars().all():
        products[found.id] = found

    for f, rate in forecasts:
        product = products[f.product_id]
        unit = str(product.default_unit)
        out = f.status == "out"
        # Already out: no runs_out_on from the forecast (days_left is 0), so today.
        runs_out_on = f.runs_out_on or today
        min_stock = product.min_stock_quantity
        line: dict[str, Any] = {
            "product_id": product.id,
            "name": product.canonical_name,
            "product_display_names": product.display_names,
            "unit": unit,
            "on_hand": _amount(Decimal(f.active_stock)),
            # 0 for a product with no minimum: the line schema requires one.
            "min_stock": _amount(Decimal(min_stock if min_stock is not None else 0)),
            "runs_out_on": runs_out_on,
        }
        try:
            _factor(unit, unit)
        except _Incompatible:
            response.skipped.append(
                ShoppingGenerateLine(
                    **line, reason=f"{unit} is not a unit a need can be written in"
                )
            )
            continue

        reorder = product.reorder_quantity
        need = _amount(Decimal(reorder) if reorder is not None else _week_at(rate))
        if need <= 0:
            continue
        line["need"] = need
        line["reason"] = (
            f"ran out after using {_amount(rate)} {unit} a day"
            if out
            else (
                f"runs out around {runs_out_on.isoformat()} at "
                f"{_amount(rate)} {unit} a day"
            )
        )
        await _merge(db, response, product, line, need, dry_run=dry_run)


def _recipe_note(recipe_names: Sequence[str]) -> str:
    unique = list(dict.fromkeys(recipe_names))
    if len(unique) == 1:
        return f"for recipe: {unique[0]}"
    return f"for recipes: {', '.join(unique)}"


def _append_recipe_note(existing: str | None, note: str) -> str:
    return f"{existing}; {note}" if existing else note


async def _load_recipes(
    db: AsyncSession, recipe_specs: Sequence[RecipeSourceSpec]
) -> dict[UUID, Recipe]:
    """Bulk-load all requested recipes with their ingredients and linked products."""
    # Imported here: services.recipe_availability imports this module's unit helpers at its top.
    from app.services.recipe_availability import _availability_load_options

    unique_ids = list(dict.fromkeys(spec.recipe_id for spec in recipe_specs))
    result = await db.execute(
        select(Recipe)
        .options(*_availability_load_options())
        .where(Recipe.id.in_(unique_ids))
    )
    by_id: dict[UUID, Recipe] = {r.id: r for r in result.scalars().all()}
    missing = [str(rid) for rid in unique_ids if rid not in by_id]
    if missing:
        raise RecipeSourceNotFound(f"Recipe not found: {', '.join(missing)}")
    return by_id


def _find_existing_product_line(
    response: ShoppingGenerateResponse, product_id: UUID
) -> tuple[str, ShoppingGenerateLine] | None:
    for bucket_name, bucket in (
        ("added", response.added),
        ("updated", response.updated),
        ("unchanged", response.unchanged),
        ("skipped", response.skipped),
    ):
        for line in bucket:
            if line.product_id == product_id:
                return bucket_name, line
    return None


async def _merge_into_existing_line(
    db: AsyncSession,
    response: ShoppingGenerateResponse,
    bucket_name: str,
    existing_line: ShoppingGenerateLine,
    shortage: Decimal,
    target_unit: str,
    note: str,
    *,
    avg_piece_grams: Decimal | None,
    dry_run: bool,
) -> None:
    """Combine a recipe shortage into a line already filed by ``low_stock`` or ``runout``.

    Takes ``max(restock_need, recipe_shortage)`` so one product never gets two lines and
    the open list quantity is always at least the larger of the two needs.
    """
    from app.services.recipe_availability import _convert_amount

    if bucket_name == "skipped":
        return

    existing_line.reason = _append_recipe_note(existing_line.reason, note)
    converted = _convert_amount(
        shortage, target_unit, existing_line.unit, avg_piece_grams=avg_piece_grams
    )
    if converted is None or existing_line.need is None:
        return

    shortage_in_line_unit = _amount(converted)
    combined = max(Decimal(existing_line.need), shortage_in_line_unit)
    if combined <= Decimal(existing_line.need):
        return

    existing_line.need = combined
    if bucket_name == "added":
        if not dry_run and existing_line.item_id is not None:
            item: Any = await crud_shopping.get(db, id=existing_line.item_id)
            if item is not None:
                item.quantity = quantise(combined)
        return

    if existing_line.item_id is None:
        return
    item = await crud_shopping.get(db, id=existing_line.item_id)
    if item is None:
        return
    try:
        factor = _factor(existing_line.unit, str(item.unit))
    except _Incompatible:
        return
    wanted = quantise(combined * factor)
    if Decimal(item.quantity) < wanted:
        if not dry_run:
            item.quantity = wanted
        if bucket_name == "unchanged":
            response.unchanged.remove(existing_line)
            response.updated.append(existing_line)


async def _merge_free_text(
    db: AsyncSession,
    response: ShoppingGenerateResponse,
    open_free_text: list[Any],
    *,
    name: str,
    need: Decimal,
    unit: str,
    reason: str,
    dry_run: bool,
) -> None:
    """Merge an unlinked recipe ingredient into open free-text shopping list rows."""
    key = name.strip().casefold()
    matching = [
        item for item in open_free_text if str(item.name).strip().casefold() == key
    ]
    existing = _open_item_for(matching, unit)
    line: dict[str, Any] = {
        "product_id": None,
        "name": name,
        "product_display_names": {},
        "need": need,
        "unit": unit,
        "on_hand": None,
        "min_stock": Decimal("0"),
        "reason": reason,
    }
    if existing is None and matching:
        response.skipped.append(
            ShoppingGenerateLine(
                **{
                    **line,
                    "item_id": matching[0].id,
                    "reason": (
                        f"the open list item is in {matching[0].unit}, "
                        f"which cannot hold a need in {unit}"
                    ),
                }
            )
        )
        return

    if existing is None:
        item_id = None
        if not dry_run:
            item: Any = await crud_shopping.stage(
                db,
                obj_in=ShoppingListItemCreate(
                    product_master_id=None,
                    name=name,
                    quantity=need,
                    unit=unit,
                    priority=ShoppingPriority.NORMAL,
                    source=ShoppingSource.RECIPE,
                ),
            )
            open_free_text.append(item)
            item_id = item.id
        response.added.append(ShoppingGenerateLine(**line, item_id=item_id))
        return

    item, factor = existing
    wanted = quantise(need * factor)
    if Decimal(item.quantity) >= wanted:
        response.unchanged.append(ShoppingGenerateLine(**line, item_id=item.id))
        return
    if not dry_run:
        item.quantity = wanted
    response.updated.append(ShoppingGenerateLine(**line, item_id=item.id))


async def _recipes(
    db: AsyncSession,
    response: ShoppingGenerateResponse,
    recipe_specs: Sequence[RecipeSourceSpec],
    recipes_by_id: dict[UUID, Recipe],
    *,
    dry_run: bool,
) -> None:
    """Compute net shortages across all requested recipes and merge into the open list."""
    # Imported here: services.recipe_availability imports this module's unit helpers at its top.
    from app.services.recipe_availability import (
        _convert_amount,
        _load_active_items_by_product,
        _resolve_effective_link,
    )

    linked_needs: dict[UUID, _LinkedNeed] = {}
    unlinked_buckets: dict[str, list[_UnlinkedNeed]] = {}

    for spec in recipe_specs:
        recipe = recipes_by_id[spec.recipe_id]
        base_servings = Decimal(str(recipe.servings))
        factor: Decimal | None = (
            spec.servings / base_servings if spec.servings is not None else None
        )
        recipe_name = str(recipe.name)

        for ri in recipe.ingredients:
            if ri.optional:
                continue
            required_amount = _scale_amount(ri.amount, factor)
            ing_unit = str(ri.unit) if ri.unit is not None else None
            product_id, product, _ = _resolve_effective_link(ri)

            if product_id is not None and product is not None:
                entry = linked_needs.get(product_id)
                if entry is None:
                    entry = _LinkedNeed(product=product)
                    linked_needs[product_id] = entry
                entry.recipe_names.append(recipe_name)
                if entry.incompatible_reason is not None:
                    continue

                prod_unit = str(product.default_unit)
                avg_piece_grams = (
                    Decimal(str(product.avg_piece_grams))
                    if product.avg_piece_grams is not None
                    else None
                )
                if required_amount is None:
                    entry.unquantified = True
                    if entry.target_unit is None:
                        entry.target_unit = prod_unit
                    continue

                source_unit = ing_unit if ing_unit is not None else prod_unit
                if entry.target_unit is None:
                    converted_to_prod = _convert_amount(
                        required_amount,
                        source_unit,
                        prod_unit,
                        avg_piece_grams=avg_piece_grams,
                    )
                    if converted_to_prod is not None:
                        entry.target_unit = prod_unit
                        entry.total_required += converted_to_prod
                    else:
                        try:
                            c_factor, c_unit = canonical_factor(source_unit)
                        except ValueError:
                            entry.incompatible_reason = (
                                f"{source_unit} is not a unit a need can be written in"
                            )
                            continue
                        entry.target_unit = c_unit
                        entry.total_required += required_amount * c_factor
                else:
                    converted = _convert_amount(
                        required_amount,
                        source_unit,
                        entry.target_unit,
                        avg_piece_grams=avg_piece_grams,
                    )
                    if converted is not None:
                        entry.total_required += converted
                    else:
                        entry.incompatible_reason = (
                            f"recipe needs in {entry.target_unit} and {source_unit} "
                            "cannot be combined"
                        )
            else:
                raw_name = str(ri.name).strip()
                if not raw_name:
                    continue
                qty = (
                    required_amount
                    if required_amount is not None and required_amount > 0
                    else Decimal("1")
                )
                if ing_unit is not None:
                    try:
                        c_factor, c_unit = canonical_factor(ing_unit)
                        qty = _amount(qty * c_factor)
                        unit = c_unit
                    except ValueError:
                        qty = _amount(qty)
                        unit = "pcs"
                else:
                    qty = _amount(qty)
                    unit = "pcs"

                key = raw_name.casefold()
                buckets = unlinked_buckets.setdefault(key, [])
                merged = False
                for bucket in buckets:
                    converted = _convert_amount(qty, unit, bucket.unit)
                    if converted is not None:
                        bucket.quantity = _amount(bucket.quantity + converted)
                        bucket.recipe_names.append(recipe_name)
                        merged = True
                        break
                if not merged:
                    buckets.append(
                        _UnlinkedNeed(
                            name=raw_name,
                            quantity=qty,
                            unit=unit,
                            recipe_names=[recipe_name],
                        )
                    )

    active_by_product = await _load_active_items_by_product(
        db, set(linked_needs.keys())
    )

    for product_id, entry in linked_needs.items():
        product = entry.product
        note = _recipe_note(entry.recipe_names)
        target_unit = entry.target_unit or str(product.default_unit)
        min_stock = product.min_stock_quantity
        avg_piece_grams = (
            Decimal(str(product.avg_piece_grams))
            if product.avg_piece_grams is not None
            else None
        )
        base_line: dict[str, Any] = {
            "product_id": product.id,
            "name": product.canonical_name,
            "product_display_names": product.display_names,
            "unit": target_unit,
            "min_stock": _amount(Decimal(min_stock if min_stock is not None else 0)),
        }
        if entry.incompatible_reason is not None:
            if _find_existing_product_line(response, product_id) is None:
                response.skipped.append(
                    ShoppingGenerateLine(**base_line, reason=entry.incompatible_reason)
                )
            continue

        active_items = active_by_product.get(product_id, [])
        on_hand = Decimal("0")
        incompatible_stock_unit: str | None = None
        for item in active_items:
            converted = _convert_amount(
                Decimal(str(item.current_quantity)),
                str(item.unit),
                target_unit,
                avg_piece_grams=avg_piece_grams,
            )
            if converted is None:
                incompatible_stock_unit = str(item.unit)
                break
            on_hand += converted

        if incompatible_stock_unit is not None:
            if _find_existing_product_line(response, product_id) is None:
                response.skipped.append(
                    ShoppingGenerateLine(
                        **base_line,
                        reason=(
                            f"stock in {incompatible_stock_unit} cannot be counted "
                            f"against recipe need in {target_unit}"
                        ),
                    )
                )
            continue

        if entry.total_required > 0:
            shortage = _amount(entry.total_required - on_hand)
        elif entry.unquantified and on_hand <= 0:
            shortage = Decimal("1")
        else:
            shortage = Decimal("0")

        if shortage <= 0:
            continue

        existing = _find_existing_product_line(response, product_id)
        if existing is not None:
            bucket_name, existing_line = existing
            await _merge_into_existing_line(
                db,
                response,
                bucket_name,
                existing_line,
                shortage,
                target_unit,
                note,
                avg_piece_grams=avg_piece_grams,
                dry_run=dry_run,
            )
            continue

        line = {
            **base_line,
            "need": shortage,
            "on_hand": _amount(on_hand),
            "reason": note,
        }
        await _merge(
            db,
            response,
            product,
            line,
            shortage,
            dry_run=dry_run,
            unit=target_unit,
            source=ShoppingSource.RECIPE,
        )

    if unlinked_buckets:
        open_free_text = [
            item
            for item in await crud_shopping.get_open(db)
            if item.product_master_id is None
        ]
        for buckets in unlinked_buckets.values():
            for unlinked in buckets:
                await _merge_free_text(
                    db,
                    response,
                    open_free_text,
                    name=unlinked.name,
                    need=unlinked.quantity,
                    unit=unlinked.unit,
                    reason=_recipe_note(unlinked.recipe_names),
                    dry_run=dry_run,
                )


async def generate(
    db: AsyncSession,
    sources: object,
    *,
    dry_run: bool,
    claim: IdempotencyClaim | None = None,
) -> GenerateResult:
    """Work out what the kitchen needs and merge it into the open shopping list.

    One commit for every item added or raised, and for the remembered response when a
    claim is given. A real run takes the generate lock first and holds it to that commit,
    so a second run at the same time waits and then sees these items. A dry run computes
    the same result without the lock and rolls back.

    Raises:
        InvalidGenerate: ``sources`` is not a non-empty list of known source names or
            valid recipe source objects.
        RecipeSourceNotFound: One or more requested recipe UUIDs do not exist.
    """
    names, recipe_specs = _check_sources(sources)
    response = ShoppingGenerateResponse(dry_run=dry_run)
    try:
        if not dry_run:
            await db.execute(
                select(
                    func.pg_advisory_xact_lock(func.hashtextextended(GENERATE_LOCK, 0))
                )
            )
        recipes_by_id: dict[UUID, Recipe] = {}
        if recipe_specs:
            # Verify all requested recipe IDs exist before staging any writes.
            recipes_by_id = await _load_recipes(db, recipe_specs)
        if LOW_STOCK in names:
            await _low_stock(db, response, dry_run=dry_run)
        if RUNOUT in names:
            # After low stock, which wins a product both pick (see `_runout`).
            await _runout(db, response, dry_run=dry_run)
        if recipe_specs:
            await _recipes(db, response, recipe_specs, recipes_by_id, dry_run=dry_run)
        if dry_run:
            await db.rollback()
        else:
            if claim is not None:
                await idempotency.remember(
                    db, claim, 200, response.model_dump(mode="json")
                )
            await db.commit()
    except BaseException:
        await db.rollback()
        raise

    logger.info(
        "Shopping list generated",
        extra={
            "sources": names,
            "recipe_count": len(recipe_specs),
            "dry_run": dry_run,
            "added": len(response.added),
            "updated": len(response.updated),
            "unchanged": len(response.unchanged),
            "skipped": len(response.skipped),
        },
    )
    return response


async def _remember(
    db: AsyncSession, claim: IdempotencyClaim | None, status_code: int, item: Any
) -> None:
    """Store the answer for ``claim`` in a commit of its own; nothing without a claim.

    The item's write has already committed (the CRUD layer commits), so the caller holds
    the key across both with ``idempotency.held``: a racing retry waits, then replays.
    """
    if claim is None:
        return
    body = ShoppingListItemResponse.model_validate(item).model_dump(mode="json")
    try:
        await idempotency.remember(db, claim, status_code, body)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise


async def create_item(
    db: AsyncSession,
    item_in: ShoppingListItemCreate,
    *,
    claim: IdempotencyClaim | None = None,
) -> ShoppingListItem:
    """Add one item to the list, and remember the 201 answer when a claim is given.

    A refused write (an unknown product) rolls back and is not remembered.
    """
    try:
        item = await crud_shopping.create(db, obj_in=item_in)
    except BaseException:
        await db.rollback()
        raise
    await _remember(db, claim, 201, item)
    return item


async def mark_purchased(
    db: AsyncSession,
    item_id: UUID,
    *,
    purchased: bool,
    claim: IdempotencyClaim | None = None,
) -> ShoppingListItem | None:
    """Mark one item bought (or not), and remember the answer when a claim is given.

    None when there is no such item; that is not remembered.
    """
    item = await crud_shopping.mark_purchased(db, item_id=item_id, purchased=purchased)
    if item is not None:
        await _remember(db, claim, 200, item)
    return item


def _quantity(value: Any) -> str:
    return format(_amount(Decimal(value)), "f")


def render_export(items: Sequence[ShoppingListItem], fmt: str) -> str:
    """The open list as plain text (``- name quantity unit``) or a Markdown checklist
    (``- [ ] name (quantity unit)``), one line per item, in the order given.

    Raises:
        ValueError: An unknown format.
    """
    _check_format(fmt)
    if fmt == "text":
        lines = [f"- {i.name} {_quantity(i.quantity)} {i.unit}" for i in items]
    else:
        lines = [f"- [ ] {i.name} ({_quantity(i.quantity)} {i.unit})" for i in items]
    return "".join(f"{line}\n" for line in lines)


def _check_format(fmt: str) -> None:
    if fmt not in EXPORT_FORMATS:
        raise ValueError(
            f"Unknown format {fmt!r}; the formats are {', '.join(EXPORT_FORMATS)}"
        )


async def export(db: AsyncSession, fmt: str) -> str:
    """The open list, urgent first and then by name, rendered in ``fmt``.

    Raises:
        ValueError: An unknown format.
    """
    _check_format(fmt)
    return render_export(await crud_shopping.get_open(db), fmt)
