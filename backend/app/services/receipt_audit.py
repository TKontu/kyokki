"""Q26 (item provenance) and Q28 (receipt audit): read models only, nothing is written here.

Q26: which printed receipt line an inventory item came from, for the item's sheet.
Q28: everything the cook can check about how a receipt became stock - the original file, the
OCR text, the model's raw answer, and each printed line's outcome. A line's `removed` outcome
(stocked at confirm, item since hard-deleted) reads a mark `receipt_confirm._mark_stocked`
writes in the same transaction as the items; nothing here writes it.
"""

from pathlib import Path
from typing import Any, cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.receipt import Receipt
from app.schemas.receipt import (
    ItemSourceResponse,
    ReceiptAuditItemRef,
    ReceiptAuditLine,
    ReceiptAuditResponse,
    ReceiptLineOutcome,
    ReceiptStatus,
)
from app.services.display_names import display_names_by_product

# Every receipt file is written under here (app/crud/receipt.py's `create_receipt`), relative
# to the process's working directory. Resolved once, so a crafted or stale `image_path` can be
# checked against it rather than trusted.
UPLOAD_DIR = Path("data/receipts").resolve()

CONTENT_TYPE_FOR_SUFFIX = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
DEFAULT_CONTENT_TYPE = "application/octet-stream"


class ItemNotFound(LookupError):
    """No inventory item with that id."""


class ReceiptNotFound(LookupError):
    """No receipt with that id."""


async def get_item_source(db: AsyncSession, item_id: UUID) -> ItemSourceResponse | None:
    """Where an item's receipt line came from (Q26), or None with no receipt.

    Raises:
        ItemNotFound: no inventory item with this id.
    """
    item = await db.get(InventoryItem, item_id)
    if item is None:
        raise ItemNotFound(f"Inventory item '{item_id}' not found")

    receipt_id = cast(UUID | None, item.receipt_id)
    if receipt_id is None:
        return None
    receipt = await db.get(Receipt, receipt_id)
    if receipt is None:
        return None

    return ItemSourceResponse(
        receipt_id=receipt_id,
        store_chain=cast("str | None", receipt.store_chain),
        purchase_date=cast("Any", receipt.purchase_date),
        line_text=cast("str | None", item.receipt_line_text),
        line_index=cast("int | None", item.receipt_line_index),
    )


def resolve_receipt_file(receipt: Receipt) -> Path | None:
    """The receipt's stored original, only if it resolves inside the upload directory.

    `receipt.image_path` is never client input, but a row from before this endpoint
    existed - or a compromised one - could still name a path anywhere, so every caller
    goes through this rather than opening the column's value directly (spec constraint:
    no path-traversal, no arbitrary-file read).
    """
    raw = cast(str, receipt.image_path) or ""
    if not raw:
        return None
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        return None
    if not resolved.is_relative_to(UPLOAD_DIR):
        return None
    if not resolved.is_file():
        return None
    return resolved


def content_type_for(path: Path) -> str:
    """The `Content-Type` to serve a receipt file under, from its stored suffix."""
    return CONTENT_TYPE_FOR_SUFFIX.get(path.suffix.lower(), DEFAULT_CONTENT_TYPE)


def _raw_text(structured: dict[str, Any], key: str) -> str | None:
    raw = structured.get(key)
    return raw if isinstance(raw, str) else None


def _model_raw_answer(structured: dict[str, Any]) -> str | None:
    """The model's raw completion for this receipt, when one was stored (#131)."""
    return _raw_text(structured, "raw_completion")


def _model_raw_answer_retry(structured: dict[str, Any]) -> str | None:
    """The targeted re-read's raw completion (Q27), when the first read missed lines."""
    return _raw_text(structured, "raw_completion_retry")


