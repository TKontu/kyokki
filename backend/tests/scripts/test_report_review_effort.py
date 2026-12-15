"""RV0: what the review asked of the cook, read back from confirmed receipts."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from scripts.report_review_effort import Report, build_report, render, run
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.product_reassignment import ProductReassignment
from app.models.receipt import Receipt

START = datetime(2026, 11, 1, tzinfo=UTC)


@pytest.fixture
async def db(seeded_db: AsyncSession) -> AsyncSession:
    return seeded_db


async def _product(db: AsyncSession, name: str) -> ProductMaster:
    product = ProductMaster(
        id=uuid4(),
        canonical_name=name,
        category="dairy",
        storage_type="refrigerator",
        default_shelf_life_days=7,
        unit_type="count",
        default_unit="pcs",
        default_quantity=Decimal("1"),
    )
    db.add(product)
    await db.flush()
    return product


def _line(
    name: str,
    *,
    key: ProductMaster | None = None,
    suggest: ProductMaster | None = None,
    reason: str = "selected",
    **extra: Any,
) -> dict[str, Any]:
    """A line as `receipt_processing` stores it since CL8 L1."""
    return {
        "name": name,
        "generic_name": name.title(),
        "category": "dairy",
        "line_id": str(uuid4()),
        "product_id": str(key.id) if key else None,
        "product_name": str(key.canonical_name) if key else None,
        "match_source": "alias" if key else None,
        "resolution": {
            "product_id": str(key.id) if key else None,
            "source": "alias" if key else "none",
            "verified": key is not None,
            "candidates": [],
            "suggestion": {
                "product_id": str(suggest.id),
                "product_name": str(suggest.canonical_name),
                "reason": reason,
            }
            if suggest
            else None,
        },
        **extra,
    }


def _old_line(
    name: str, product: ProductMaster | None, source: str | None, **extra: Any
) -> dict[str, Any]:
    """A line as stored before CL8 L1: no `suggestion` in the resolution."""
    line = _line(name, key=product, **extra)
    line["match_source"] = source
    line["resolution"] = {
        "product_id": line["product_id"],
        "source": source or "none",
        "verified": source == "alias",
        "candidates": [],
    }
    return line


async def _receipt(
    db: AsyncSession,
    lines: list[dict[str, Any]],
    *,
    status: str = "confirmed",
    day: int = 0,
) -> Receipt:
    receipt = Receipt(
        id=uuid4(),
        store_chain="s-group",
        purchase_date=date(2026, 11, 1) + timedelta(days=day),
        created_at=START + timedelta(days=day),
        image_path="data/receipts/none.jpg",
        processing_status=status,
        ocr_structured={"raw_completion": "{}", "lines": lines},
    )
    db.add(receipt)
    await db.flush()
    return receipt


async def _stock(
    db: AsyncSession,
    receipt: Receipt,
    index: int | None,
    product: ProductMaster,
    join_source: str | None,
    join_key: str | None = None,
) -> InventoryItem:
    stored: Any = receipt.ocr_structured
    item = InventoryItem(
        id=uuid4(),
        product_master_id=product.id,
        receipt_id=receipt.id,
        receipt_line_index=index,
        receipt_line_text=stored["lines"][index]["name"] if index is not None else None,
        join_source=join_source,
        join_key=join_key,
        initial_quantity=Decimal("1"),
        current_quantity=Decimal("1"),
        unit="pcs",
        expiry_date=date(2026, 12, 1),
    )
    db.add(item)
    await db.flush()
    return item


def _outcomes(report: Report, basis: str = "now") -> dict[tuple[str, str], int]:
    return dict(report.totals[basis].lines)


async def test_every_outcome_is_counted_by_proposal(db: AsyncSession) -> None:
    milk, pie, stew, new = [
        await _product(db, n) for n in ("Milk", "Karelian pie", "Stew", "Rye")
    ]
    receipt = await _receipt(
        db,
        [
            _line("MAITO", key=milk),
            _line("PIIRAKKA", suggest=pie),
            _line("PAISTI", suggest=pie),
            _line("RUIS", suggest=pie, reason="generic_name"),
            _line("KASSI"),
            _line("UUSI"),
            _line("KERMA", key=milk),
        ],
    )
    await _stock(db, receipt, 0, milk, "alias")
    await _stock(db, receipt, 1, pie, "accepted_suggestion")
    await _stock(db, receipt, 2, stew, "cook_pick")
    await _stock(db, receipt, 3, new, "created", "ruis")
    await _stock(db, receipt, 5, new, "created", "uusi")
    await _stock(db, receipt, 6, stew, "cook_pick")
    await _stock(db, receipt, None, milk, "name")

    report = await build_report(db)

    assert _outcomes(report) == {
        ("exact key", "kept"): 1,
        ("selected", "accepted"): 1,
        ("selected", "changed"): 1,
        ("generic_name", "new"): 1,
        ("none", "skipped"): 1,
        ("none", "new"): 1,
        ("exact key", "changed"): 1,
    }
    total = report.totals["now"]
    assert total.duplicates == 1
    # changed twice, detaching RUIS from its suggestion to new, and the bag unticked;
    # untouched accepted suggestion and default new product need no tap (RV5)
    assert total.taps == 4
    assert total.by_hand == 1
    assert [tally.lines for _, _, tally in report.receipts] == [total.lines]


async def test_a_typed_name_and_a_missing_category_are_taps(db: AsyncSession) -> None:
    rye = await _product(db, "Rye")
    receipt = await _receipt(
        db, [_line("RUIS"), _line("OHRA", category=None), _line("RAAKA", category=None)]
    )
    await _stock(db, receipt, 0, rye, "created", "rye bread")
    await _stock(db, receipt, 1, rye, "created", "ohra")

    total = (await build_report(db)).totals["now"]

    # RAAKA starts unticked, so leaving it out asked nothing
    assert total.lines[("none", "skipped")] == 1
    assert total.taps == 2


async def test_picking_the_suggested_product_by_hand_is_picked_and_a_tap(
    db: AsyncSession,
) -> None:
    pie = await _product(db, "Karelian pie")
    receipt = await _receipt(db, [_line("PIIRAKKA", suggest=pie)])
    await _stock(db, receipt, 0, pie, "cook_pick")

    report = await build_report(db)
    assert _outcomes(report) == {("selected", "picked"): 1}
    assert report.totals["now"].taps == 1
    assert "100%" in render(report)


async def test_untouched_suggestion_is_accepted_and_not_a_tap(
    db: AsyncSession,
) -> None:
    pie = await _product(db, "Karelian pie")
    receipt = await _receipt(db, [_line("PIIRAKKA", suggest=pie, category=None)])
    await _stock(db, receipt, 0, pie, "accepted_suggestion")

    report = await build_report(db)
    assert _outcomes(report) == {("selected", "accepted"): 1}
    assert report.totals["now"].taps == 0
    assert "100%" in render(report)


async def test_same_name_join_is_classified_and_tapped_only_when_changed(
    db: AsyncSession,
) -> None:
    milk, pie = await _product(db, "Milk"), await _product(db, "Karelian pie")
    receipt = await _receipt(
        db,
        [
            _line("MAITO", generic_name="Milk"),
            _line("KAURAMAITO", generic_name="Oat milk"),
            _line("PAISTI", generic_name="Milk", suggest=pie),
        ],
    )
    # Default name auto-joined with no proposal -> no tap
    await _stock(db, receipt, 0, milk, "name", "milk")
    # Cook typed a different name that joined an existing product -> tap
    await _stock(db, receipt, 1, milk, "name", "milk")
    # Cook detached a suggestion to new, whose name joined Milk -> tap
    await _stock(db, receipt, 2, milk, "name", "milk")

    report = await build_report(db)
    assert _outcomes(report) == {
        ("none", "same_name"): 2,
        ("selected", "same_name"): 1,
    }
    assert report.totals["now"].taps == 2
    assert not report.totals["now"].unclassified


async def test_a_deleted_item_is_unclassified_not_skipped(db: AsyncSession) -> None:
    milk = await _product(db, "Milk")
    await _receipt(db, [_line("MAITO", key=milk, stocked_at_confirm=True)])

    report = await build_report(db)

    assert _outcomes(report) == {("exact key", "unclassified"): 1}
    assert "stocked, but the item was deleted since" in render(report)


async def test_old_receipts_are_counted_apart(db: AsyncSession) -> None:
    milk, pie = await _product(db, "Milk"), await _product(db, "Karelian pie")
    gone = ProductMaster(id=uuid4(), canonical_name="Gone")  # merged away since
    marked = {"stocked_at_confirm": True}
    receipt = await _receipt(
        db,
        [
            _old_line("MAITO", milk, "alias", **marked),
            _old_line("PAISTI", milk, "selected", **marked),
            _old_line("UUSI", None, None, **marked),
            _old_line("VANHA", gone, "selected", **marked),
            _old_line("KASSI", None, None),
        ],
    )
    for index, product in enumerate((milk, pie, pie, pie)):
        await _stock(db, receipt, index, product, None)

    report = await build_report(db)

    assert not report.totals["now"].lines
    assert _outcomes(report, "before") == {
        ("exact key", "kept"): 1,
        ("selected", "other"): 1,
        ("none", "unclassified"): 1,
        ("selected", "unclassified"): 1,
        ("none", "skipped"): 1,
    }


async def test_old_receipts_without_marks_cannot_tell_skipped_from_deleted(
    db: AsyncSession,
) -> None:
    milk = await _product(db, "Milk")
    line = _old_line("MAITO", milk, "exact")
    del line["resolution"]  # before H12: the kind of match is not comparable
    await _receipt(db, [line])

    report = await build_report(db)

    assert _outcomes(report, "before") == {("not recorded", "unclassified"): 1}


async def test_an_old_read_confirmed_under_the_new_rule_counts_as_new(
    db: AsyncSession,
) -> None:
    pie = await _product(db, "Karelian pie")
    receipt = await _receipt(db, [_old_line("PIIRAKKA", pie, "selected")])
    await _stock(db, receipt, 0, pie, "accepted_suggestion")

    assert _outcomes(await build_report(db)) == {("selected", "accepted"): 1}


async def test_a_join_source_it_does_not_know_is_named(db: AsyncSession) -> None:
    pie = await _product(db, "Karelian pie")
    receipt = await _receipt(db, [_line("PIIRAKKA", suggest=pie), _line("MAITO")])
    await _stock(db, receipt, 0, pie, "legacy")
    # A kept key on a line that had none contradicts itself
    await _stock(db, receipt, 1, pie, "alias")

    report = await build_report(db)

    assert report.totals["now"].unclassified == {
        "item joined as 'legacy'": 1,
        "item joined as 'alias', which does not fit the proposal": 1,
    }


async def test_a_kept_match_split_off_later_was_wrong(db: AsyncSession) -> None:
    pie, stew = await _product(db, "Karelian pie"), await _product(db, "Stew")
    receipt = await _receipt(
        db,
        [_line("PAISTI", key=pie), _line("PULLA", key=pie), _line("LEIPA", key=pie)],
    )
    moved = await _stock(db, receipt, 0, stew, "alias")
    undone = await _stock(db, receipt, 1, pie, "alias")
    # Already counted as wrong, so moving it again must not lower "right" twice
    changed = await _stock(db, receipt, 2, stew, "cook_pick")
    for item, undone_at in ((moved, None), (undone, START), (changed, None)):
        db.add(
            ProductReassignment(
                from_product_id=pie.id,
                to_product_id=stew.id,
                item_ids=[str(item.id)],
                keys={},
                undone_at=undone_at,
            )
        )
    await db.flush()

    report = await build_report(db)

    assert report.totals["now"].moved == {
        ("exact key", "kept"): 1,
        ("exact key", "changed"): 1,
    }
    assert "33%" in render(report)  # one of three stayed on the proposed product
    names = dict(report.top_names())
    assert set(names) == {"PAISTI", "LEIPA"}
    stats = names["PAISTI"]
    assert stats.corrected == 1
    assert stats.pairs == {("Karelian pie", "Stew"): 1}


async def test_names_rank_by_how_often_they_asked_or_were_corrected(
    db: AsyncSession,
) -> None:
    pie, stew = await _product(db, "Karelian pie"), await _product(db, "Stew")
    for day in range(2):
        receipt = await _receipt(
            db,
            [
                _line("PAISTI 2,50", suggest=pie),
                _line("KASSI"),  # skipped: not a question about the product
                _line("MAITO", key=pie),
            ],
            day=day,
        )
        await _stock(db, receipt, 0, stew, "cook_pick")
        await _stock(db, receipt, 2, pie, "alias")
    for n in range(25):
        receipt = await _receipt(db, [_line(f"TUOTE {chr(65 + n)}", suggest=pie)])
        await _stock(db, receipt, 0, pie, "accepted_suggestion")

    report = await build_report(db)
    top = report.top_names()

    assert len(top) == 20
    name, stats = top[0]
    assert (name, stats.asked, stats.corrected) == ("PAISTI", 2, 2)
    assert "Karelian pie -> Stew" in render(report)


async def test_household_unread_and_unreadable(db: AsyncSession) -> None:
    pie = await _product(db, "Karelian pie")
    await _receipt(
        db,
        [
            _line("PESUAINE", non_food=True),
            _line("PIIRAKKA", suggest=pie, reason="model_name"),
            {"price": 1},
        ],
        status="completed",
    )
    await _receipt(db, [], status="failed")
    blank = await _receipt(db, [])
    cast_blank: Any = blank
    cast_blank.ocr_structured = None
    await db.flush()

    report = await build_report(db)

    waiting = report.totals["waiting"]
    assert waiting.lines == {("model_name", "waiting"): 1}
    assert (waiting.household, waiting.unreadable) == (1, 1)
    assert report.not_read == 1
    assert report.no_lines == 1


async def test_reads_in_bounded_batches_and_only_selects(
    db: AsyncSession, db_engine: AsyncEngine
) -> None:
    for day in range(5):
        # Two share a timestamp: the page boundary must not lose one
        await _receipt(db, [_line("MAITO")], day=day // 2)
    statements: list[tuple[str, Any]] = []

    def record(_c: Any, _cur: Any, sql: str, params: Any, *_: Any) -> None:
        statements.append((sql, params))

    event.listen(db_engine.sync_engine, "before_cursor_execute", record)
    try:
        report = await build_report(db, batch_size=2)
    finally:
        event.remove(db_engine.sync_engine, "before_cursor_execute", record)

    assert len(report.receipts) == 5
    assert all(sql.lstrip().upper().startswith("SELECT") for sql, _ in statements)
    pages = [sql for sql, _ in statements if "FROM receipt" in sql]
    assert len(pages) == 3
    assert all("LIMIT" in sql for sql in pages)


async def test_run_is_read_only_in_the_database(
    committed_db_session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    modes: list[str] = []

    @asynccontextmanager
    async def sessions() -> AsyncIterator[AsyncSession]:
        yield committed_db_session
        connection = await committed_db_session.connection()
        result = await connection.exec_driver_sql("SHOW transaction_read_only")
        modes.append(str(result.scalar_one()))
        await committed_db_session.rollback()

    assert await run(sessions=sessions) == 0
    assert modes == ["on"]
    assert "No confirmed receipts" in capsys.readouterr().out
