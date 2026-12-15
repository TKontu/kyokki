"""How much the receipt review asked of the cook, and how often it proposed right (RV0).

Reads every stored receipt and prints, in this order: the totals, the printed names that
most often asked or were corrected, and one block per receipt. Read-only: the database
itself is told to refuse writes for the length of the run.

    python -m scripts.report_review_effort
    python -m scripts.report_review_effort --batch-size 20

The output holds printed receipt names, which are household data: keep it out of the
repository and out of pull requests.

Three groups are counted apart, because they recorded different things:

- `now`: confirmed under exact keys (CL8 L1, #207). Each item says how it joined.
- `before`: confirmed earlier. Nothing says how an item joined, so a line only tells
  whether its item is on the proposed product.
- `waiting`: read, not confirmed. Proposals only.

A line whose outcome the stored data does not settle is `unclassified`, with the reason.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter, defaultdict
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Any, get_args
from uuid import UUID

from sqlalchemy import Text, cast, select, text, tuple_
from sqlalchemy.dialects.postgresql import ARRAY, array
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as app_session
from app.domain.product_names import normalize_product_name
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.product_reassignment import ProductReassignment
from app.models.receipt import Receipt
from app.schemas.receipt import ReceiptStatus, SuggestionReason, served_identity
from app.services.matching_service import normalize_receipt_name

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]

BATCH_SIZE = 50
TOP_NAMES = 20

KEY = "exact key"
NONE = "none"
NOT_RECORDED = "not recorded"
REASONS: tuple[str, ...] = get_args(SuggestionReason)
PROPOSALS = (KEY, *REASONS, NONE, NOT_RECORDED)

UNCLASSIFIED = "unclassified"
OUTCOMES = {
    "now": (
        "kept",
        "accepted",
        "same_name",
        "picked",
        "changed",
        "new",
        "skipped",
        UNCLASSIFIED,
    ),
    "before": ("kept", "other", "skipped", UNCLASSIFIED),
    "waiting": ("waiting",),
}
TITLES = {
    "now": "Confirmed under exact keys (since #207)",
    "before": "Confirmed before #207 (how an item joined was not recorded)",
    "waiting": "Read, waiting for the cook",
}


@dataclass
class Tally:
    """Counts for one receipt, or for a whole group of them."""

    lines: Counter[tuple[str, str]] = field(default_factory=Counter)
    # Of `lines`, those with an item split off to another product later
    moved: Counter[tuple[str, str]] = field(default_factory=Counter)
    unclassified: Counter[str] = field(default_factory=Counter)  # by reason
    receipts: int = 0
    taps: int = 0
    duplicates: int = 0
    by_hand: int = 0
    household: int = 0
    unreadable: int = 0

    def add(self, other: Tally) -> None:
        self.lines.update(other.lines)
        self.moved.update(other.moved)
        self.unclassified.update(other.unclassified)
        self.receipts += other.receipts
        self.taps += other.taps
        self.duplicates += other.duplicates
        self.by_hand += other.by_hand
        self.household += other.household
        self.unreadable += other.unreadable

    def count(self, *, proposal: str | None = None, outcome: str | None = None) -> int:
        return sum(
            n
            for (p, o), n in self.lines.items()
            if proposal in (None, p) and outcome in (None, o)
        )


@dataclass
class NameStats:
    """One printed name, over every confirmed receipt."""

    lines: int = 0  # times it asked or was corrected
    asked: int = 0
    corrected: int = 0
    before: int = 0  # how many of `lines` are on receipts from before #207
    pairs: Counter[tuple[str, str]] = field(default_factory=Counter)


@dataclass
class Report:
    totals: dict[str, Tally] = field(
        default_factory=lambda: {basis: Tally() for basis in OUTCOMES}
    )
    receipts: list[tuple[str, str, Tally]] = field(default_factory=list)
    names: dict[str, NameStats] = field(default_factory=lambda: defaultdict(NameStats))
    not_read: int = 0  # queued, processing or failed
    no_lines: int = 0

    def top_names(self, limit: int = TOP_NAMES) -> list[tuple[str, NameStats]]:
        ranked = sorted(
            self.names.items(), key=lambda kv: (-kv[1].lines, -kv[1].corrected, kv[0])
        )
        return ranked[:limit]


@dataclass(frozen=True)
class _Item:
    """A stocked item, with the product confirm put it on."""

    index: int | None
    text: str | None
    join_source: str | None
    join_key: str | None
    product_name: str  # the product it is on today
    original_id: str | None  # None: that product is gone
    moved: bool  # a split moved it since


@dataclass(frozen=True)
class _Proposal:
    kind: str
    product_id: str | None = None
    product_name: str | None = None


def _proposal(line: dict[str, Any]) -> _Proposal:
    """What the review screen was served for this line."""
    served = served_identity(line)
    suggestion = served.suggestion
    if suggestion:
        reason = str(suggestion.get("reason"))
        kind = reason if reason in REASONS else NOT_RECORDED
        product_id, name = suggestion.get("product_id"), suggestion.get("product_name")
    elif served.product_id:
        kind = KEY if served.match_source in ("alias", "name") else NOT_RECORDED
        product_id, name = served.product_id, served.product_name
    else:
        return _Proposal(NONE)
    if not isinstance(line.get("resolution"), dict):
        # Before H12 a product could come from a similarity score; which is not stored
        kind = NOT_RECORDED
    return _Proposal(kind, str(product_id) if product_id else None, name)


def _starts_ticked(line: dict[str, Any], proposal: _Proposal) -> bool:
    """Whether the review row starts included (`initialRow` in the receipt page, RV2)."""
    return proposal.product_id is not None or bool(line.get("category"))


def _outcome_now(
    line: dict[str, Any], proposal: _Proposal, item: _Item
) -> tuple[str, str | None]:
    """(outcome, why unclassified), from the join the item recorded."""
    source = item.join_source
    if source == "created":
        return "new", None
    if source == "cook_pick":
        if (
            proposal.kind != KEY
            and proposal.product_id is not None
            and proposal.product_id == item.original_id
        ):
            return "picked", None  # cook explicitly picked the suggested product (RV5)
        return "changed", None
    if source == "name":
        return ("kept", None) if proposal.kind == KEY else ("same_name", None)
    fits = {
        "alias": ("kept", proposal.kind == KEY),
        "accepted_suggestion": ("accepted", proposal.kind not in (KEY, NONE)),
    }
    if source in fits:
        outcome, ok = fits[source]
        if ok:
            return outcome, None
        return (
            UNCLASSIFIED,
            f"item joined as '{source}', which does not fit the proposal",
        )
    if source is None:
        return UNCLASSIFIED, "item does not say how it joined"
    return UNCLASSIFIED, f"item joined as '{source}'"


def _outcome_before(
    proposal: _Proposal, item: _Item, products: set[str]
) -> tuple[str, str | None]:
    """(outcome, why unclassified), from which product the item is on."""
    if proposal.product_id is None:
        return (
            UNCLASSIFIED,
            "nothing was proposed, and how it was stocked is not recorded",
        )
    if item.original_id is None:
        return UNCLASSIFIED, "the product it was stocked on is gone"
    if item.original_id == proposal.product_id:
        return "kept", None
    if proposal.product_id not in products:
        return UNCLASSIFIED, "the proposed product is gone (merged or deleted)"
    return "other", None


def _needed_tap(
    line: dict[str, Any], proposal: _Proposal, outcome: str, items: Sequence[_Item]
) -> bool:
    """Whether the cook must have touched the row for it to end up this way (RV5)."""
    ticked = _starts_ticked(line, proposal)
    if outcome == "skipped":
        return ticked
    if outcome in ("picked", "changed") or not ticked:
        return True
    if outcome not in ("new", "same_name"):
        return False
    default = normalize_product_name(line.get("generic_name") or line.get("name"))
    # A pre-selected product (exact key or suggestion) had to be detached; a typed name
    # differs from the served default.
    return proposal.kind != NONE or any(
        i.join_key not in (None, default) for i in items
    )


class _ReceiptReader:
    """Classifies the lines of one receipt into a tally and the per-name statistics."""

    def __init__(
        self,
        basis: str,
        lines: list[Any],
        items: Sequence[_Item],
        products: set[str],
        names: dict[str, NameStats],
    ):
        self.basis = basis
        self.lines = lines
        self.products = products
        self.names = names
        self.tally = Tally(receipts=1)
        self.by_index: dict[int, list[_Item]] = defaultdict(list)
        for item in items:
            if item.index is None:
                self.tally.by_hand += 1
            else:
                self.by_index[item.index].append(item)
        # Confirm has marked the lines it stocked since 2026-10-01. Without any mark on an
        # older receipt, a line with no item was skipped, or its item was deleted.
        self.marks = basis == "now" or any(
            isinstance(line, dict) and line.get("stocked_at_confirm") for line in lines
        )

    def read(self) -> Tally:
        for index, line in enumerate(self.lines):
            if not isinstance(line, dict) or not line.get("name"):
                self.tally.unreadable += 1
                continue
            self._line(line, self.by_index.get(index, []))
        return self.tally

    def _outcome(
        self, line: dict[str, Any], proposal: _Proposal, items: Sequence[_Item]
    ) -> tuple[str, str | None]:
        if self.basis == "waiting":
            return "waiting", None
        if not items:
            if line.get("stocked_at_confirm"):
                return UNCLASSIFIED, "stocked, but the item was deleted since"
            if not self.marks:
                return (
                    UNCLASSIFIED,
                    "no item on the line: skipped, deleted or not linked",
                )
            return "skipped", None
        printed = normalize_receipt_name(str(line["name"]))
        if any(i.text and normalize_receipt_name(i.text) != printed for i in items):
            return UNCLASSIFIED, "the item names another printed line"
        found = {
            _outcome_now(line, proposal, item)
            if self.basis == "now"
            else _outcome_before(proposal, item, self.products)
            for item in items
        }
        if len(found) > 1:
            return UNCLASSIFIED, "several items with different outcomes"
        return found.pop()

    def _line(self, line: dict[str, Any], items: Sequence[_Item]) -> None:
        household = line.get("non_food") or line.get("confirmed_non_food")
        if household and not items and not line.get("stocked_at_confirm"):
            self.tally.household += 1
            return
        proposal = _proposal(line)
        outcome, why = self._outcome(line, proposal, items)
        self.tally.lines[proposal.kind, outcome] += 1
        if why is not None:
            self.tally.unclassified[why] += 1
        if self.basis == "waiting":
            return

        known = outcome != UNCLASSIFIED
        moved = known and any(item.moved for item in items)
        if moved:
            self.tally.moved[proposal.kind, outcome] += 1
        suggested = proposal.kind not in (KEY, NONE)
        tapped = False
        if self.basis == "now":
            tapped = known and _needed_tap(line, proposal, outcome, items)
            self.tally.taps += tapped
            self.tally.duplicates += outcome == "new" and suggested
        if outcome == "skipped":
            return  # a choice about stocking the line, not about its product

        asked = self.basis == "now" and (tapped or suggested)
        wrong = proposal.kind != NONE and outcome in (
            "changed",
            "new",
            "same_name",
            "other",
        )
        if asked or wrong or moved:
            stats = self.names[normalize_receipt_name(str(line["name"]))]
            stats.lines += 1
            stats.asked += asked
            stats.corrected += wrong or moved
            stats.before += self.basis == "before"
            finals = sorted({item.product_name for item in items}) or ["(deleted)"]
            stats.pairs[proposal.product_name or "(nothing)", " / ".join(finals)] += 1


async def _pages(db: AsyncSession, size: int) -> AsyncIterator[Sequence[Any]]:
    """Receipts newest first, ``size`` at a time, without the raw model answers."""
    query = (
        select(
            Receipt.id,
            Receipt.created_at,
            Receipt.purchase_date,
            Receipt.store_chain,
            Receipt.processing_status,
            Receipt.ocr_structured["lines"].label("lines"),
        )
        .order_by(Receipt.created_at.desc(), Receipt.id.desc())
        .limit(size)
    )
    after: Any = None
    while True:
        page = query
        if after is not None:
            page = query.where(
                tuple_(Receipt.created_at, Receipt.id)
                < tuple_(after.created_at, after.id)
            )
        rows = (await db.execute(page)).all()
        if rows:
            yield rows
        if len(rows) < size:
            return
        after = rows[-1]


async def _items(
    db: AsyncSession, receipt_ids: Sequence[UUID]
) -> dict[UUID, list[_Item]]:
    """The stocked items of these receipts, traced back over any split not undone."""
    rows = (
        await db.execute(
            select(
                InventoryItem.id,
                InventoryItem.receipt_id,
                InventoryItem.receipt_line_index,
                InventoryItem.receipt_line_text,
                InventoryItem.join_source,
                InventoryItem.join_key,
                InventoryItem.product_master_id,
                ProductMaster.canonical_name,
            )
            .join(ProductMaster, InventoryItem.product_master_id == ProductMaster.id)
            .where(InventoryItem.receipt_id.in_(receipt_ids))
            .order_by(InventoryItem.created_at, InventoryItem.id)
        )
    ).all()
    first_from: dict[str, str | None] = {}
    if rows:
        ids = cast(array([str(row.id) for row in rows]), ARRAY(Text))
        splits = await db.execute(
            select(ProductReassignment.from_product_id, ProductReassignment.item_ids)
            .where(ProductReassignment.undone_at.is_(None))
            .where(ProductReassignment.item_ids.has_any(ids))
            .order_by(ProductReassignment.created_at)
        )
        for from_id, moved_ids in splits.all():
            for item_id in moved_ids:
                first_from.setdefault(str(item_id), str(from_id) if from_id else None)
    found: dict[UUID, list[_Item]] = defaultdict(list)
    for row in rows:
        moved = str(row.id) in first_from
        found[row.receipt_id].append(
            _Item(
                index=row.receipt_line_index,
                text=row.receipt_line_text,
                join_source=row.join_source,
                join_key=row.join_key,
                product_name=str(row.canonical_name),
                original_id=first_from[str(row.id)]
                if moved
                else str(row.product_master_id),
                moved=moved,
            )
        )
    return found


async def _existing(db: AsyncSession, lines: Sequence[dict[str, Any]]) -> set[str]:
    """Which of the products proposed on these lines still exist."""
    wanted: set[UUID] = set()
    for line in lines:
        try:
            wanted.add(UUID(str(_proposal(line).product_id)))
        except ValueError:
            continue
    if not wanted:
        return set()
    rows = await db.execute(
        select(ProductMaster.id).where(ProductMaster.id.in_(wanted))
    )
    return {str(product_id) for product_id in rows.scalars()}


def _basis(lines: list[Any], items: Sequence[_Item]) -> str:
    """Which rule a confirmed receipt was confirmed under; the receipt does not say.

    An item that says how it joined, or a line read under exact keys, is only possible
    since #207. One read earlier whose items are all deleted counts as `before`.
    """
    if any(item.join_source is not None for item in items):
        return "now"
    for line in lines:
        resolution = line.get("resolution") if isinstance(line, dict) else None
        if isinstance(resolution, dict) and "suggestion" in resolution:
            return "now"
    return "before"


async def build_report(db: AsyncSession, batch_size: int = BATCH_SIZE) -> Report:
    report = Report()
    async for page in _pages(db, batch_size):
        readable = []
        for row in page:
            if row.processing_status not in (
                ReceiptStatus.CONFIRMED,
                ReceiptStatus.COMPLETED,
            ):
                report.not_read += 1
            elif not isinstance(row.lines, list) or not row.lines:
                report.no_lines += 1
            else:
                readable.append(row)
        if not readable:
            continue
        items = await _items(db, [row.id for row in readable])
        products = await _existing(
            db,
            [
                line
                for row in readable
                for line in row.lines
                if isinstance(line, dict) and line.get("name")
            ],
        )
        for row in readable:
            mine = items.get(row.id, [])
            basis = (
                _basis(row.lines, mine)
                if row.processing_status == ReceiptStatus.CONFIRMED
                else "waiting"
            )
            tally = _ReceiptReader(
                basis, row.lines, mine, products, report.names
            ).read()
            report.totals[basis].add(tally)
            day = row.purchase_date or row.created_at.date()
            label = f"{day}  {row.store_chain or 'no chain'}  {str(row.id)[:8]}"
            report.receipts.append((basis, label, tally))
    return report


# --- Printing ------------------------------------------------------------------------


def _right(tally: Tally, proposal: str) -> str:
    """Share of the settled proposals that were right and stayed right."""
    if proposal == NONE:
        return "-"
    good = sum(
        tally.lines[proposal, outcome] - tally.moved[proposal, outcome]
        for outcome in ("kept", "accepted", "picked")
    )
    settled = sum(
        tally.lines[proposal, outcome]
        for outcome in (
            "kept",
            "accepted",
            "same_name",
            "picked",
            "changed",
            "new",
            "other",
        )
    )
    return f"{100 * good / settled:.0f}%" if settled else "-"


def _table(basis: str, tally: Tally) -> list[str]:
    outcomes = OUTCOMES[basis]
    settled = basis != "waiting"
    head = ["proposal", "lines", *(outcomes if settled else ())]
    head += ["split later", "right"] if settled else []
    rows = [head]
    for proposal in PROPOSALS:
        count = tally.count(proposal=proposal)
        if not count:
            continue
        row = [proposal, str(count)]
        if settled:
            row += [str(tally.lines[proposal, outcome]) for outcome in outcomes]
            moved = sum(n for (kind, _), n in tally.moved.items() if kind == proposal)
            row += [str(moved), _right(tally, proposal)]
        rows.append(row)
    total = ["total", str(tally.count())]
    if settled:
        total += [str(tally.count(outcome=outcome)) for outcome in outcomes]
        total += [str(tally.moved.total()), ""]
    rows.append(total)
    widths = [max(len(row[i]) for row in rows) for i in range(len(head))]
    return [
        "  "
        + "  ".join(
            cell.ljust(width) if i == 0 else cell.rjust(width)
            for i, (cell, width) in enumerate(zip(row, widths, strict=True))
        ).rstrip()
        for row in rows
    ]


def _notes(basis: str, tally: Tally) -> list[str]:
    notes = []
    if basis == "now":
        notes.append(f"lines that needed a tap: {tally.taps} of {tally.count()}")
        notes.append(
            f"likely duplicates (new product despite a suggestion): {tally.duplicates}"
        )
        notes.append(f"items added by hand, with no line: {tally.by_hand}")
    elif basis == "before" and tally.by_hand:
        notes.append(f"items that name no line (by hand, or older): {tally.by_hand}")
    if tally.household:
        notes.append(f"household lines, not counted above: {tally.household}")
    if tally.unreadable:
        notes.append(f"stored lines with no printed name: {tally.unreadable}")
    if tally.unclassified:
        notes.append("could not classify:")
        notes += [f"  {n} x {why}" for why, n in tally.unclassified.most_common()]
    return [f"  {note}" for note in notes]


def _names(report: Report) -> list[str]:
    top = report.top_names()
    if not top:
        return ["  none"]
    out = []
    for name, stats in top:
        before = f", {stats.before} before #207" if stats.before else ""
        out.append(
            f"  {name}: asked {stats.asked}, corrected {stats.corrected} "
            f"({stats.lines} lines{before})"
        )
        shown = stats.pairs.most_common(3)
        out += [f"      {n} x {was} -> {now}" for (was, now), n in shown]
        if len(stats.pairs) > len(shown):
            out.append(f"      and {len(stats.pairs) - len(shown)} other outcomes")
    return out


def _receipt_block(basis: str, label: str, tally: Tally) -> list[str]:
    proposed = [f"{p} {n}" for p in PROPOSALS if (n := tally.count(proposal=p))] or [
        "no food lines"
    ]
    facts = [f"{tally.count()} food lines"]
    if basis == "now":
        facts += [f"{tally.taps} taps", f"{tally.duplicates} likely duplicates"]
    else:
        facts.append("before #207" if basis == "before" else "waiting")
    out = [f"  {label}  {', '.join(facts)}", f"      proposed: {', '.join(proposed)}"]
    if basis != "waiting":
        ended = [f"{o} {n}" for o in OUTCOMES[basis] if (n := tally.count(outcome=o))]
        out.append(f"      outcome:  {', '.join(ended) or '-'}")
    return out


LEGEND = """\
How to read it
  kept: the exact key stayed. accepted: a pre-selected suggestion left untouched (not a tap).
  same_name: joined an existing product by matching its name.
  picked: the cook explicitly picked the suggested product (verified at once).
  changed: the cook picked another existing product. new: a new product was made.
  other (before #207): on another product; whether picked or made new is not recorded.
  split later: an item was moved to another product afterwards, so the match was wrong.
  right: kept, accepted or picked and not split later, of the lines with a known product.
    A suggestion the cook passed over for a new product or same-name join counts as not right.
  Taps are read from the result: a row edited back, a changed category or date, and a
  second look are not stored, so the true number can be higher."""


def render(report: Report) -> str:
    out = ["Review effort and matching", ""]
    for basis, tally in report.totals.items():
        if not tally.receipts:
            if basis != "waiting":
                out += [f"{TITLES[basis]}: No confirmed receipts", ""]
            continue
        out.append(f"{TITLES[basis]}: {tally.receipts} receipts")
        out += [*_table(basis, tally), *_notes(basis, tally), ""]
    if report.not_read:
        out.append(
            f"Receipts not read (queued, processing or failed): {report.not_read}"
        )
    if report.no_lines:
        out.append(f"Receipts with no stored lines, not classified: {report.no_lines}")
    if report.not_read or report.no_lines:
        out.append("")
    out += [LEGEND, ""]
    out.append(
        f"Printed names that most often asked or were corrected (top {TOP_NAMES})"
    )
    out.append("  proposed -> product today; skipped lines are left out")
    out += [*_names(report), "", "Receipts, newest first"]
    for entry in report.receipts:
        out += _receipt_block(*entry)
    return "\n".join(out)


def _default_sessions() -> AbstractAsyncContextManager[AsyncSession]:
    return app_session.AsyncSessionLocal()


async def run(
    batch_size: int = BATCH_SIZE, sessions: SessionFactory = _default_sessions
) -> int:
    async with sessions() as db:
        # One snapshot for every batch, and PostgreSQL refuses any write in it
        await db.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        )
        print(render(await build_report(db, batch_size)))
    return 0


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--batch-size",
        type=_positive,
        default=BATCH_SIZE,
        help="receipts read from the database at a time (default: %(default)s)",
    )
    return asyncio.run(run(parser.parse_args(argv).batch_size))


if __name__ == "__main__":
    sys.exit(main())