async def _stocked_items(
    db: AsyncSession, receipt_id: UUID
) -> tuple[dict[int, list[ReceiptAuditItemRef]], list[ReceiptAuditItemRef]]:
    """Inventory items this receipt produced, grouped by the line they came from.

    Items with no line index (confirmed before Q26) come back separately: they cannot be
    attributed to any one line, so the audit lists them as their own section rather than
    guessing.
    """
    result = await db.execute(
        select(InventoryItem, ProductMaster.canonical_name)
        .join(ProductMaster, InventoryItem.product_master_id == ProductMaster.id)
        .where(InventoryItem.receipt_id == receipt_id)
    )
    rows = result.all()
    names_by_product = await display_names_by_product(
        db,
        (
            cast("UUID", item.product_master_id)
            for item, _ in rows
            if item.product_master_id is not None
        ),
    )
    by_index: dict[int, list[ReceiptAuditItemRef]] = {}
    unlinked: list[ReceiptAuditItemRef] = []
    for item, product_name in rows:
        product_id = cast("UUID | None", item.product_master_id)
        ref = ReceiptAuditItemRef(
            id=cast(UUID, item.id),
            product_id=product_id,
            product_name=product_name,
            product_display_names=names_by_product.get(product_id, {})
            if product_id is not None
            else {},
        )
        index = cast("int | None", item.receipt_line_index)
        if index is None:
            unlinked.append(ref)
        else:
            by_index.setdefault(int(index), []).append(ref)
    return by_index, unlinked


async def build_receipt_audit(
    db: AsyncSession, receipt_id: UUID
) -> ReceiptAuditResponse:
    """Everything the cook can check about how a receipt became stock (Q28).

    Raises:
        ReceiptNotFound: no receipt with this id.
    """
    receipt = await db.get(Receipt, receipt_id)
    if receipt is None:
        raise ReceiptNotFound(f"Receipt '{receipt_id}' not found")

    structured: dict[str, Any] = (
        receipt.ocr_structured if isinstance(receipt.ocr_structured, dict) else {}
    )
    raw_lines = structured.get("lines")
    raw_lines = raw_lines if isinstance(raw_lines, list) else []

    confirmed = receipt.processing_status == ReceiptStatus.CONFIRMED
    stocked_by_index: dict[int, list[ReceiptAuditItemRef]] = {}
    unlinked_items: list[ReceiptAuditItemRef] = []
    if confirmed:
        stocked_by_index, unlinked_items = await _stocked_items(db, receipt_id)

    lines: list[ReceiptAuditLine] = []
    for index, raw_line in enumerate(raw_lines):
        if not isinstance(raw_line, dict) or not raw_line.get("name"):
            continue
        stocked = stocked_by_index.get(index)
        outcome: ReceiptLineOutcome
        if not confirmed:
            outcome = "pending"
        elif stocked:
            outcome = "stocked"
        elif raw_line.get("non_food") or raw_line.get("confirmed_non_food"):
            # `non_food`: the model's or a remembered name's guess at extraction time.
            # `confirmed_non_food`: the cook folded this line away *in this confirm*
            # (`receipt_confirm._mark_confirmed_non_food`) - a never-seen line has no
            # other record of that on this receipt. Checked before `removed`: confirm
            # never sets `stocked_at_confirm` on a line it folded away as household, but
            # if a line were ever marked both, household - what the cook actually did
            # with it - is the more useful answer.
            outcome = "household"
        elif raw_line.get("stocked_at_confirm"):
            # `receipt_confirm._mark_stocked` marked this line when it was confirmed;
            # the item(s) it produced are gone now (hard-deleted - nothing else leaves
            # a trace), but that is not the same as the cook having left the line out.
            outcome = "removed"
        else:
            outcome = "skipped"
        price = raw_line.get("price")
        hint = raw_line.get("reanalyse_hint")
        lines.append(
            ReceiptAuditLine(
                index=index,
                name=str(raw_line["name"]),
                price=float(price) if isinstance(price, int | float) else None,
                outcome=outcome,
                items=stocked or [],
                reanalysed=bool(raw_line.get("reanalysed")),
                reanalyse_hint=hint if isinstance(hint, str) else None,
            )
        )

    file_path = resolve_receipt_file(receipt)

    return ReceiptAuditResponse(
        id=cast(UUID, receipt.id),
        store_chain=cast("str | None", receipt.store_chain),
        purchase_date=cast("Any", receipt.purchase_date),
        processing_status=cast(ReceiptStatus, receipt.processing_status),
        created_at=cast("Any", receipt.created_at),
        ocr_raw_text=cast("str | None", receipt.ocr_raw_text),
        model_raw_answer=_model_raw_answer(structured),
        model_raw_answer_retry=_model_raw_answer_retry(structured),
        file_content_type=content_type_for(file_path) if file_path else None,
        lines=lines,
        unlinked_items=unlinked_items,
    )
