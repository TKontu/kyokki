"""Natural-language shopping intent classifier for plain Finnish Telegram messages (MS2).

Uses the local LLM gateway via ``services.llm_http.post_chat`` with a strict JSON schema
to map a plain-text message onto one of the existing shopping actions (``list``, ``add``,
``bought``, ``undo``) or ``unclear``. Never mutates state and never logs the user's raw
message text at INFO.
"""

from __future__ import annotations

import json
import math
from collections.abc import Awaitable, Callable
from typing import Any, Literal

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from app.core.config import settings
from app.core.logging import get_logger
from app.domain.units import canonical_factor
from app.services import gpuqueue
from app.services.llm_extractor import LLMExtractionError, extract_json_object
from app.services.llm_http import LLMAuthError, post_chat

logger = get_logger(__name__)

#: Hard ceiling on items or targets extracted from a single plain-text message.
MAX_NL_ITEMS = 20

#: Bounded per-call timeout (seconds) for one NL classification request.
NL_TIMEOUT_SECONDS = 45.0

#: Output token cap (leaves room for brief reasoning tokens on reasoning models).
NL_MAX_TOKENS = 1024

_UNIT_ALIASES: dict[str, str] = {
    "tl": "tsp",
    "rkl": "tbsp",
    "kpl": "pcs",
}

SYSTEM_PROMPT = """Olet suomenkielisen keittiön ostoslistabotin luokittelija.
Päättele käyttäjän viestistä YKSI seuraavista toiminnoista ja vastaa VAIN JSON-oliolla:

- "list": käyttäjä kysyy mitä kauppalistalla / ostoslistalla on (esim. "mitä kauppalistalla on?", "näytä ostoslista").
- "add": käyttäjä haluaa lisätä yhden tai useamman tuotteen ostoslistalle (esim. "lisää maitoa ja leipää", "laita listalle 2 l maitoa ja 500 g jauhoja").
  - Normalisoi jokaisen tuotteen nimi suomen perusmuotoon (nominatiivi, esim. "maitoa" -> "maito", "leipää" -> "leipä", "kananmunia" -> "kananmuna", "jauhoja" -> "jauho").
  - Anna "amount" (positiivinen luku) ja "unit" (vain jokin näistä: l, dl, cl, ml, g, kg, kpl, pcs, tl, tsp, rkl, tbsp) vain jos käyttäjä mainitsi ne; muuten null.
- "bought": käyttäjä kertoo ostaneensa yhden tai useamman tuotteen listalta (esim. "ostin maidon", "ostin maidon ja leivän", "ostin numeron 2").
  - Normalisoi nimet suomen perusmuotoon (esim. "maidon" -> "maito", "leivän" -> "leipä") tai säilytä rivinumero merkkijonona (esim. "2").
- "undo": käyttäjä haluaa perua edellisen ostoslistamuutoksen (esim. "peru", "peruuta edellinen", "eiku peru").
- "unclear": viesti on epäselvä, ei koske ostoslistaa, kysyy varastotilannetta tai ei sovi turvallisesti yllä oleviin toimintoihin.

Älä keksi tuotteita, joita käyttäjä ei maininnut. Kun olet epävarma, valitse "unclear".
"""


class NLClassifierUnavailable(RuntimeError):
    """The LLM gateway could not be reached or rejected the classification request."""


