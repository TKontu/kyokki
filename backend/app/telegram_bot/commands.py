"""Slash commands from an allowed chat: the shopping list and "used up" (CL3).

Thin over the services Home Assistant already uses (`services.ha`, `services.product_lookup`,
`services.shopping_generate`, `services.min_stock`), and after each commit it broadcasts and
runs the min-stock check exactly as the HA endpoints do, so the iPad updates live.

Logs the command and its outcome only, never the cook's text.
"""

import re
from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.crud.shopping_list_item import shopping_list_item as crud_shopping
from app.domain.units import canonical_factor
from app.services import ha as ha_service
from app.services import min_stock, shopping_generate
from app.services import stock as stock_service
from app.services.broadcast_helpers import (
    broadcast_inventory_update,
    broadcast_shopping_list_update,
)
from app.services.product_lookup import (
    AmbiguousProduct,
    ProductNotFound,
    product_for_request,
)
from app.telegram_bot import messages
from app.telegram_bot.nl_router import (
    MAX_EXPIRING_DAYS,
    MAX_NL_ITEMS,
    MIN_EXPIRING_DAYS,
    ShoppingAddIntent,
    ShoppingIntent,
)

logger = get_logger(__name__)

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]

#: As many open lines as `/list` shows and numbers (the shopping endpoint's default page).
LIST_LIMIT = 100

#: Maximum rows shown by `/varasto` and `/vanhenevat`.
STOCK_LIST_LIMIT = 20
EXPIRING_LIST_LIMIT = 20

# An amount, optionally with the unit glued on: "2", "0,5", "500g"
_AMOUNT = re.compile(r"^(\d+(?:[.,]\d+)?)([^\W\d_]+)?$")
_NUMBER = re.compile(r"^\d+$")

# Finnish unit aliases normalised to canonical names accepted by ``canonical_factor``
_UNIT_ALIASES: dict[str, str] = {
    "tl": "tsp",
    "rkl": "tbsp",
}

# Finnish slash-command aliases mapped to the canonical English command names
_COMMAND_ALIASES: dict[str, str] = {
    "/lista": "/list",
    "/lisaa": "/add",
    "/lisää": "/add",
    "/ostettu": "/bought",
    "/kaytetty": "/used",
    "/käytetty": "/used",
    "/varasto": "/stock",
    "/onko": "/stock",
    "/vanhenevat": "/expiring",
    "/vanhenee": "/expiring",
    "/peru": "/undo",
    "/peruuta": "/undo",
    "/ohje": "/help",
}


class UnknownUnit(ValueError):
    def __init__(self, unit: str) -> None:
        super().__init__(f"Unknown unit: {unit!r}")
        self.unit = unit


@dataclass(frozen=True)
class NameAmount:
    """``<name> [amount] [unit]`` from a command's arguments."""

    name: str
    amount: Decimal | None = None
    unit: str | None = None


def parse_name_amount(args: str) -> NameAmount:
    """Split ``oat milk 2 l``, ``flour 500g`` or ``eggs 6`` into name, amount and unit.

    Raises:
        UnknownUnit: An amount is followed by a word that is not a known unit.
    """
    tokens = args.split()
    if len(tokens) >= 2 and (match := _AMOUNT.match(tokens[-1])):
        name, amount, unit = tokens[:-1], match.group(1), match.group(2)
    elif (
        len(tokens) >= 3
        and (match := _AMOUNT.match(tokens[-2]))
        and match.group(2) is None
        and tokens[-1].isalpha()
    ):
        name, amount, unit = tokens[:-2], tokens[-2], tokens[-1]
    else:
        return NameAmount(name=" ".join(tokens))

    if unit is not None:
        normalized_unit = _UNIT_ALIASES.get(unit.strip().lower(), unit)
        try:
            canonical_factor(normalized_unit)
        except ValueError:
            raise UnknownUnit(unit) from None
        unit = normalized_unit
    try:
        value = Decimal(amount.replace(",", "."))
    except InvalidOperation:  # pragma: no cover - the pattern only admits numbers
        return NameAmount(name=" ".join(tokens))
    return NameAmount(name=" ".join(name), amount=value, unit=unit)


@dataclass
class _LastList:
    """What a chat's last `/list` showed, so `/bought <n>` means the line the cook saw."""

    ids: list[UUID]
    names: list[str]
    ticked: set[UUID] = field(default_factory=set)

    def still_open(self) -> list[UUID]:
        return [item_id for item_id in self.ids if item_id not in self.ticked]


@dataclass(frozen=True)
class _UndoItem:
    item_id: UUID
    name: str


