"""Recipe ingredient substitutions service (RC6).

Rules (operator, 2026-10-18):
- Never a product link: a swap is scoped strictly to one ``recipe_ingredient`` and never
  mutates ``recipe_ingredient.product_master_id``, ``ingredient.product_master_id``,
  ``product_name``, or ``store_product_alias``.
- Only when asked: ``list_swaps`` returns confirmed swaps first, then in-stock products
  in curated neighbour groups and the same category (earliest expiry first), and only
  calls the LLM gateway when ``suggest=True`` (strictly filtered to in-stock products,
  with graceful fallback on failure or unconfigured gateway).
- The cook confirms; Kyokki remembers: ``confirm_swap`` upserts ``recipe_swap`` and
  ``delete_swap`` forgets it, both broadcasting ``recipe_update``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, cast
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.logging import get_logger
from app.crud.inventory_item import INACTIVE_STATUSES
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.recipe import Ingredient, Recipe, RecipeIngredient, RecipeSwap
from app.schemas.recipe import (
    RecipeSwapCandidateOut,
    RecipeSwapIn,
    RecipeSwapListResponse,
    RecipeSwapOut,
)
from app.services import gpuqueue
from app.services.broadcast_helpers import broadcast_recipe_update
from app.services.llm_extractor import LLMExtractionError, extract_json_object
from app.services.llm_http import LLMAuthError, post_chat
from app.services.recipe_availability import (
    _resolve_effective_link,
    effective_expiry_date,
)
from app.services.recipes import (
    InvalidRecipeError,
    ProductNotFoundError,
    RecipeError,
    RecipeIngredientNotFoundError,
    RecipeNotFoundError,
)

logger = get_logger(__name__)

#: Maximum number of in-stock products offered to the LLM when ``suggest=True``.
_MAX_MODEL_CANDIDATES = 80

#: Curated default neighbour groups (label, lowercase Finnish + English terms).
NEIGHBOUR_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Cultured dairy",
        (
            "sour cream",
            "smetana",
            "crème fraîche",
            "creme fraiche",
            "ranskankerma",
            "quark",
            "rahka",
            "maitorahka",
            "greek yoghurt",
            "greek yogurt",
            "kreikkalainen jogurtti",
            "turkkilainen jogurtti",
            "turkish yogurt",
            "turkish yoghurt",
            "kermaviili",
            "natural yogurt",
            "natural yoghurt",
            "maustamaton jogurtti",
            "jogurtti",
            "yoghurt",
            "yogurt",
            "skyr",
        ),
    ),
    (
        "Milk & plant drinks",
        (
            "milk",
            "whole milk",
            "semi-skimmed milk",
            "skimmed milk",
            "maito",
            "kevytmaito",
            "täysmaito",
            "rasvaton maito",
            "oat drink",
            "oat milk",
            "kaurajuoma",
            "kauramaito",
            "soy drink",
            "soy milk",
            "soijajuoma",
            "soijamaito",
            "almond milk",
            "almond drink",
            "mantelijuoma",
            "coconut milk",
            "kookosmaito",
            "buttermilk",
            "piimä",
        ),
    ),
    (
        "Cooking creams",
        (
            "heavy cream",
            "whipping cream",
            "double cream",
            "kuohukerma",
            "cooking cream",
            "ruokakerma",
            "cream",
            "kerma",
            "oat cream",
            "kaurakerma",
            "coconut cream",
            "kookoskerma",
            "crème fraîche",
            "creme fraiche",
            "ranskankerma",
            "smetana",
        ),
    ),
    (
        "Cooking fats",
        (
            "butter",
            "voi",
            "margarine",
            "margariini",
            "oivariini",
            "olive oil",
            "oliiviöljy",
            "rapeseed oil",
            "rypsiöljy",
            "canola oil",
            "rapsiöljy",
            "sunflower oil",
            "auringonkukkaöljy",
            "vegetable oil",
            "kasviöljy",
            "cooking oil",
            "ruokaöljy",
            "coconut oil",
            "kookosöljy",
            "ghee",
        ),
    ),
    (
        "Alliums",
        (
            "onion",
            "yellow onion",
            "sipuli",
            "keltasipuli",
            "red onion",
            "punasipuli",
            "shallot",
            "salottisipuli",
            "leek",
            "purjo",
            "purjosipuli",
            "spring onion",
            "green onion",
            "scallion",
            "kevätsipuli",
            "chives",
            "ruohosipuli",
        ),
    ),
    (
        "Citrus & mild acids",
        (
            "lemon",
            "sitruuna",
            "lemon juice",
            "sitruunamehu",
            "lime",
            "limetti",
            "lime juice",
            "limettimehu",
            "white wine vinegar",
            "valkoviinietikka",
            "apple cider vinegar",
            "omenaviinietikka",
            "rice vinegar",
            "riisiviinietikka",
        ),
    ),
    (
        "Sweeteners",
        (
            "sugar",
            "sokeri",
            "brown sugar",
            "fariinisokeri",
            "cane sugar",
            "ruokosokeri",
            "honey",
            "hunaja",
            "maple syrup",
            "vaahterasiirappi",
            "syrup",
            "siirappi",
            "agave syrup",
            "agavesiirappi",
        ),
    ),
    (
        "Fresh herbs",
        (
            "parsley",
            "persilja",
            "cilantro",
            "coriander",
            "korianteri",
            "basil",
            "basilika",
            "dill",
            "tilli",
            "mint",
            "minttu",
            "chives",
            "ruohosipuli",
            "oregano",
            "thyme",
            "timjami",
        ),
    ),
    (
        "Leafy greens",
        (
            "spinach",
            "pinaatti",
            "kale",
            "lehtikaali",
            "swiss chard",
            "mangoldi",
            "arugula",
            "rocket",
            "rucola",
            "pak choi",
            "bok choy",
        ),
    ),
    (
        "Tomato bases",
        (
            "crushed tomatoes",
            "tomaattimurska",
            "passata",
            "tomato puree",
            "tomaattipyree",
            "tomato paste",
            "peeled tomatoes",
            "kuoritut tomaatit",
            "cherry tomatoes",
            "kirsikkatomaatti",
            "tomato",
            "tomaatti",
        ),
    ),
    (
        "Grains & pasta",
        (
            "rice",
            "riisi",
            "basmati",
            "jasmine rice",
            "jasmiiniriisi",
            "couscous",
            "bulgur",
            "quinoa",
            "kvinoa",
            "barley",
            "ohra",
            "pasta",
            "spaghetti",
            "penne",
            "macaroni",
            "makaroni",
            "noodles",
            "nuudeli",
        ),
    ),
    (
        "Legumes",
        (
            "chickpeas",
            "kikherne",
            "black beans",
            "mustapapu",
            "kidney beans",
            "kidneypapu",
            "white beans",
            "valkoinen papu",
            "lentils",
            "linssi",
            "red lentils",
            "punainen linssi",
            "green lentils",
            "vihreä linssi",
        ),
    ),
    (
        "Poultry & plant protein",
        (
            "chicken",
            "chicken breast",
            "kana",
            "broileri",
            "broilerin rintafilee",
            "turkey",
            "kalkkuna",
            "tofu",
            "pulled oats",
            "nyhtökaura",
            "härkis",
            "quorn",
        ),
    ),
    (
        "Mince & plant mince",
        (
            "ground beef",
            "minced beef",
            "naudan jauheliha",
            "jauheliha",
            "minced pork",
            "sian jauheliha",
            "sika-nauta",
            "ground chicken",
            "kanan jauheliha",
            "broilerin jauheliha",
            "soy mince",
            "soijarouhe",
            "vegejauhis",
            "kaurajauhis",
        ),
    ),
    (
        "Cheeses",
        (
            "mozzarella",
            "cheddar",
            "emmental",
            "gouda",
            "edam",
            "kermajuusto",
            "oltermanni",
            "parmesan",
            "parmesaani",
            "grana padano",
            "pecorino",
            "feta",
            "salaattijuusto",
            "halloumi",
            "ricotta",
            "cottage cheese",
            "raejuusto",
            "cream cheese",
            "tuorejuusto",
        ),
    ),
    (
        "Flours & starches",
        (
            "wheat flour",
            "all-purpose flour",
            "vehnäjauho",
            "spelt flour",
            "spelttijauho",
            "oat flour",
            "kaurajauho",
            "rye flour",
            "ruisjauho",
            "cornstarch",
            "maissitärkkelys",
            "potato starch",
            "perunajauho",
        ),
    ),
    (
        "Umami sauces",
        (
            "soy sauce",
            "soijakastike",
            "tamari",
            "fish sauce",
            "kalakastike",
            "worcestershire",
            "oyster sauce",
            "osterikastike",
            "miso",
            "misotahna",
        ),
    ),
    (
        "Broths & stocks",
        (
            "chicken stock",
            "kanaliemi",
            "beef stock",
            "lihaliemi",
            "vegetable stock",
            "kasvisliemi",
            "bouillon",
            "liemikuutio",
            "fondi",
        ),
    ),
)

_COMPILED_NEIGHBOUR_GROUPS: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = tuple(
    (
        label,
        tuple(
            re.compile(rf"(?<!\w){re.escape(term.casefold())}(?!\w)") for term in terms
        ),
    )
    for label, terms in NEIGHBOUR_GROUPS
)


class RecipeSwapNotFoundError(RecipeError):
    """Requested confirmed swap does not exist on the recipe ingredient."""


def _product_name_fi(product: Any) -> str | None:
    if product is None:
        return None
    display_names = getattr(product, "display_names", None)
    if isinstance(display_names, dict):
        fi = display_names.get("fi")
        return str(fi) if fi else None
    return None


def _category_display_name(product: Any) -> str | None:
    if product is None:
        return None
    cat_rel = getattr(product, "category_rel", None)
    if cat_rel is not None and getattr(cat_rel, "display_name", None):
        return str(cat_rel.display_name)
    cat = getattr(product, "category", None)
    return str(cat) if cat else None


def _normalize_text(text: str) -> str:
    return " ".join(text.strip().casefold().split())


def match_neighbour_groups(names: Iterable[str]) -> list[str]:
    """Return curated neighbour group labels matching any of ``names``."""
    normalized = [_normalize_text(n) for n in names if n and n.strip()]
    if not normalized:
        return []
    matched: list[str] = []
    for label, patterns in _COMPILED_NEIGHBOUR_GROUPS:
        if any(p.search(text) for text in normalized for p in patterns):
            matched.append(label)
    return matched


def _product_search_terms(product: Any) -> list[str]:
    terms: list[str] = []
    if product is None:
        return terms
    canonical = getattr(product, "canonical_name", None)
    if canonical:
        terms.append(str(canonical))
    fi = _product_name_fi(product)
    if fi:
        terms.append(fi)
    names = getattr(product, "names", None) or ()
    for row in names:
        name = getattr(row, "name", None)
        if name:
            terms.append(str(name))
    return terms


async def _load_recipe_and_ingredient(
    db: AsyncSession, recipe_id: UUID, ingredient_id: UUID
) -> tuple[Recipe, RecipeIngredient]:
    recipe_result = await db.execute(select(Recipe).where(Recipe.id == recipe_id))
    recipe = recipe_result.scalars().first()
    if recipe is None:
        raise RecipeNotFoundError(f"Recipe '{recipe_id}' not found")

    ing_result = await db.execute(
        select(RecipeIngredient)
        .options(
            selectinload(RecipeIngredient.product_master).selectinload(
                ProductMaster.category_rel
            ),
            selectinload(RecipeIngredient.product_master).selectinload(
                ProductMaster.names
            ),
            selectinload(RecipeIngredient.ingredient)
            .selectinload(Ingredient.product_master)
            .selectinload(ProductMaster.category_rel),
            selectinload(RecipeIngredient.ingredient)
            .selectinload(Ingredient.product_master)
            .selectinload(ProductMaster.names),
            selectinload(RecipeIngredient.swaps)
            .selectinload(RecipeSwap.product_master)
            .selectinload(ProductMaster.category_rel),
        )
        .where(
            RecipeIngredient.id == ingredient_id,
            RecipeIngredient.recipe_id == recipe_id,
        )
    )
    ri = ing_result.scalars().first()
    if ri is None:
        raise RecipeIngredientNotFoundError(
            f"Ingredient '{ingredient_id}' not found on recipe '{recipe_id}'"
        )
    return recipe, ri


async def _load_in_stock_products(
    db: AsyncSession,
) -> dict[UUID, tuple[ProductMaster, date]]:
    """Return ``product_id -> (ProductMaster, earliest_effective_expiry_date)`` in one query."""
    result = await db.execute(
        select(InventoryItem)
        .options(
            selectinload(InventoryItem.product_master).selectinload(
                ProductMaster.category_rel
            ),
            selectinload(InventoryItem.product_master).selectinload(
                ProductMaster.names
            ),
        )
        .where(
            InventoryItem.status.notin_(INACTIVE_STATUSES),
            InventoryItem.current_quantity > 0,
        )
    )
    in_stock: dict[UUID, tuple[ProductMaster, date]] = {}
    for item in result.scalars().all():
        product = item.product_master
        if product is None:
            continue
        pid = cast(UUID, product.id)
        exp = effective_expiry_date(item, product)
        existing = in_stock.get(pid)
        if existing is None or exp < existing[1]:
            in_stock[pid] = (product, exp)
    return in_stock


def _build_model_prompt(
    recipe_name: str,
    ingredient_name: str,
    amount: Decimal | None,
    unit: str | None,
    note: str | None,
    stock_candidates: list[tuple[ProductMaster, date]],
) -> str:
    items = [
        {
            "product_id": str(prod.id),
            "name": str(prod.canonical_name),
            "name_fi": _product_name_fi(prod),
            "category": _category_display_name(prod),
        }
        for prod, _ in stock_candidates
    ]
    ingredient_desc: dict[str, Any] = {
        "recipe": recipe_name,
        "ingredient": ingredient_name,
    }
    if amount is not None:
        ingredient_desc["amount"] = str(amount)
    if unit:
        ingredient_desc["unit"] = unit
    if note:
        ingredient_desc["note"] = note

    instructions = (
        "Suggest sensible kitchen substitutions for the recipe ingredient below using ONLY "
        "products from the provided in-stock list. "
        "Return JSON only: "
        '{"swaps": [{"product_id": "<uuid from list>", "ratio": 1.0, "reason": "<short reason>"}]}. '
        "Return an empty list if none of the in-stock products is a good substitute. "
        "Never invent a product_id that is not in the list.\n\n"
    )
    return instructions + json.dumps(
        {"need": ingredient_desc, "in_stock": items}, ensure_ascii=False
    )


async def _suggest_model_swaps(
    *,
    recipe_name: str,
    ri: RecipeIngredient,
    remaining_in_stock: dict[UUID, tuple[ProductMaster, date]],
) -> list[RecipeSwapCandidateOut]:
    """Ask the configured LLM gateway for swap proposals from ``remaining_in_stock``.

    Strictly filters proposals to ``remaining_in_stock`` and degrades gracefully to ``[]``
    if the gateway is unconfigured, unreachable, rejects auth, or returns malformed output.
    """
    if not remaining_in_stock:
        return []
    if not settings.LLM_MODEL:
        logger.warning("Skipping model swap suggestion: LLM model is not configured")
        return []

    ordered_stock = sorted(
        remaining_in_stock.values(),
        key=lambda pair: (pair[1], str(pair[0].canonical_name).casefold()),
    )[:_MAX_MODEL_CANDIDATES]

    prompt = _build_model_prompt(
        recipe_name=recipe_name,
        ingredient_name=str(ri.name),
        amount=ri.amount,
        unit=ri.unit,
        note=ri.note,
        stock_candidates=ordered_stock,
    )
    payload: dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": min(settings.LLM_MAX_TOKENS, 1024),
        "temperature": settings.LLM_TEMPERATURE,
    }
    if settings.LLM_REASONING_STRENGTH:
        payload["chat_template_kwargs"] = {
            "reasoning_strength": settings.LLM_REASONING_STRENGTH
        }

    try:
        async with httpx.AsyncClient(timeout=settings.LLM_ESTIMATE_TIMEOUT) as client:
            response = await post_chat(
                client, payload, budget=settings.LLM_ESTIMATE_TIMEOUT
            )
            response.raise_for_status()
            body = response.json()
        content = body["choices"][0]["message"]["content"] or ""
        parsed = extract_json_object(content)
    except (
        LLMAuthError,
        gpuqueue.GpuQueueError,
        httpx.HTTPError,
        LLMExtractionError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
    ) as exc:
        logger.warning(
            "recipe_swap_model_suggestion_failed",
            extra={"recipe_ingredient_id": str(ri.id), "error": str(exc)},
        )
        return []

    raw_swaps = parsed.get("swaps")
    if not isinstance(raw_swaps, list):
        return []

    results: list[RecipeSwapCandidateOut] = []
    seen: set[UUID] = set()
    for entry in raw_swaps:
        if not isinstance(entry, dict):
            continue
        raw_pid = entry.get("product_id")
        if not isinstance(raw_pid, str):
            continue
        try:
            pid = UUID(raw_pid.strip())
        except ValueError:
            continue
        if pid in seen or pid not in remaining_in_stock:
            continue
        seen.add(pid)

        ratio = Decimal("1")
        raw_ratio = entry.get("ratio")
        if raw_ratio is not None:
            try:
                parsed_ratio = Decimal(str(raw_ratio))
                if parsed_ratio > 0:
                    ratio = parsed_ratio
            except (InvalidOperation, ValueError):
                pass

        raw_reason = entry.get("reason")
        reason = (
            str(raw_reason).strip()
            if isinstance(raw_reason, str) and raw_reason.strip()
            else "Suggested by model"
        )

        product, earliest = remaining_in_stock[pid]
        results.append(
            RecipeSwapCandidateOut(
                product_id=pid,
                product_name=str(product.canonical_name),
                product_name_fi=_product_name_fi(product),
                category_name=_category_display_name(product),
                source="model",
                swap_id=None,
                ratio=ratio,
                in_stock=True,
                earliest_expiry_date=earliest,
                reason=reason,
            )
        )

    return results


async def list_swaps(
    db: AsyncSession,
    recipe_id: UUID,
    ingredient_id: UUID,
    *,
    suggest: bool = False,
) -> RecipeSwapListResponse:
    """Return ranked swap candidates for a recipe ingredient.

    Order:
    1. Confirmed swaps saved for this ``recipe_ingredient`` (``source="confirmed"``).
    2. In-stock products in a matching curated neighbour group (``source="neighbour"``),
       ordered by earliest effective expiry date.
    3. In-stock products in the same category (``source="same_category"``),
       ordered by earliest effective expiry date.
    4. Optional LLM gateway proposals (``source="model"``) strictly filtered to in-stock
       products, ONLY when ``suggest=True``.
    """
    recipe, ri = await _load_recipe_and_ingredient(db, recipe_id, ingredient_id)
    in_stock_map = await _load_in_stock_products(db)

    linked_product_id, linked_product, _ = _resolve_effective_link(ri)

    # 1. Confirmed swaps first.
    confirmed_candidates: list[RecipeSwapCandidateOut] = []
    seen_product_ids: set[UUID] = set()
    for swap in ri.swaps:
        pid = swap.product_master_id
        seen_product_ids.add(pid)
        stock_entry = in_stock_map.get(pid)
        product = stock_entry[0] if stock_entry is not None else swap.product_master
        in_stock = stock_entry is not None
        earliest = stock_entry[1] if stock_entry is not None else None
        confirmed_candidates.append(
            RecipeSwapCandidateOut(
                product_id=pid,
                product_name=str(product.canonical_name) if product is not None else "",
                product_name_fi=_product_name_fi(product),
                category_name=_category_display_name(product),
                source="confirmed",
                swap_id=swap.id,
                ratio=Decimal(str(swap.ratio)),
                in_stock=in_stock,
                earliest_expiry_date=earliest,
                reason="Confirmed swap",
            )
        )
    confirmed_candidates.sort(
        key=lambda c: (
            not c.in_stock,
            c.earliest_expiry_date or date.max,
            c.product_name.casefold(),
        )
    )

    # 2 & 3. In-stock curated neighbours and same-category products.
    ingredient_terms: list[str] = [str(ri.name)]
    if ri.ingredient is not None and ri.ingredient.preferred_name:
        ingredient_terms.append(str(ri.ingredient.preferred_name))
    ingredient_terms.extend(_product_search_terms(linked_product))

    ingredient_groups = match_neighbour_groups(ingredient_terms)
    ingredient_group_set = set(ingredient_groups)
    linked_category = (
        str(linked_product.category)
        if linked_product is not None and linked_product.category is not None
        else None
    )

    neighbour_candidates: list[RecipeSwapCandidateOut] = []
    same_category_candidates: list[RecipeSwapCandidateOut] = []

    for pid, (product, earliest) in in_stock_map.items():
        if pid == linked_product_id or pid in seen_product_ids:
            continue
        product_groups = match_neighbour_groups(_product_search_terms(product))
        shared_group = next(
            (g for g in ingredient_groups if g in product_groups),
            None,
        )
        if shared_group is not None and shared_group in ingredient_group_set:
            seen_product_ids.add(pid)
            neighbour_candidates.append(
                RecipeSwapCandidateOut(
                    product_id=pid,
                    product_name=str(product.canonical_name),
                    product_name_fi=_product_name_fi(product),
                    category_name=_category_display_name(product),
                    source="neighbour",
                    swap_id=None,
                    ratio=Decimal("1"),
                    in_stock=True,
                    earliest_expiry_date=earliest,
                    reason=f"Similar ingredient ({shared_group})",
                )
            )
        elif linked_category is not None and str(product.category) == linked_category:
            seen_product_ids.add(pid)
            cat_name = _category_display_name(product) or linked_category
            same_category_candidates.append(
                RecipeSwapCandidateOut(
                    product_id=pid,
                    product_name=str(product.canonical_name),
                    product_name_fi=_product_name_fi(product),
                    category_name=cat_name,
                    source="same_category",
                    swap_id=None,
                    ratio=Decimal("1"),
                    in_stock=True,
                    earliest_expiry_date=earliest,
                    reason=f"Same category ({cat_name})",
                )
            )

    neighbour_candidates.sort(
        key=lambda c: (
            c.earliest_expiry_date or date.max,
            c.product_name.casefold(),
        )
    )
    same_category_candidates.sort(
        key=lambda c: (
            c.earliest_expiry_date or date.max,
            c.product_name.casefold(),
        )
    )

    # 4. Optional model suggestion (ONLY when explicitly requested).
    model_candidates: list[RecipeSwapCandidateOut] = []
    if suggest:
        remaining_in_stock = {
            pid: entry
            for pid, entry in in_stock_map.items()
            if pid != linked_product_id and pid not in seen_product_ids
        }
        model_candidates = await _suggest_model_swaps(
            recipe_name=str(recipe.name),
            ri=ri,
            remaining_in_stock=remaining_in_stock,
        )

    return RecipeSwapListResponse(
        recipe_id=recipe.id,
        ingredient_id=ri.id,
        ingredient_name=str(ri.name),
        candidates=[
            *confirmed_candidates,
            *neighbour_candidates,
            *same_category_candidates,
            *model_candidates,
        ],
    )


async def confirm_swap(
    db: AsyncSession,
    recipe_id: UUID,
    ingredient_id: UUID,
    body: RecipeSwapIn,
) -> RecipeSwapOut:
    """Confirm (upsert) a swap for one recipe ingredient without touching product links."""
    if body.ratio <= 0:
        raise InvalidRecipeError("Swap ratio must be greater than 0")

    recipe, ri = await _load_recipe_and_ingredient(db, recipe_id, ingredient_id)

    product = await db.get(ProductMaster, body.product_id)
    if product is None:
        raise ProductNotFoundError(f"Product '{body.product_id}' not found")

    existing_result = await db.execute(
        select(RecipeSwap).where(
            RecipeSwap.recipe_ingredient_id == ri.id,
            RecipeSwap.product_master_id == product.id,
        )
    )
    swap = existing_result.scalars().first()
    now = datetime.now(UTC)
    if swap is not None:
        swap.ratio = body.ratio
        swap.confirmed_at = now
    else:
        swap = RecipeSwap(
            recipe_ingredient_id=ri.id,
            product_master_id=cast(UUID, product.id),
            ratio=body.ratio,
            confirmed_at=now,
        )
        db.add(swap)

    await db.commit()
    await db.refresh(swap)

    await broadcast_recipe_update(
        recipe_id=recipe.id,
        action="updated",
        recipe_name=str(recipe.name),
    )

    return RecipeSwapOut(
        id=swap.id,
        recipe_ingredient_id=swap.recipe_ingredient_id,
        product_id=swap.product_master_id,
        product_name=str(product.canonical_name),
        product_name_fi=_product_name_fi(product),
        ratio=Decimal(str(swap.ratio)),
        confirmed_at=swap.confirmed_at,
    )


async def delete_swap(
    db: AsyncSession,
    recipe_id: UUID,
    ingredient_id: UUID,
    swap_id: UUID,
) -> None:
    """Forget a previously confirmed swap for one recipe ingredient."""
    recipe, ri = await _load_recipe_and_ingredient(db, recipe_id, ingredient_id)

    swap_result = await db.execute(
        select(RecipeSwap).where(
            RecipeSwap.id == swap_id,
            RecipeSwap.recipe_ingredient_id == ri.id,
        )
    )
    swap = swap_result.scalars().first()
    if swap is None:
        raise RecipeSwapNotFoundError(
            f"Swap '{swap_id}' not found on ingredient '{ingredient_id}'"
        )

    await db.delete(swap)
    await db.commit()

    await broadcast_recipe_update(
        recipe_id=recipe.id,
        action="updated",
        recipe_name=str(recipe.name),
    )
