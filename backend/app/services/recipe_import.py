"""Recipe import service for schema.org JSON-LD and HowToCook Format 1 JSON (RC2).

Parsing is pure and offline (no network, no LLM calls). Product linking reuses RC1's
exact-key resolver exclusively (CL8 / Karelian rule) and never creates ``ProductMaster``
rows. Re-import matches on ``(source='import', source_id)`` + ``source_hash`` and guards
recipes edited in Kyokki (``updated_at > created_at``) unless ``force=True``.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.core.logging import get_logger
from app.crud import recipe as crud_recipe
from app.domain.product_names import normalize_product_name
from app.domain.units import canonical_factor, quantise, to_canonical_decimal
from app.models.recipe import (
    LinkSource,
    Recipe,
    RecipeIngredient,
    RecipeSection,
    RecipeSource,
    RecipeStep,
)
from app.schemas.recipe import (
    RecipeImportAction,
    RecipeImportIngredientPreview,
    RecipeImportPreview,
    RecipeImportRequest,
    RecipeImportResponse,
    RecipeImportSectionPreview,
    RecipeImportStepPreview,
)
from app.services import idempotency
from app.services.idempotency import IdempotencyClaim
from app.services.recipes import (
    RecipeError,
    _recipe_to_response,
    resolve_exact_product_for_names,
)

logger = get_logger(__name__)


class RecipeImportInvalidError(RecipeError):
    """Malformed or unsupported import payload (maps to 400 invalid)."""


class RecipeImportConflictError(RecipeError):
    """Imported recipe was edited in Kyokki and ``force=True`` was not set (409 conflict)."""


@dataclass(frozen=True)
class ParsedSection:
    order: int
    name: str


@dataclass(frozen=True)
class ParsedStep:
    order: int
    text: str
    section_order: int | None = None
    timer_min_seconds: int | None = None
    timer_max_seconds: int | None = None
    completion_criterion: str | None = None


@dataclass(frozen=True)
class ParsedIngredient:
    order: int
    name: str
    amount: Decimal | None = None
    unit: str | None = None
    note: str | None = None
    optional: bool = False
    section_order: int | None = None


@dataclass(frozen=True)
class ParsedRecipe:
    name: str
    description: str | None
    servings: Decimal
    total_time_minutes: int | None
    active_time_minutes: int | None
    difficulty: str | None
    tags: list[str]
    source_url: str | None
    source_id: str | None
    source_hash: str
    language: str
    sections: list[ParsedSection] = field(default_factory=list)
    steps: list[ParsedStep] = field(default_factory=list)
    ingredients: list[ParsedIngredient] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RecipeImportResult:
    """Service result including whether a post-commit broadcast should fire."""

    response: RecipeImportResponse
    broadcast_action: Literal["created", "updated"] | None = None


# ---------------------------------------------------------------------------
# Helpers: hashing, decimals, units, ISO 8601 durations
# ---------------------------------------------------------------------------

_UNIT_ALIASES: dict[str, str] = {
    # Weight
    "g": "g",
    "gr": "g",
    "gram": "g",
    "grams": "g",
    "gramma": "g",
    "grammaa": "g",
    "kg": "kg",
    "kilo": "kg",
    "kilos": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "kilogramma": "kg",
    # Volume
    "ml": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "millilitre": "ml",
    "millilitres": "ml",
    "cl": "cl",
    "dl": "dl",
    "deciliter": "dl",
    "deciliters": "dl",
    "decilitre": "dl",
    "decilitres": "dl",
    "l": "l",
    "liter": "l",
    "liters": "l",
    "litre": "l",
    "litres": "l",
    "litra": "l",
    "litraa": "l",
    # Spoons (English & Finnish)
    "tsp": "tsp",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "tl": "tsp",
    "teelusikka": "tsp",
    "teelusikallinen": "tsp",
    "tbsp": "tbsp",
    "tbs": "tbsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "rkl": "tbsp",
    "ruokalusikka": "tbsp",
    "ruokalusikallinen": "tbsp",
    # Count (English & Finnish)
    "pcs": "pcs",
    "pc": "pcs",
    "piece": "pcs",
    "pieces": "pcs",
    "kpl": "pcs",
    "kappale": "pcs",
    "kappaletta": "pcs",
    "st": "pcs",
    "unit": "pcs",
    "units": "pcs",
}

_PLAIN_NON_DEC1_UNITS: frozenset[str] = frozenset(
    {
        "bowl",
        "bowls",
        "bunch",
        "bunches",
        "can",
        "cans",
        "clove",
        "cloves",
        "cup",
        "cups",
        "dash",
        "dashes",
        "drop",
        "drops",
        "handful",
        "handfuls",
        "head",
        "heads",
        "jar",
        "jars",
        "leaf",
        "leaves",
        "loaf",
        "loaves",
        "pack",
        "package",
        "packages",
        "packet",
        "packets",
        "packs",
        "pinch",
        "pinches",
        "pod",
        "pods",
        "roll",
        "rolls",
        "sheet",
        "sheets",
        "slice",
        "slices",
        "sprig",
        "sprigs",
        "stalk",
        "stalks",
        "stick",
        "sticks",
        "strip",
        "strips",
        "tin",
        "tins",
        "wedge",
        "wedges",
        "kynsi",
        "kynttä",
        "ripaus",
        "ruukku",
        "prk",
        "purkki",
        "purkkia",
        "pkt",
        "paketti",
        "pakettia",
        "viipale",
        "viipaletta",
    }
)

_UNICODE_FRACTIONS: dict[str, Decimal] = {
    "¼": Decimal("0.25"),
    "½": Decimal("0.5"),
    "¾": Decimal("0.75"),
    "⅓": Decimal("1") / Decimal("3"),
    "⅔": Decimal("2") / Decimal("3"),
    "⅛": Decimal("0.125"),
    "⅜": Decimal("0.375"),
    "⅝": Decimal("0.625"),
    "⅞": Decimal("0.875"),
}

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$",
    re.IGNORECASE,
)

_LEADING_NUMBER_RE = re.compile(r"(\d+(?:[.,]\d+)?)")


def _canonical_payload_hash(data: Any) -> str:
    canonical = json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _load_payload_json(payload: dict[str, Any] | str) -> Any:
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str):
        stripped = payload.strip()
        if not stripped:
            raise RecipeImportInvalidError("Import payload string is empty")
        try:
            return json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise RecipeImportInvalidError(f"Invalid JSON payload: {exc.msg}") from exc
    raise RecipeImportInvalidError("Import payload must be a JSON object or string")


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _fmt_num(value: Decimal) -> str:
    normalized = value.normalize()
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _join_notes(*parts: str | None) -> str | None:
    cleaned = [p.strip() for p in parts if p and p.strip()]
    return "; ".join(cleaned) if cleaned else None


def _dedupe_tags(raw_tags: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for tag in raw_tags:
        cleaned = tag.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def _normalize_dec1_unit(raw_unit: str) -> str | None:
    """Map a unit string to a DEC-1 alias accepted by ``canonical_factor``, or None."""
    key = raw_unit.strip().lower().rstrip(".")
    if not key:
        return None
    if key in _UNIT_ALIASES:
        return _UNIT_ALIASES[key]
    try:
        canonical_factor(key)
    except ValueError:
        return None
    return key


def _convert_to_dec1(
    raw_amount: Decimal | None,
    raw_unit: str | None,
    *,
    ingredient_name: str,
    warnings: list[str],
) -> tuple[Decimal | None, str | None, str | None]:
    """Convert ``(raw_amount, raw_unit)`` to DEC-1 ``(amount, unit, extra_note)``.

    Non-DEC-1 plain units (e.g. ``"bowl"``) keep ``amount`` with ``unit=None`` and record
    the unit word in ``extra_note`` without raising.
    """
    if raw_amount is None:
        return None, None, None

    if raw_amount <= 0:
        return None, None, None

    if raw_unit is None or not raw_unit.strip():
        return quantise(raw_amount), "pcs", None

    unit_clean = raw_unit.strip()
    mapped = _normalize_dec1_unit(unit_clean)
    if mapped is None:
        warnings.append(
            f"Ingredient '{ingredient_name}' uses non-DEC-1 unit '{unit_clean}'; "
            "kept amount with unit=None and recorded unit in note."
        )
        return quantise(raw_amount), None, f"{_fmt_num(raw_amount)} {unit_clean}"

    _, canonical = canonical_factor(mapped)
    converted = to_canonical_decimal(raw_amount, mapped)
    if converted is None or converted <= 0:
        warnings.append(
            f"Ingredient '{ingredient_name}' amount '{_fmt_num(raw_amount)} {unit_clean}' "
            "rounded to zero in DEC-1 units; recorded original amount in note."
        )
        return None, None, f"{_fmt_num(raw_amount)} {unit_clean}"

    return converted, canonical, None


def _parse_iso_duration_minutes(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    match = _ISO_DURATION_RE.match(value.strip())
    if not match:
        return None
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    total_seconds = days * 86400 + hours * 3600 + minutes * 60 + seconds
    if total_seconds <= 0:
        return None
    return max(1, (total_seconds + 30) // 60)


# ---------------------------------------------------------------------------
# HowToCook Format 1 JSON parser
# ---------------------------------------------------------------------------


def parse_howtocook_format1(
    payload: dict[str, Any] | str,
    *,
    source_url: str | None = None,
    source_hash: str | None = None,
) -> ParsedRecipe:
    """Parse a HowToCook Format 1 JSON recipe into a ``ParsedRecipe``."""
    data = _load_payload_json(payload)
    if not isinstance(data, dict):
        raise RecipeImportInvalidError("HowToCook payload must be a JSON object")

    fmt = data.get("format")
    if isinstance(fmt, bool) or fmt != 1:
        raise RecipeImportInvalidError(
            f"Unsupported HowToCook format: expected format=1, got {fmt!r}"
        )

    raw_id = data.get("id")
    if not isinstance(raw_id, str) or not raw_id.strip():
        raise RecipeImportInvalidError("HowToCook recipe is missing required 'id'")

    raw_name = data.get("name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise RecipeImportInvalidError("HowToCook recipe is missing required 'name'")

    raw_ingredients = data.get("ingredients")
    if not isinstance(raw_ingredients, list):
        raise RecipeImportInvalidError(
            "HowToCook recipe is missing required 'ingredients' list"
        )

    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list):
        raise RecipeImportInvalidError(
            "HowToCook recipe is missing required 'steps' list"
        )

    warnings: list[str] = []

    # Servings: yield.people -> fallback yield.portions -> 1
    servings = Decimal("1")
    yield_obj = data.get("yield")
    if isinstance(yield_obj, dict):
        people = _to_decimal(yield_obj.get("people"))
        portions = _to_decimal(yield_obj.get("portions"))
        if people is not None and people > 0:
            servings = quantise(people)
        elif portions is not None and portions > 0:
            servings = quantise(portions)

    # Description + optional trailing notes
    desc_parts: list[str] = []
    if isinstance(data.get("description"), str) and data["description"].strip():
        desc_parts.append(data["description"].strip())
    raw_notes = data.get("notes")
    if isinstance(raw_notes, list):
        note_lines = [n.strip() for n in raw_notes if isinstance(n, str) and n.strip()]
        if note_lines:
            desc_parts.append(
                "Notes:\n" + "\n".join(f"- {line}" for line in note_lines)
            )
    description = "\n\n".join(desc_parts) if desc_parts else None

    difficulty: str | None = None
    if data.get("difficulty") is not None:
        difficulty = str(data["difficulty"]).strip() or None

    raw_tags: list[str] = []
    if isinstance(data.get("category"), str) and data["category"].strip():
        raw_tags.append(data["category"].strip())
    raw_tags.append("howtocook")
    tags = _dedupe_tags(raw_tags)

    language = "en"
    if isinstance(data.get("language"), str) and data["language"].strip():
        language = data["language"].strip()

    # Pass 1: validate ingredients and compute base amounts (with round="up") by key
    computed_by_key: dict[str, Decimal] = {}
    validated_ingredients: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_ingredients):
        if not isinstance(item, dict):
            raise RecipeImportInvalidError(
                f"HowToCook ingredient at index {idx} must be an object"
            )
        ing_name = item.get("name")
        if not isinstance(ing_name, str) or not ing_name.strip():
            raise RecipeImportInvalidError(
                f"HowToCook ingredient at index {idx} is missing 'name'"
            )
        validated_ingredients.append(item)

        if item.get("per"):
            continue

        raw_amt = _to_decimal(item.get("amount"))
        if raw_amt is not None:
            if item.get("round") == "up":
                raw_amt = raw_amt.to_integral_value(rounding=ROUND_CEILING)
            key = item.get("key")
            if isinstance(key, str) and key.strip():
                computed_by_key[key.strip()] = raw_amt

    # Pass 2: resolve `per`, ranges, `alternatives`, and DEC-1 units (never double-count `also`)
    parsed_ingredients: list[ParsedIngredient] = []
    for idx, item in enumerate(validated_ingredients):
        ing_name = str(item["name"]).strip()
        raw_amt = _to_decimal(item.get("amount"))
        raw_max = _to_decimal(item.get("amount_max"))
        raw_unit = item.get("unit")
        unit_str = (
            raw_unit.strip() if isinstance(raw_unit, str) and raw_unit.strip() else None
        )
        per_key = item.get("per")
        optional = bool(item.get("optional", False))
        base_note = (
            item["note"].strip()
            if isinstance(item.get("note"), str) and item["note"].strip()
            else None
        )

        # Apply `per` multiplier using referenced ingredient's post-rounding amount
        if isinstance(per_key, str) and per_key.strip():
            ref_key = per_key.strip()
            ref_amount = computed_by_key.get(ref_key)
            if ref_amount is not None and raw_amt is not None:
                raw_amt = raw_amt * ref_amount
                if raw_max is not None:
                    raw_max = raw_max * ref_amount
            else:
                warnings.append(
                    f"Ingredient '{ing_name}' references per='{ref_key}' which has no computed amount."
                )

        if raw_amt is not None and item.get("round") == "up":
            raw_amt = raw_amt.to_integral_value(rounding=ROUND_CEILING)
            key = item.get("key")
            if (
                isinstance(key, str)
                and key.strip()
                and key.strip() not in computed_by_key
            ):
                computed_by_key[key.strip()] = raw_amt

        range_note: str | None = None
        if raw_amt is not None and raw_max is not None:
            unit_suffix = f" {unit_str}" if unit_str else ""
            range_note = f"{_fmt_num(raw_amt)}-{_fmt_num(raw_max)}{unit_suffix}"

        # Alternatives: record in note, never link
        alt_note: str | None = None
        raw_alts = item.get("alternatives")
        if isinstance(raw_alts, list) and raw_alts:
            alt_parts: list[str] = []
            for alt in raw_alts:
                if not isinstance(alt, dict):
                    continue
                alt_name = alt.get("name")
                if not isinstance(alt_name, str) or not alt_name.strip():
                    continue
                alt_amt = _to_decimal(alt.get("amount"))
                alt_unit = (
                    alt["unit"].strip()
                    if isinstance(alt.get("unit"), str) and alt["unit"].strip()
                    else None
                )
                if alt_amt is not None and alt_unit:
                    alt_parts.append(
                        f"{_fmt_num(alt_amt)} {alt_unit} {alt_name.strip()}"
                    )
                elif alt_amt is not None:
                    alt_parts.append(f"{_fmt_num(alt_amt)} {alt_name.strip()}")
                else:
                    alt_parts.append(alt_name.strip())
            if alt_parts:
                alt_note = "or " + ", ".join(alt_parts)

        # If amount is None or 0, keep original text/range in note without crashing
        unit_note: str | None = None
        amount: Decimal | None = None
        unit: str | None = None
        if raw_amt is None:
            fallback_text = item.get("text")
            if (
                base_note is None
                and isinstance(fallback_text, str)
                and fallback_text.strip()
                and fallback_text.strip().lower() != ing_name.lower()
            ):
                unit_note = fallback_text.strip()
        elif raw_amt == 0:
            # e.g. "0-2 g sugar (optional)" — keep range in note, amount=None
            amount = None
            unit = None
        else:
            amount, unit, unit_note = _convert_to_dec1(
                raw_amt, unit_str, ingredient_name=ing_name, warnings=warnings
            )

        note = _join_notes(base_note, range_note, unit_note, alt_note)
        parsed_ingredients.append(
            ParsedIngredient(
                order=idx,
                name=ing_name,
                amount=amount,
                unit=unit,
                note=note,
                optional=optional,
            )
        )

    # Steps
    parsed_steps: list[ParsedStep] = []
    for idx, step in enumerate(raw_steps):
        if not isinstance(step, dict):
            raise RecipeImportInvalidError(
                f"HowToCook step at index {idx} must be an object"
            )
        step_text = step.get("text")
        if not isinstance(step_text, str) or not step_text.strip():
            raise RecipeImportInvalidError(
                f"HowToCook step at index {idx} is missing 'text'"
            )
        text_out = step_text.strip()
        details = step.get("details")
        if isinstance(details, list):
            detail_lines = [
                d.strip() for d in details if isinstance(d, str) and d.strip()
            ]
            if detail_lines:
                text_out = text_out + "\n" + "\n".join(f"- {d}" for d in detail_lines)

        number = step.get("number")
        order = (
            number
            if isinstance(number, int) and not isinstance(number, bool)
            else idx + 1
        )
        timer_min = step.get("timer_min_s")
        timer_max = step.get("timer_max_s")
        timer_min_s = (
            timer_min
            if isinstance(timer_min, int)
            and not isinstance(timer_min, bool)
            and timer_min >= 0
            else None
        )
        timer_max_s = (
            timer_max
            if isinstance(timer_max, int)
            and not isinstance(timer_max, bool)
            and timer_max >= 0
            else None
        )
        if (
            timer_min_s is not None
            and timer_max_s is not None
            and timer_max_s < timer_min_s
        ):
            timer_max_s = timer_min_s

        parsed_steps.append(
            ParsedStep(
                order=order,
                text=text_out,
                timer_min_seconds=timer_min_s,
                timer_max_seconds=timer_max_s,
            )
        )

    computed_hash = (
        source_hash.strip()
        if isinstance(source_hash, str) and source_hash.strip()
        else _canonical_payload_hash(data)
    )

    return ParsedRecipe(
        name=raw_name.strip(),
        description=description,
        servings=servings,
        total_time_minutes=None,
        active_time_minutes=None,
        difficulty=difficulty,
        tags=tags,
        source_url=source_url,
        source_id=raw_id.strip(),
        source_hash=computed_hash,
        language=language,
        sections=[],
        steps=parsed_steps,
        ingredients=parsed_ingredients,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# schema.org Recipe JSON-LD parser
# ---------------------------------------------------------------------------


def _is_recipe_type(node_type: Any) -> bool:
    if isinstance(node_type, str):
        local = node_type.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        return local.lower() == "recipe"
    if isinstance(node_type, list):
        return any(_is_recipe_type(item) for item in node_type)
    return False


def _find_recipe_node(data: Any) -> dict[str, Any] | None:
    if isinstance(data, dict):
        if _is_recipe_type(data.get("@type")):
            return data
        graph = data.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                found = _find_recipe_node(item)
                if found is not None:
                    return found
        return None
    if isinstance(data, list):
        for item in data:
            found = _find_recipe_node(item)
            if found is not None:
                return found
    return None


def _parse_single_quantity_token(token: str) -> Decimal | None:
    """Parse a single quantity token: integer, decimal (dot/comma), fraction, or unicode fraction."""
    cleaned = token.strip()
    if not cleaned:
        return None
    if cleaned in _UNICODE_FRACTIONS:
        return _UNICODE_FRACTIONS[cleaned]
    # Mixed unicode fraction like "1½"
    if len(cleaned) >= 2 and cleaned[-1] in _UNICODE_FRACTIONS:
        whole = _to_decimal(cleaned[:-1].replace(",", "."))
        if whole is not None:
            return whole + _UNICODE_FRACTIONS[cleaned[-1]]
    if "/" in cleaned:
        parts = cleaned.split("/", 1)
        num = _to_decimal(parts[0].replace(",", "."))
        den = _to_decimal(parts[1].replace(",", "."))
        if num is not None and den is not None and den > 0:
            return num / den
        return None
    return _to_decimal(cleaned.replace(",", "."))


_QTY_LEAD_RE = re.compile(
    r"^(?P<first>(?:\d+\s+\d+/\d+|\d+\s*[¼½¾⅓⅔⅛⅜⅝⅞]|\d+/\d+|\d+(?:[.,]\d+)?|[¼½¾⅓⅔⅛⅜⅝⅞]))"
    r"(?:\s*(?:[-–—]|to)\s*(?P<second>(?:\d+\s+\d+/\d+|\d+\s*[¼½¾⅓⅔⅛⅜⅝⅞]|\d+/\d+|\d+(?:[.,]\d+)?|[¼½¾⅓⅔⅛⅜⅝⅞])))?"
    r"(?=\s|$|[a-zA-ZåäöÅÄÖ])"
)


def _parse_mixed_or_single(text: str) -> Decimal | None:
    parts = text.strip().split()
    if len(parts) == 2:
        whole = _parse_single_quantity_token(parts[0])
        frac = _parse_single_quantity_token(parts[1])
        if whole is not None and frac is not None:
            return whole + frac
    return _parse_single_quantity_token(text)


def _split_ingredient_note(name_text: str) -> tuple[str, str | None]:
    """Extract trailing parenthetical or comma note from an ingredient name."""
    text = name_text.strip()
    notes: list[str] = []

    # Trailing parenthetical e.g. "tilliä (hienonnettuna)"
    paren_match = re.search(r"\s*\(([^()]+)\)\s*$", text)
    if paren_match:
        candidate_name = text[: paren_match.start()].strip()
        if candidate_name:
            notes.append(paren_match.group(1).strip())
            text = candidate_name

    # Trailing comma note e.g. "garlic, minced"
    if "," in text:
        head, tail = text.split(",", 1)
        if head.strip() and tail.strip():
            text = head.strip()
            notes.append(tail.strip())

    return text, _join_notes(*notes)


def parse_ingredient_line(
    line: str,
    *,
    order: int,
    warnings: list[str],
) -> ParsedIngredient:
    """Heuristically parse one schema.org ``recipeIngredient`` string into DEC-1 form."""
    original = line.strip()
    if not original:
        return ParsedIngredient(order=order, name="")

    match = _QTY_LEAD_RE.match(original)
    if not match:
        clean_name, trailing_note = _split_ingredient_note(original)
        return ParsedIngredient(
            order=order,
            name=clean_name or original,
            amount=None,
            unit=None,
            note=trailing_note,
        )

    first_val = _parse_mixed_or_single(match.group("first"))
    second_val = (
        _parse_mixed_or_single(match.group("second")) if match.group("second") else None
    )
    rest = original[match.end() :].strip()

    if first_val is None or first_val <= 0 or not rest:
        clean_name, trailing_note = _split_ingredient_note(original)
        return ParsedIngredient(
            order=order,
            name=clean_name or original,
            amount=None,
            unit=None,
            note=trailing_note,
        )

    # Check if the first word of `rest` is a recognized DEC-1 unit or plain kitchen unit
    tokens = rest.split(None, 1)
    first_word = tokens[0]
    remainder = tokens[1].strip() if len(tokens) > 1 else ""
    first_word_key = first_word.lower().rstrip(".,")

    range_note: str | None = None
    unit_note: str | None = None
    amount: Decimal | None = None
    unit: str | None = None

    if remainder and _normalize_dec1_unit(first_word_key) is not None:
        if second_val is not None:
            range_note = f"{_fmt_num(first_val)}-{_fmt_num(second_val)} {first_word}"
        name_part, trailing_note = _split_ingredient_note(remainder)
        amount, unit, unit_note = _convert_to_dec1(
            first_val, first_word_key, ingredient_name=name_part, warnings=warnings
        )
    elif remainder and first_word_key in _PLAIN_NON_DEC1_UNITS:
        if second_val is not None:
            range_note = f"{_fmt_num(first_val)}-{_fmt_num(second_val)} {first_word}"
        else:
            unit_note = f"{_fmt_num(first_val)} {first_word}"
        # Strip leading "of " after plain unit (e.g. "2 cloves of garlic" -> "garlic")
        if remainder.lower().startswith("of "):
            remainder = remainder[3:].strip()
        name_part, trailing_note = _split_ingredient_note(remainder)
        amount = quantise(first_val)
        unit = None
    else:
        # Bare count e.g. "2 eggs" or "1-2 onions"
        if second_val is not None:
            range_note = f"{_fmt_num(first_val)}-{_fmt_num(second_val)}"
        name_part, trailing_note = _split_ingredient_note(rest)
        amount = quantise(first_val)
        unit = "pcs"

    note = _join_notes(range_note, unit_note, trailing_note)
    return ParsedIngredient(
        order=order,
        name=name_part or original,
        amount=amount,
        unit=unit,
        note=note,
    )


def _parse_jsonld_servings(raw_yield: Any) -> Decimal:
    candidates: list[Any] = raw_yield if isinstance(raw_yield, list) else [raw_yield]
    for item in candidates:
        if isinstance(item, int | float) and not isinstance(item, bool):
            val = _to_decimal(item)
            if val is not None and val > 0:
                return quantise(val)
        if isinstance(item, str):
            m = _LEADING_NUMBER_RE.search(item)
            if m:
                val = _to_decimal(m.group(1).replace(",", "."))
                if val is not None and val > 0:
                    return quantise(val)
    return Decimal("1")


def _extract_jsonld_tags(node: dict[str, Any]) -> list[str]:
    raw: list[str] = []
    for key in ("recipeCategory", "recipeCuisine", "keywords"):
        val = node.get(key)
        if isinstance(val, str):
            raw.extend(part.strip() for part in val.split(","))
        elif isinstance(val, list):
            for entry in val:
                if isinstance(entry, str):
                    raw.extend(part.strip() for part in entry.split(","))
    return _dedupe_tags(raw)


def _extract_step_text(item: Any) -> str | None:
    if isinstance(item, str):
        return item.strip() or None
    if isinstance(item, dict):
        for field_name in ("text", "name"):
            val = item.get(field_name)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return None


def _is_howto_section(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    node_type = item.get("@type")
    if isinstance(node_type, str):
        local = node_type.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        if local.lower() == "howtosection":
            return True
    elif isinstance(node_type, list):
        for entry in node_type:
            if isinstance(entry, str):
                local = entry.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
                if local.lower() == "howtosection":
                    return True
    return "itemListElement" in item


def _parse_jsonld_instructions(
    raw_instructions: Any,
) -> tuple[list[ParsedSection], list[ParsedStep]]:
    sections: list[ParsedSection] = []
    steps: list[ParsedStep] = []

    if isinstance(raw_instructions, str):
        lines = [line.strip() for line in raw_instructions.splitlines() if line.strip()]
        for idx, line in enumerate(lines):
            steps.append(ParsedStep(order=idx, text=line))
        return sections, steps

    items: list[Any]
    if isinstance(raw_instructions, list):
        items = raw_instructions
    elif isinstance(raw_instructions, dict):
        items = [raw_instructions]
    else:
        return sections, steps

    for item in items:
        if _is_howto_section(item):
            sec_name = (
                str(item.get("name")).strip()
                if isinstance(item.get("name"), str) and item["name"].strip()
                else f"Section {len(sections) + 1}"
            )
            sec_order = len(sections)
            sections.append(ParsedSection(order=sec_order, name=sec_name))
            children = item.get("itemListElement")
            child_list = children if isinstance(children, list) else [children]
            for child in child_list:
                text = _extract_step_text(child)
                if text:
                    steps.append(
                        ParsedStep(
                            order=len(steps),
                            text=text,
                            section_order=sec_order,
                        )
                    )
        else:
            text = _extract_step_text(item)
            if text:
                steps.append(ParsedStep(order=len(steps), text=text))

    return sections, steps


def parse_json_ld(
    payload: dict[str, Any] | str,
    *,
    source_url: str | None = None,
    source_hash: str | None = None,
) -> ParsedRecipe:
    """Parse a schema.org ``Recipe`` JSON-LD document into a ``ParsedRecipe``."""
    data = _load_payload_json(payload)
    node = _find_recipe_node(data)
    if node is None:
        raise RecipeImportInvalidError(
            "No schema.org Recipe node found in JSON-LD payload"
        )

    raw_name = node.get("name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise RecipeImportInvalidError("JSON-LD Recipe node is missing required 'name'")

    warnings: list[str] = []

    description = (
        node["description"].strip()
        if isinstance(node.get("description"), str) and node["description"].strip()
        else None
    )
    servings = _parse_jsonld_servings(node.get("recipeYield"))

    prep_min = _parse_iso_duration_minutes(node.get("prepTime"))
    cook_min = _parse_iso_duration_minutes(node.get("cookTime"))
    total_min = _parse_iso_duration_minutes(node.get("totalTime"))
    if total_min is None and (prep_min is not None or cook_min is not None):
        total_min = (prep_min or 0) + (cook_min or 0)
    active_min = prep_min if prep_min is not None else cook_min

    tags = _extract_jsonld_tags(node)

    resolved_url = source_url
    if not resolved_url:
        raw_url = node.get("url")
        if isinstance(raw_url, str) and raw_url.strip():
            resolved_url = raw_url.strip()
        elif isinstance(node.get("@id"), str) and node["@id"].strip().startswith(
            ("http://", "https://")
        ):
            resolved_url = node["@id"].strip()

    resolved_source_id: str | None = None
    raw_identifier = node.get("identifier")
    if isinstance(raw_identifier, str) and raw_identifier.strip():
        resolved_source_id = raw_identifier.strip()
    elif resolved_url:
        resolved_source_id = resolved_url
    elif isinstance(node.get("@id"), str) and node["@id"].strip():
        resolved_source_id = node["@id"].strip()

    language = "en"
    raw_lang = node.get("inLanguage")
    if isinstance(raw_lang, str) and raw_lang.strip():
        language = raw_lang.strip()
    elif isinstance(raw_lang, dict) and isinstance(raw_lang.get("name"), str):
        language = raw_lang["name"].strip() or "en"

    # Ingredients
    raw_ing_list = node.get("recipeIngredient") or node.get("ingredients") or []
    if isinstance(raw_ing_list, str):
        raw_ing_list = [raw_ing_list]
    parsed_ingredients: list[ParsedIngredient] = []
    if isinstance(raw_ing_list, list):
        for entry in raw_ing_list:
            if not isinstance(entry, str) or not entry.strip():
                continue
            parsed_ingredients.append(
                parse_ingredient_line(
                    entry, order=len(parsed_ingredients), warnings=warnings
                )
            )

    sections, steps = _parse_jsonld_instructions(node.get("recipeInstructions"))

    computed_hash = (
        source_hash.strip()
        if isinstance(source_hash, str) and source_hash.strip()
        else _canonical_payload_hash(data)
    )

    return ParsedRecipe(
        name=raw_name.strip(),
        description=description,
        servings=servings,
        total_time_minutes=total_min,
        active_time_minutes=active_min,
        difficulty=None,
        tags=tags,
        source_url=resolved_url,
        source_id=resolved_source_id,
        source_hash=computed_hash,
        language=language,
        sections=sections,
        steps=steps,
        ingredients=parsed_ingredients,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Import orchestration: exact-key linking, dry-run, re-import, idempotency
# ---------------------------------------------------------------------------


def _preserved_cook_links(recipe: Recipe | None) -> dict[str, tuple[UUID, str | None]]:
    """Map normalized ingredient name -> (product_master_id, product_name) for cook links."""
    if recipe is None:
        return {}
    preserved: dict[str, tuple[UUID, str | None]] = {}
    for ing in recipe.ingredients:
        if (
            ing.link_source == LinkSource.COOK.value
            and ing.product_master_id is not None
        ):
            key = normalize_product_name(str(ing.name))
            if key:
                pname = (
                    str(ing.product_master.canonical_name)
                    if ing.product_master is not None
                    else None
                )
                preserved[key] = (ing.product_master_id, pname)
    return preserved


async def _resolve_preview_ingredients(
    db: AsyncSession,
    ingredients: list[ParsedIngredient],
    *,
    preserved_cook: dict[str, tuple[UUID, str | None]],
) -> tuple[list[RecipeImportIngredientPreview], list[str]]:
    """Resolve exact-key (or preserved cook) links for every parsed ingredient.

    Never creates ``ProductMaster`` rows and never uses fuzzy matching.
    """
    previews: list[RecipeImportIngredientPreview] = []
    unlinked: list[str] = []

    for ing in ingredients:
        product_id: UUID | None = None
        product_name: str | None = None
        link_source: LinkSource | None = None

        norm_key = normalize_product_name(ing.name)
        if norm_key and norm_key in preserved_cook:
            product_id, product_name = preserved_cook[norm_key]
            link_source = LinkSource.COOK
        else:
            matched = await resolve_exact_product_for_names(db, [ing.name])
            if matched is not None:
                product_id = cast(UUID, matched.id)
                product_name = str(matched.canonical_name)
                link_source = LinkSource.EXACT_KEY

        if product_id is None:
            unlinked.append(ing.name)

        previews.append(
            RecipeImportIngredientPreview(
                order=ing.order,
                section_order=ing.section_order,
                name=ing.name,
                amount=ing.amount,
                unit=ing.unit,
                note=ing.note,
                optional=ing.optional,
                product_master_id=product_id,
                product_name=product_name,
                link_source=link_source,
            )
        )

    return previews, unlinked


async def _persist_children(
    db: AsyncSession,
    recipe_id: UUID,
    parsed: ParsedRecipe,
    resolved_ingredients: list[RecipeImportIngredientPreview],
) -> None:
    section_by_order: dict[int, UUID] = {}
    for sec in parsed.sections:
        row = RecipeSection(recipe_id=recipe_id, order=sec.order, name=sec.name)
        db.add(row)
        await db.flush()
        section_by_order[sec.order] = row.id

    for step in parsed.steps:
        section_id = (
            section_by_order.get(step.section_order)
            if step.section_order is not None
            else None
        )
        db.add(
            RecipeStep(
                recipe_id=recipe_id,
                section_id=section_id,
                order=step.order,
                text=step.text,
                timer_min_seconds=step.timer_min_seconds,
                timer_max_seconds=step.timer_max_seconds,
                completion_criterion=step.completion_criterion,
            )
        )

    for ing in resolved_ingredients:
        section_id = (
            section_by_order.get(ing.section_order)
            if ing.section_order is not None
            else None
        )
        db.add(
            RecipeIngredient(
                recipe_id=recipe_id,
                section_id=section_id,
                order=ing.order,
                name=ing.name,
                amount=ing.amount,
                unit=ing.unit,
                note=ing.note,
                optional=ing.optional,
                product_master_id=ing.product_master_id,
                link_source=ing.link_source.value if ing.link_source else None,
            )
        )
    await db.flush()


async def import_recipe(
    db: AsyncSession,
    request: RecipeImportRequest,
    *,
    claim: IdempotencyClaim | None = None,
) -> RecipeImportResult:
    """Parse, link, and (unless ``dry_run``) persist a recipe import in one transaction."""
    if request.format == "howtocook":
        parsed = parse_howtocook_format1(
            request.payload,
            source_url=request.source_url,
            source_hash=request.source_hash,
        )
    elif request.format == "json_ld":
        parsed = parse_json_ld(
            request.payload,
            source_url=request.source_url,
            source_hash=request.source_hash,
        )
    else:
        raise RecipeImportInvalidError(f"Unsupported import format: {request.format!r}")

    existing: Recipe | None = None
    if parsed.source_id:
        existing = await crud_recipe.get_recipe_by_source_id(db, parsed.source_id)

    action: RecipeImportAction
    if existing is None:
        action = "create"
    elif (
        existing.source_hash is not None and existing.source_hash == parsed.source_hash
    ):
        action = "unchanged"
    elif existing.updated_at > existing.created_at and not request.force:
        action = "conflict_edited"
    else:
        action = "update"

    preserved_cook = (
        _preserved_cook_links(existing)
        if action in ("update", "unchanged", "conflict_edited")
        else {}
    )
    resolved_ingredients, unlinked = await _resolve_preview_ingredients(
        db, parsed.ingredients, preserved_cook=preserved_cook
    )

    preview = RecipeImportPreview(
        name=parsed.name,
        description=parsed.description,
        servings=parsed.servings,
        total_time_minutes=parsed.total_time_minutes,
        active_time_minutes=parsed.active_time_minutes,
        difficulty=parsed.difficulty,
        tags=list(parsed.tags),
        source_url=parsed.source_url,
        source_id=parsed.source_id,
        source_hash=parsed.source_hash,
        language=parsed.language,
        sections=[
            RecipeImportSectionPreview(order=s.order, name=s.name)
            for s in parsed.sections
        ],
        steps=[
            RecipeImportStepPreview(
                order=s.order,
                section_order=s.section_order,
                text=s.text,
                timer_min_seconds=s.timer_min_seconds,
                timer_max_seconds=s.timer_max_seconds,
                completion_criterion=s.completion_criterion,
            )
            for s in parsed.steps
        ],
        ingredients=resolved_ingredients,
    )

    if request.dry_run:
        return RecipeImportResult(
            response=RecipeImportResponse(
                action=action,
                dry_run=True,
                recipe=None,
                preview=preview,
                unlinked_ingredients=unlinked,
                warnings=list(parsed.warnings),
            ),
            broadcast_action=None,
        )

    if action == "conflict_edited":
        raise RecipeImportConflictError(
            f"Recipe '{existing.name if existing else parsed.name}' (source_id='{parsed.source_id}') "
            "was edited in Kyokki; re-import with force=true to overwrite."
        )

    if action == "unchanged":
        assert existing is not None
        response = RecipeImportResponse(
            action="unchanged",
            dry_run=False,
            recipe=_recipe_to_response(existing),
            preview=preview,
            unlinked_ingredients=unlinked,
            warnings=list(parsed.warnings),
        )
        if claim is not None:
            await idempotency.remember(db, claim, 200, response.model_dump(mode="json"))
            await db.commit()
        return RecipeImportResult(response=response, broadcast_action=None)

    broadcast_action: Literal["created", "updated"]
    try:
        if action == "create":
            now = datetime.now(UTC)
            recipe = Recipe(
                name=parsed.name,
                description=parsed.description,
                servings=parsed.servings,
                total_time_minutes=parsed.total_time_minutes,
                active_time_minutes=parsed.active_time_minutes,
                difficulty=parsed.difficulty,
                tags=list(parsed.tags),
                source=RecipeSource.IMPORT.value,
                source_url=parsed.source_url,
                source_id=parsed.source_id,
                source_hash=parsed.source_hash,
                language=parsed.language,
                created_at=now,
                updated_at=now,
            )
            db.add(recipe)
            await db.flush()
            await _persist_children(db, recipe.id, parsed, resolved_ingredients)
            recipe_id = recipe.id
            broadcast_action = "created"
        else:
            assert existing is not None
            recipe_obj: Any = existing
            recipe_obj.name = parsed.name
            recipe_obj.description = parsed.description
            recipe_obj.servings = parsed.servings
            recipe_obj.total_time_minutes = parsed.total_time_minutes
            recipe_obj.active_time_minutes = parsed.active_time_minutes
            recipe_obj.difficulty = parsed.difficulty
            recipe_obj.tags = list(parsed.tags)
            recipe_obj.source_url = parsed.source_url
            recipe_obj.source_hash = parsed.source_hash
            recipe_obj.language = parsed.language
            # Keep updated_at == created_at so an automated re-import is not flagged as a manual edit.
            # flag_modified ensures SQLAlchemy writes the explicit value instead of firing onupdate.
            recipe_obj.updated_at = existing.created_at
            flag_modified(existing, "updated_at")

            for ing_row in list(existing.ingredients):
                await db.delete(ing_row)
            for step_row in list(existing.steps):
                await db.delete(step_row)
            for sec_row in list(existing.sections):
                await db.delete(sec_row)
            await db.flush()

            await _persist_children(db, existing.id, parsed, resolved_ingredients)
            recipe_id = existing.id
            broadcast_action = "updated"

        await db.flush()
        db.expire_all()
        loaded = await crud_recipe.get_recipe(db, recipe_id)
        assert loaded is not None

        response = RecipeImportResponse(
            action=action,
            dry_run=False,
            recipe=_recipe_to_response(loaded),
            preview=preview,
            unlinked_ingredients=unlinked,
            warnings=list(parsed.warnings),
        )
        if claim is not None:
            await idempotency.remember(db, claim, 200, response.model_dump(mode="json"))
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    logger.info(
        "recipe_imported",
        extra={
            "recipe_id": str(recipe_id),
            "action": action,
            "format": request.format,
            "source_id": parsed.source_id,
            "unlinked_count": len(unlinked),
        },
    )
    return RecipeImportResult(response=response, broadcast_action=broadcast_action)