@dataclass(frozen=True)
class _LastUndo:
    """Last mutating plain-message shopping action for one chat, reversible via /peru."""

    kind: Literal["add", "bought"]
    items: tuple[_UndoItem, ...]


@dataclass(frozen=True)
class _Reply:
    text: str
    outcome: str


class Commands:
    """Answers slash commands and classified plain-text shopping intents.

    Keeps each chat's last `/list` and last plain-message undo entry in memory only.
    """

    def __init__(self, session_factory: SessionFactory):
        self.session_factory = session_factory
        self._last_lists: dict[int, _LastList] = {}
        self._last_undos: dict[int, _LastUndo] = {}

    async def handle(self, chat_id: int, text: str) -> str:
        head, _, args = text.strip().partition(" ")
        command = head.split("@", 1)[0].lower()
        canonical = _COMMAND_ALIASES.get(command, command)
        args = args.strip()
        if canonical == "/list":
            reply = await self._list(chat_id)
        elif canonical == "/add":
            reply = await self._add(args)
        elif canonical == "/bought":
            reply = await self._bought(chat_id, args)
        elif canonical == "/used":
            reply = await self._used(args)
        elif canonical == "/stock":
            reply = await self._stock(args)
        elif canonical == "/expiring":
            reply = await self._expiring(args)
        elif canonical == "/undo":
            reply = await self._undo(chat_id)
        elif canonical in ("/help", "/start"):
            reply = _Reply(messages.help_text(), "help")
        else:
            reply = _Reply(messages.help_text(), "unknown_command")
        logger.info(
            "Telegram command",
            extra={
                "command": command if reply.outcome != "unknown_command" else "unknown",
                "outcome": reply.outcome,
            },
        )
        return reply.text

    async def handle_plain(self, chat_id: int, intent: ShoppingIntent) -> str:
        """Execute a validated plain-text shopping intent with Finnish feedback and undo."""
        if intent.action == "list":
            listed = await self._list(chat_id)
            reply = _Reply(
                messages.plain_action_reply(
                    messages.understood_list_text(), [listed.text], can_undo=False
                ),
                listed.outcome,
            )
        elif intent.action == "add":
            reply = await self._plain_add(chat_id, intent.items)
        elif intent.action == "bought":
            reply = await self._plain_bought(chat_id, intent.targets)
        elif intent.action == "undo":
            reply = await self._undo(chat_id)
        elif intent.action == "stock":
            stock_reply = await self._stock(intent.query or "")
            reply = _Reply(
                messages.plain_action_reply(
                    messages.understood_stock_text(intent.query),
                    [stock_reply.text],
                    can_undo=False,
                ),
                stock_reply.outcome,
            )
        elif intent.action == "expiring":
            expiring_reply = await self._expiring_days(intent.days)
            reply = _Reply(
                messages.plain_action_reply(
                    messages.understood_expiring_text(intent.days),
                    [expiring_reply.text],
                    can_undo=False,
                ),
                expiring_reply.outcome,
            )
        else:
            reply = _Reply(messages.nl_unclear_text(), "unclear")
        logger.info(
            "Telegram plain message",
            extra={"action": intent.action, "outcome": reply.outcome},
        )
        return reply.text

    async def _list(self, chat_id: int) -> _Reply:
        async with self.session_factory() as db:
            rows: list[Any] = await crud_shopping.get_all(db, limit=LIST_LIMIT)
            self._last_lists[chat_id] = _LastList(
                ids=[row.id for row in rows], names=[str(row.name) for row in rows]
            )
            if not rows:
                return _Reply(messages.list_empty_text(), "empty")
            return _Reply(messages.shopping_list_text(rows), "listed")

    async def _add(self, args: str) -> _Reply:
        try:
            parsed = parse_name_amount(args)
        except UnknownUnit as exc:
            return _Reply(messages.unknown_unit_text(exc.unit), "unknown_unit")
        if not parsed.name or (parsed.amount is not None and parsed.amount <= 0):
            return _Reply(messages.add_usage_text(), "usage")

        async with self.session_factory() as db:
            product: Any
            try:
                product = await product_for_request(
                    db, name=parsed.name, product_id=None
                )
            except (ProductNotFound, AmbiguousProduct):
                # Unresolved or ambiguous: a free-text line, which a restock does not tick off
                product = None
            unit = parsed.unit or (str(product.default_unit) if product else "pcs")
            name = str(product.canonical_name) if product else parsed.name
            item_in = ha_service.shopping_add_item(
                name, parsed.amount or Decimal(1), unit
            )
            if product is not None:
                item_in = item_in.model_copy(update={"product_master_id": product.id})
            item: Any = await shopping_generate.create_item(db, item_in)
            snapshot = dict(
                shopping_list_item_id=item.id,
                name=item.name,
                quantity=item.quantity,
                unit=item.unit,
                priority=item.priority,
            )

        await broadcast_shopping_list_update(
            action="created", is_purchased=False, **snapshot
        )
        return _Reply(
            messages.added_text(
                str(snapshot["name"]),
                Decimal(snapshot["quantity"]),
                str(snapshot["unit"]),
                linked=product is not None,
            ),
            "linked" if product is not None else "free_text",
        )

    async def _bought(self, chat_id: int, args: str) -> _Reply:
        if not args:
            return _Reply(messages.bought_usage_text(), "usage")
        if _NUMBER.match(args):
            reply, _ = await self._bought_number_with_item(chat_id, int(args))
            return reply
        reply, _ = await self._bought_name_with_item(chat_id, args)
        return reply

    async def _used(self, args: str) -> _Reply:
        try:
            parsed = parse_name_amount(args)
        except UnknownUnit as exc:
            return _Reply(messages.unknown_unit_text(exc.unit), "unknown_unit")
        if not parsed.name or (parsed.amount is not None and parsed.amount <= 0):
            return _Reply(messages.used_usage_text(), "usage")

        async with self.session_factory() as db:
            amount, unit = parsed.amount, parsed.unit
            if amount is None or unit is None:
                product: Any
                try:
                    product = await product_for_request(
                        db, name=parsed.name, product_id=None
                    )
                except ProductNotFound:
                    return _Reply(messages.not_found_text(parsed.name), "not_found")
                except AmbiguousProduct as exc:
                    return _ambiguous(parsed.name, exc)
                if amount is None:
                    if product.unit_type != "count":
                        return _Reply(
                            messages.used_needs_amount_text(
                                str(product.canonical_name), str(product.default_unit)
                            ),
                            "needs_amount",
                        )
                    amount, unit = Decimal(1), "pcs"
                unit = unit or str(product.default_unit)

            try:
                response, result = await ha_service.consume_by_name(
                    db, parsed.name, amount, unit
                )
            except ProductNotFound:
                return _Reply(messages.not_found_text(parsed.name), "not_found")
            except AmbiguousProduct as exc:
                return _ambiguous(parsed.name, exc)
            except stock_service.InsufficientStock as exc:
                return _Reply(
                    messages.insufficient_text(parsed.name, exc.available, exc.unit),
                    "insufficient",
                )
            except (stock_service.InvalidConsume, ValidationError) as exc:
                return _Reply(messages.invalid_consume_text(str(exc)), "invalid")

            # Committed: broadcast and check the minimum, as `POST /api/ha/consume` does
            for used in result.consumed:
                await broadcast_inventory_update(
                    inventory_item_id=used.item_id,
                    action="consumed",
                    current_quantity=Decimal(used.remaining),
                    status=used.status,
                    product_name=result.product_name,
                )
            await min_stock.after_stock_decrease(db, result.product_id)

        return _Reply(
            messages.used_text(
                response.item.name,
                response.item.quantity_before,
                response.item.quantity_after,
                result.unit,
            ),
            "consumed",
        )

    async def _stock(self, args: str) -> _Reply:
        query = args.strip()
        async with self.session_factory() as db:
            if query:
                product: Any
                try:
                    product = await product_for_request(db, name=query, product_id=None)
                except ProductNotFound:
                    return _Reply(messages.stock_not_found_text(query), "not_found")
                except AmbiguousProduct as exc:
                    return _ambiguous(query, exc)
                rows = [
                    row
                    for row in await stock_service.stock_summary(db)
                    if row.product_id == product.id
                ]
                if not rows:
                    return _Reply(
                        messages.stock_product_empty_text(str(product.canonical_name)),
                        "empty",
                    )
                return _Reply(
                    messages.stock_product_text(str(product.canonical_name), rows),
                    "found",
                )

            rows = await stock_service.stock_summary(db)
            if not rows:
                return _Reply(messages.stock_empty_text(), "empty")
            return _Reply(
                messages.stock_summary_text(rows, limit=STOCK_LIST_LIMIT),
                "listed",
            )

    async def _expiring(self, args: str) -> _Reply:
        raw = args.strip()
        if not raw:
            return await self._expiring_days(None)
        try:
            days = int(raw)
        except ValueError:
            return _Reply(messages.expiring_usage_text(), "usage")
        if not MIN_EXPIRING_DAYS <= days <= MAX_EXPIRING_DAYS:
            return _Reply(messages.expiring_usage_text(), "usage")
        return await self._expiring_days(days)

    async def _expiring_days(self, days: int | None) -> _Reply:
        window = stock_service.EXPIRING_WITHIN_DAYS if days is None else days
        if not MIN_EXPIRING_DAYS <= window <= MAX_EXPIRING_DAYS:
            return _Reply(messages.expiring_usage_text(), "usage")
        async with self.session_factory() as db:
            result = await ha_service.expiring(
                db, days=window, limit=EXPIRING_LIST_LIMIT
            )
            if not result.items:
                return _Reply(messages.expiring_empty_text(window), "empty")
            return _Reply(
                messages.expiring_list_text(result.items, days=window),
                "listed",
            )

    async def _plain_add(
        self, chat_id: int, items: Sequence[ShoppingAddIntent]
    ) -> _Reply:
        bounded = items[:MAX_NL_ITEMS]
        if not bounded:
            return _Reply(messages.nl_unclear_text(), "unclear")

        understood_parts: list[tuple[str, Decimal | None, str | None]] = []
        outcome_lines: list[str] = []
        created_items: list[_UndoItem] = []

        for entry in bounded:
            amount = Decimal(str(entry.amount)) if entry.amount is not None else None
            understood_parts.append((entry.name, amount, entry.unit))
            async with self.session_factory() as db:
                product: Any
                try:
                    product = await product_for_request(
                        db, name=entry.name, product_id=None
                    )
                except (ProductNotFound, AmbiguousProduct):
                    product = None
                unit = entry.unit or (str(product.default_unit) if product else "pcs")
                name = str(product.canonical_name) if product else entry.name
                item_in = ha_service.shopping_add_item(name, amount or Decimal(1), unit)
                if product is not None:
                    item_in = item_in.model_copy(
                        update={"product_master_id": product.id}
                    )
                created: Any = await shopping_generate.create_item(db, item_in)
                snapshot = dict(
                    shopping_list_item_id=created.id,
                    name=created.name,
                    quantity=created.quantity,
                    unit=created.unit,
                    priority=created.priority,
                )

            await broadcast_shopping_list_update(
                action="created", is_purchased=False, **snapshot
            )
            created_items.append(
                _UndoItem(
                    item_id=snapshot["shopping_list_item_id"],
                    name=str(snapshot["name"]),
                )
            )
            outcome_lines.append(
                messages.added_text(
                    str(snapshot["name"]),
                    Decimal(snapshot["quantity"]),
                    str(snapshot["unit"]),
                    linked=product is not None,
                )
            )

        self._last_undos[chat_id] = _LastUndo(kind="add", items=tuple(created_items))
        return _Reply(
            messages.plain_action_reply(
                messages.understood_add_text(understood_parts),
                outcome_lines,
                can_undo=True,
            ),
            "added",
        )

    async def _plain_bought(self, chat_id: int, targets: Sequence[str]) -> _Reply:
        bounded = targets[:MAX_NL_ITEMS]
        if not bounded:
            return _Reply(messages.nl_unclear_text(), "unclear")

        outcome_lines: list[str] = []
        ticked_items: list[_UndoItem] = []

        for target in bounded:
            if _NUMBER.match(target):
                reply, ticked = await self._bought_number_with_item(
                    chat_id, int(target)
                )
            else:
                reply, ticked = await self._bought_name_with_item(chat_id, target)
            outcome_lines.append(reply.text)
            if ticked is not None:
                ticked_items.append(ticked)

        if ticked_items:
            self._last_undos[chat_id] = _LastUndo(
                kind="bought", items=tuple(ticked_items)
            )
        return _Reply(
            messages.plain_action_reply(
                messages.understood_bought_text(bounded),
                outcome_lines,
                can_undo=bool(ticked_items),
            ),
            "ticked" if ticked_items else "no_match",
        )

    async def _bought_number_with_item(
        self, chat_id: int, number: int
    ) -> tuple[_Reply, _UndoItem | None]:
        last = self._last_lists.get(chat_id)
        if last is None:
            return _Reply(messages.list_changed_text(), "no_list"), None
        if not 1 <= number <= len(last.ids):
            return (
                _Reply(
                    messages.no_such_number_text(number, len(last.ids)), "out_of_range"
                ),
                None,
            )
        target = last.ids[number - 1]
        if target in last.ticked:
            return _Reply(messages.bought_text(last.names[number - 1]), "already"), None

        async with self.session_factory() as db:
            rows: list[Any] = await crud_shopping.get_all(db, limit=LIST_LIMIT)
            if [row.id for row in rows] != last.still_open():
                return _Reply(messages.list_changed_text(), "stale"), None
            return await self._tick_with_item(db, chat_id, target)

    async def _bought_name_with_item(
        self, chat_id: int, name: str
    ) -> tuple[_Reply, _UndoItem | None]:
        async with self.session_factory() as db:
            rows: list[Any] = await crud_shopping.get_all(db, limit=LIST_LIMIT)
            matches = _match_open_rows(rows, name)
            if not matches:
                return _Reply(messages.bought_not_found_text(name), "not_found"), None
            if len(matches) > 1:
                return (
                    _Reply(
                        messages.bought_ambiguous_text(
                            [str(row.name) for row in matches]
                        ),
                        "ambiguous",
                    ),
                    None,
                )
            return await self._tick_with_item(db, chat_id, matches[0].id)

    async def _tick_with_item(
        self, db: AsyncSession, chat_id: int, item_id: UUID
    ) -> tuple[_Reply, _UndoItem | None]:
        item: Any = await shopping_generate.mark_purchased(db, item_id, purchased=True)
        if item is None:
            return _Reply(messages.list_changed_text(), "gone"), None
        last = self._last_lists.get(chat_id)
        if last is not None and item_id in last.ids:
            last.ticked.add(item_id)
        await broadcast_shopping_list_update(
            shopping_list_item_id=item.id,
            action="purchased",
            name=item.name,
            quantity=item.quantity,
            unit=item.unit,
            priority=item.priority,
            is_purchased=item.is_purchased,
        )
        return (
            _Reply(messages.bought_text(str(item.name)), "ticked"),
            _UndoItem(item_id=item.id, name=str(item.name)),
        )

    async def _undo(self, chat_id: int) -> _Reply:
        last = self._last_undos.pop(chat_id, None)
        if last is None:
            return _Reply(messages.nothing_to_undo_text(), "nothing_to_undo")

        undone_names: list[str] = []
        if last.kind == "add":
            for entry in last.items:
                snapshot: dict[str, Any] | None = None
                async with self.session_factory() as db:
                    item: Any = await crud_shopping.get(db, id=entry.item_id)
                    if item is None:
                        continue
                    snapshot = dict(
                        shopping_list_item_id=item.id,
                        name=item.name,
                        quantity=item.quantity,
                        unit=item.unit,
                        priority=item.priority,
                    )
                    await db.delete(item)
                    await db.commit()
                if snapshot is not None:
                    await broadcast_shopping_list_update(
                        action="deleted", is_purchased=None, **snapshot
                    )
                    undone_names.append(str(snapshot["name"]))
            if not undone_names:
                return _Reply(messages.nothing_to_undo_text(), "already_gone")
            return _Reply(messages.undone_add_text(undone_names), "undone_add")

        for entry in last.items:
            snapshot = None
            async with self.session_factory() as db:
                item = await shopping_generate.mark_purchased(
                    db, entry.item_id, purchased=False
                )
                if item is None:
                    continue
                snapshot = dict(
                    shopping_list_item_id=item.id,
                    name=item.name,
                    quantity=item.quantity,
                    unit=item.unit,
                    priority=item.priority,
                )
            if snapshot is not None:
                last_list = self._last_lists.get(chat_id)
                if last_list is not None:
                    last_list.ticked.discard(entry.item_id)
                await broadcast_shopping_list_update(
                    action="purchased", is_purchased=False, **snapshot
                )
                undone_names.append(str(snapshot["name"]))
        if not undone_names:
            return _Reply(messages.nothing_to_undo_text(), "already_gone")
        return _Reply(messages.undone_bought_text(undone_names), "undone_bought")


def _row_match_names(row: Any) -> list[str]:
    names = [str(row.name)]
    product = getattr(row, "product_master", None)
    if product is not None:
        canonical = getattr(product, "canonical_name", None)
        if isinstance(canonical, str) and canonical.strip():
            names.append(canonical)
        display_names = getattr(product, "display_names", None)
        if isinstance(display_names, dict):
            for value in display_names.values():
                if isinstance(value, str) and value.strip():
                    names.append(value)
    return names


def _match_open_rows(rows: Sequence[Any], target: str) -> list[Any]:
    """Match an open shopping row by exact or substring name, including linked product names."""
    key = target.strip().casefold()
    if not key:
        return []
    exact = [
        row
        for row in rows
        if any(candidate.casefold() == key for candidate in _row_match_names(row))
    ]
    if exact:
        return exact
    return [
        row
        for row in rows
        if any(key in candidate.casefold() for candidate in _row_match_names(row))
    ]


def _ambiguous(name: str, exc: AmbiguousProduct) -> _Reply:
    return _Reply(
        messages.ambiguous_text(name, [candidate.name for candidate in exc.candidates]),
        "ambiguous",
    )