class ShoppingAddIntent(BaseModel):
    """One item to add to the shopping list from a plain-text message."""

    model_config = ConfigDict(extra="forbid")

    name: str
    amount: float | None = None
    unit: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Item name must be a string")
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Item name must not be empty")
        return cleaned

    @field_validator("amount", mode="before")
    @classmethod
    def _check_amount(cls, value: Any) -> float | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError("Amount must be a number")
        number = float(value)
        if not math.isfinite(number) or number <= 0:
            raise ValueError("Amount must be a positive finite number")
        return number

    @field_validator("unit", mode="before")
    @classmethod
    def _clean_unit(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        normalized = _UNIT_ALIASES.get(cleaned, cleaned)
        try:
            canonical_factor(normalized)
        except ValueError:
            return None
        return normalized


class ShoppingIntent(BaseModel):
    """Validated shopping intent returned by the NL classifier."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["list", "add", "bought", "undo", "unclear"]
    items: list[ShoppingAddIntent] = Field(default_factory=list)
    targets: list[str] = Field(default_factory=list)
    reason: str | None = None

    @field_validator("targets", mode="before")
    @classmethod
    def _clean_targets(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("targets must be a list")
        cleaned: list[str] = []
        for entry in value:
            if not isinstance(entry, str):
                raise ValueError("Each target must be a string")
            item = " ".join(entry.split())
            if item:
                cleaned.append(item)
        return cleaned

    @model_validator(mode="after")
    def _validate_action_payload(self) -> ShoppingIntent:
        if self.action == "add":
            if not self.items or len(self.items) > MAX_NL_ITEMS:
                raise ValueError(
                    f"add action requires between 1 and {MAX_NL_ITEMS} items"
                )
            self.targets = []
        elif self.action == "bought":
            if not self.targets or len(self.targets) > MAX_NL_ITEMS:
                raise ValueError(
                    f"bought action requires between 1 and {MAX_NL_ITEMS} targets"
                )
            self.items = []
        else:
            self.items = []
            self.targets = []
        return self


NLClassifier = Callable[[str], Awaitable[ShoppingIntent]]


def build_response_schema() -> dict[str, Any]:
    """Strict JSON schema for OpenAI-compatible ``response_format``."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["action", "items", "targets", "reason"],
        "properties": {
            "action": {
                "type": "string",
                "enum": ["list", "add", "bought", "undo", "unclear"],
            },
            "items": {
                "type": "array",
                "maxItems": MAX_NL_ITEMS,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["name", "amount", "unit"],
                    "properties": {
                        "name": {"type": "string"},
                        "amount": {"type": ["number", "null"]},
                        "unit": {"type": ["string", "null"]},
                    },
                },
            },
            "targets": {
                "type": "array",
                "maxItems": MAX_NL_ITEMS,
                "items": {"type": "string"},
            },
            "reason": {"type": ["string", "null"]},
        },
    }


def build_payload(text: str) -> dict[str, Any]:
    """Build the chat-completions request payload for ``post_chat``."""
    payload: dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "max_tokens": NL_MAX_TOKENS,
        "temperature": 0.0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "shopping_intent",
                "schema": build_response_schema(),
                "strict": True,
            },
        },
    }
    if settings.LLM_REASONING_STRENGTH:
        payload["chat_template_kwargs"] = {
            "reasoning_strength": settings.LLM_REASONING_STRENGTH
        }
    return payload


def parse_intent(content: str) -> ShoppingIntent:
    """Parse and strictly validate LLM output; malformed output maps safely to ``unclear``."""
    try:
        data = extract_json_object(content)
    except LLMExtractionError:
        logger.warning("Telegram NL response was not a valid JSON object")
        return ShoppingIntent(action="unclear", reason="invalid_json")

    try:
        return ShoppingIntent.model_validate(data)
    except ValidationError:
        logger.warning("Telegram NL response failed schema validation")
        return ShoppingIntent(action="unclear", reason="invalid_schema")


async def classify_shopping_message(
    text: str,
    *,
    budget: float = NL_TIMEOUT_SECONDS,
) -> ShoppingIntent:
    """Classify one plain-text Finnish message via ``services.llm_http.post_chat``.

    Raises:
        NLClassifierUnavailable: The LLM gateway could not be reached, timed out,
            rejected auth, or the GPU queue refused/timed out.
    """
    payload = build_payload(text)
    response: httpx.Response | None = None
    try:
        async with httpx.AsyncClient(timeout=budget) as client:
            response = await post_chat(client, payload, budget=budget)
            response.raise_for_status()
            body = response.json()
    except LLMAuthError as exc:
        logger.warning("Telegram NL gateway authentication failed")
        raise NLClassifierUnavailable(str(exc)) from exc
    except gpuqueue.GpuQueueError as exc:
        logger.warning(
            "Telegram NL gateway unavailable due to GPU queue",
            extra={"error_type": type(exc).__name__},
        )
        raise NLClassifierUnavailable(str(exc)) from exc
    except httpx.HTTPError as exc:
        logger.warning(
            "Telegram NL gateway request failed",
            extra={"error_type": type(exc).__name__},
        )
        raise NLClassifierUnavailable(str(exc)) from exc
    except (json.JSONDecodeError, ValueError) as exc:
        if response is None:
            logger.warning("Telegram NL gateway request could not be built")
            raise NLClassifierUnavailable(str(exc)) from exc
        logger.warning("Telegram NL gateway returned non-JSON HTTP body")
        return ShoppingIntent(action="unclear", reason="invalid_http_json")

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        logger.warning("Telegram NL response had no message content")
        return ShoppingIntent(action="unclear", reason="missing_content")

    if not isinstance(content, str) or not content.strip():
        return ShoppingIntent(action="unclear", reason="empty_content")

    intent = parse_intent(content)
    logger.info(
        "Telegram NL classified",
        extra={
            "action": intent.action,
            "item_count": len(intent.items),
            "target_count": len(intent.targets),
        },
    )
    return intent
