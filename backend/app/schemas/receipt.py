from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.domain.storage import location_for_storage, storage_type_for_category
from app.domain.units import (
    grams_to_pieces,
    pieces_to_grams,
    receipt_line_quantity,
)
from app.schemas.inventory_item import StorageLocation


class ReceiptStatus(StrEnum):
    """Receipt lifecycle. The column is a plain string; this is the single vocabulary."""

    UPLOADED = "uploaded"  # Rows from before MVP-R3; uploads are queued now
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CONFIRMED = "confirmed"


# How a line came to point at a product (docs/PRODUCT_RESOLUTION_SPEC.md §3.1). Every
# value but `selected` is an exact key; `selected` is a proposal the cook can change.
MatchSource = Literal["alias", "name", "selected", "none"]

# Values written before H12, mapped forward by `items_from_structured`. `fuzzy` and
# `fuzzy_alias` were similarity guesses, which is exactly what `selected` now means to
# the review row: proposed, not keyed.
LEGACY_MATCH_SOURCES: dict[str, MatchSource] = {
    "alias": "alias",
    "exact": "name",
    "fuzzy": "selected",
    "fuzzy_alias": "selected",
}


def normalise_match_source(raw: object) -> MatchSource | None:
    """Accept both vocabularies, so receipts already in the database still render."""
    if raw is None:
        return None
    value = str(raw)
    if value in ("alias", "name", "selected", "none"):
        return value  # type: ignore[return-value]
    return LEGACY_MATCH_SOURCES.get(value)


SuggestionReason = Literal[
    "selected", "unverified_alias", "other_chain_alias", "model_name", "generic_name"
]


class SuggestionOut(BaseModel):
    """The best match for a line that has no exact key (CL8): uncertain, so the review row
    pre-selects and highlights it (RV1)."""

    product_id: UUID
    product_name: str
    product_display_names: dict[str, str] = Field(
        default_factory=dict,
        description="Suggested product's display names by language code, read at response time (FI1)",
    )
    reason: SuggestionReason = Field(
        ...,
        description=(
            "`selected` (the model picked it from the shortlist), `unverified_alias` (an "
            "alias at this chain the cook never verified), `other_chain_alias` (learned "
            "at another chain), `model_name` (the printed name equals a name the model "
            "taught), `generic_name` (the generic name equals a catalog name)"
        ),
    )
    store_chain: str | None = Field(
        None, description="The chain the alias was learned at; `other_chain_alias` only"
    )


@dataclass(frozen=True)
class ServedIdentity:
    """What the review screen was served for a line: a key, a suggestion, or neither."""

    product_id: str | None = None
    product_name: str | None = None
    match_source: MatchSource | None = None
    verified: bool = False
    join_key: str | None = None
    alias_source: str | None = None
    suggestion: dict[str, Any] | None = None


# A pre-CL8 source that was not a key, and the suggestion reason it reads as now.
_LEGACY_SUGGESTIONS: dict[tuple[str, bool], str] = {
    ("selected", False): "selected",
    ("selected", True): "selected",
    ("alias", False): "unverified_alias",
    ("name", False): "model_name",
}


def served_identity(line: dict[str, Any]) -> ServedIdentity:
    """The line's key or suggestion, from a blob written before CL8 or after it.

    A blob with a ``suggestion`` field (even ``null``) was written under the exact-keys
    rule and is read as stored. An older one is mapped (CONTRACT §1): ``selected`` becomes
    a ``selected`` suggestion, an unverified ``alias`` an ``unverified_alias`` one, an
    unverified ``name`` a ``model_name`` one; a verified alias or name stays a key.
    """
    resolution = line.get("resolution")
    resolution = resolution if isinstance(resolution, dict) else {}
    source = normalise_match_source(resolution.get("source", line.get("match_source")))
    verified = bool(resolution.get("verified", False))
    alias_source = resolution.get("alias_source")
    alias_source = str(alias_source) if alias_source else None
    join_key = resolution.get("join_key")
    join_key = str(join_key) if join_key else None
    product_id = line.get("product_id") or resolution.get("product_id")
    product_name = line.get("product_name")

    if "suggestion" in resolution:
        suggestion = resolution.get("suggestion")
        suggestion = suggestion if isinstance(suggestion, dict) else None
        if product_id:
            return ServedIdentity(
                product_id=str(product_id),
                product_name=product_name,
                match_source=source,
                verified=verified,
                join_key=join_key,
                alias_source=alias_source,
            )
        return ServedIdentity(
            match_source=source,
            suggestion=suggestion,
        )

    reason = _LEGACY_SUGGESTIONS.get((source or "", verified))
    if product_id and reason is not None:
        return ServedIdentity(
            match_source="none",
            suggestion={
                "product_id": str(product_id),
                "product_name": product_name,
                "reason": reason,
            },
        )
    return ServedIdentity(
        product_id=str(product_id) if product_id else None,
        product_name=product_name,
        match_source=source,
        verified=verified,
        join_key=join_key,
        alias_source=alias_source,
    )


def served_generic_name(line: dict[str, Any]) -> str | None:
    """The line's generic name, unless selection rejected it and named nothing better.

    The name is then still the rejected product's, and a same name joins by itself (RV1):
    serving it would stock KARJALANPAISTI on Karelian pie after all. Without it the row
    and confirm both fall back to the printed name.
    """
    resolution = line.get("resolution")
    if (
        isinstance(resolution, dict)
        and resolution.get("rejected_product_id")
        and not resolution.get("corrected_generic")
    ):
        return None
    return line.get("generic_name")


def _suggestion_out(raw: dict[str, Any] | None) -> SuggestionOut | None:
    if not raw:
        return None
    try:
        return SuggestionOut.model_validate(raw)
    except ValueError:
        return None


class ExtractedItem(BaseModel):
    """One receipt line as the review screen and confirm step see it."""

    index: int = Field(
        ...,
        description=(
            "Position among the readable lines. Kept for one release; address lines by "
            "`line_id` instead, which does not shift when a line is skipped"
        ),
    )
    line_id: UUID | None = Field(
        None,
        description=(
            "Stable identity for this receipt line, kept across re-reads. Absent on "
            "receipts read before H12"
        ),
    )
    name: str = Field(..., description="Product name as printed")
    price: float | None = Field(None, description="The line total as printed (Q39)")
    generic_name: str | None = Field(
        None,
        description=(
            "Brand-free generic name suggested for a new product. Null when the only one "
            "read is a product's that selection rejected for this line; use `name` then"
        ),
    )
    quantity: float = Field(..., description="Amount in `unit`")
    unit: Literal["dl", "tsp", "tbsp", "g", "pcs"] = Field(
        ..., description="Canonical unit"
    )
    product_id: UUID | None = Field(
        None,
        description="The certain match; set only for an exact key (CL8)",
    )
    product_name: str | None = Field(
        None, description="Matched product's canonical name"
    )
    product_display_names: dict[str, str] = Field(
        default_factory=dict,
        description="Matched product's display names by language code, read at response time (FI1)",
    )
    suggestion: SuggestionOut | None = Field(
        None,
        description=(
            "The uncertain match, when the line has no exact key (CL8): pre-select it and "
            "highlight the row (RV1). Never set together with `product_id`"
        ),
    )
    match_score: float | None = Field(None, description="0-100")
    match_confidence: Literal["exact", "high", "medium", "low"] | None = None
    match_source: MatchSource | None = Field(
        None,
        description=(
            "How this product was arrived at: `alias` (a cook-verified printed name at "
            "this chain), `name` (a catalog name), `none`. `selected` is read only from "
            "receipts stored before CL8"
        ),
    )
    verified: bool = Field(
        False,
        description=(
            "The mapping came from a key the cook has confirmed, rather than a proposal"
        ),
    )
    suggested_category: str | None = Field(
        None, description="Category id read from the line"
    )
    piece_grams: float | None = Field(
        None,
        description="Roughly what one piece weighs, when the line was sold by weight (Q2)",
    )
    shelf_life_days: int | None = Field(
        None, description="Typical days this keeps; overrides the category default (Q6)"
    )
    opened_shelf_life_days: int | None = Field(
        None, description="Typical days this keeps once opened (Q5)"
    )
    non_food: bool = Field(
        False, description="Household or cleaning; not offered as food (Q1)"
    )
    pack_grams: float | None = Field(
        None,
        description="Roughly what one pack weighs, when the line was sold by the pack (Q8)",
    )
    printed_quantity: float | None = Field(
        None, description="What the receipt said, when the unit was converted"
    )
    printed_unit: str | None = Field(
        None, description="Unit the receipt used, when the unit was converted"
    )
    storage_type: Literal["refrigerator", "freezer", "pantry"] = Field(
        ..., description="Matched product's storage, else derived from the category"
    )
    location: StorageLocation = Field(
        ..., description="Default inventory location for this item"
    )
    recovered: Literal["model_retry", "raw_line"] | None = Field(
        None,
        description=(
            "Set when the first model read left this line out (Q27): `model_retry`, read "
            "by a second targeted call; `raw_line`, the printed line itself, unread"
        ),
    )


class Completeness(BaseModel):
    """How completely the model read a receipt, and whether its sums agree (Q27)."""

    text_lines: int | None = Field(
        None,
        description=(
            "Final product rows on a text receipt (model + re-read + raw lines); null "
            "for an image. The banner reads '{recovered} of {text_lines}'"
        ),
    )
    model_lines: int = Field(0, description="Products the first model read returned")
    recovered_by_retry: int = Field(
        0, description="Products a second, targeted model read found"
    )
    recovered_raw_lines: int = Field(
        0, description="Unread lines listed as printed for the cook to decide"
    )
    invalid_entries: int = Field(
        0, description="Entries the model returned that could not be used"
    )
    unaccounted_lines: int = Field(
        0,
        description=(
            "Priced lines still neither a product row nor a listed non-product after "
            "recovery, less those the receipt's own sums rule out (see ARCHITECTURE, line "
            "accounting); normally 0"
        ),
    )
    items_sum: float | None = Field(
        None,
        description=(
            "Line totals, raw rows included, plus discounts, deposits and fees, and the "
            "tax when the line totals leave it out; compared with the total in whole "
            "cents, within max(5 cents, 1 %)"
        ),
    )
    receipt_total: float | None = Field(None, description="The printed total")
    profile: str | None = Field(
        None, description="Country or language profile that added evidence, if any"
    )
    profile_only_lines: int = Field(
        0, description="Products only that profile found, sent to the targeted read"
    )


def completeness_from_structured(
    structured: dict[str, Any] | None,
) -> Completeness | None:
    """The stored completeness record; None for receipts read before Q27."""
    raw = (structured or {}).get("completeness")
    if not isinstance(raw, dict):
        return None
    try:
        return Completeness.model_validate(raw)
    except ValueError:
        return None


def _recovered(value: object) -> Literal["model_retry", "raw_line"] | None:
    if value == "model_retry":
        return "model_retry"
    if value == "raw_line":
        return "raw_line"
    return None


def items_from_structured(structured: dict[str, Any] | None) -> list[ExtractedItem]:
    """Build typed items from ``receipt.ocr_structured``.

    Tolerates shapes written before MVP-R1b (no ``lines``, missing match fields): those give
    an empty list or default values instead of failing the response.
    """
    if not isinstance(structured, dict):
        return []
    lines = structured.get("lines")
    if not isinstance(lines, list):
        return []

    items: list[ExtractedItem] = []
    for index, line in enumerate(lines):
        if not isinstance(line, dict) or not line.get("name"):
            continue
        served = served_identity(line)
        quantity, unit = receipt_line_quantity(
            line.get("quantity"), line.get("weight_kg")
        )
        # A shop sells apples by the kilo; the cook counts them. Show pieces, but keep what
        # the receipt printed so the conversion is visible and can be overridden (Q2).
        piece_grams = line.get("piece_grams")
        pack_grams = line.get("pack_grams")
        printed_quantity: float | None = None
        printed_unit: str | None = None
        if unit == "g":
            pieces = grams_to_pieces(quantity, piece_grams)
            if pieces is not None:
                printed_quantity, printed_unit = quantity, unit
                quantity, unit = float(pieces), "pcs"
        elif unit == "pcs" and not piece_grams:
            # The mirror (Q8): the shop counted packs, the cook measures. A piece
            # weight wins, so this only runs when the line has none.
            grams = pieces_to_grams(quantity, pack_grams)
            if grams is not None:
                printed_quantity, printed_unit = quantity, unit
                quantity, unit = grams, "g"
        category = line.get("category")
        # A suggestion's storage is not this line's until it is confirmed (CL8).
        keyed_storage = line.get("product_storage_type") if served.product_id else None
        storage = keyed_storage or storage_type_for_category(category)
        if storage not in ("refrigerator", "freezer", "pantry"):
            storage = storage_type_for_category(category)
        price = line.get("price")
        items.append(
            ExtractedItem(
                index=index,
                name=line["name"],
                price=float(price) if isinstance(price, int | float) else None,
                generic_name=served_generic_name(line),
                quantity=quantity,
                unit=unit,
                product_id=UUID(served.product_id) if served.product_id else None,
                product_name=served.product_name if served.product_id else None,
                suggestion=_suggestion_out(served.suggestion),
                match_score=line.get("match_score"),
                match_confidence=line.get("match_confidence"),
                line_id=line.get("line_id"),
                match_source=served.match_source,
                verified=served.verified,
                suggested_category=category,
                piece_grams=piece_grams,
                pack_grams=pack_grams,
                shelf_life_days=line.get("shelf_life_days"),
                opened_shelf_life_days=line.get("opened_shelf_life_days"),
                non_food=bool(line.get("non_food")),
                printed_quantity=printed_quantity,
                printed_unit=printed_unit,
                storage_type=storage,
                location=location_for_storage(storage),
                recovered=_recovered(line.get("recovered")),
            )
        )
    return items


def method_from_structured(
    structured: dict[str, Any] | None,
) -> tuple[Literal["text", "vision", "heuristic"] | None, str | None]:
    """Read how a receipt was extracted out of ``receipt.ocr_structured``.

    Neither value is a column: the pipeline stores them inside the structured blob.
    """
    method = (structured or {}).get("method")
    reason = (structured or {}).get("fallback_reason")
    return (
        method if method in ("text", "vision", "heuristic") else None,
        reason if isinstance(reason, str) else None,
    )


class GpuWait(BaseModel):
    """Why the queued receipts are not being read: the worker waits for a GPU (GQ2).

    The worker writes it to Redis as JSON and ``services.gpu_wait`` reads it. A time
    without an offset is refused, as it would be shown hours off.
    """

    state: Literal["waiting", "refused"] = Field(
        ...,
        description=(
            "`waiting`: in the GPU queue. `refused`: the queue turned the request down, "
            "so reading has stopped until the settings are put right"
        ),
    )
    since: AwareDatetime = Field(..., description="When this state began")
    predicted_start: AwareDatetime | None = Field(
        None, description="When reading should start; null when the queue cannot say"
    )


class ReceiptBase(BaseModel):
    """Base receipt schema with common fields."""

    store_chain: str | None = Field(
        None, description="Chain key (e.g. s-group) or manual value"
    )
    purchase_date: date | None = Field(None, description="Purchase date")
    image_path: str = Field(..., description="Path to receipt image")
    batch_id: UUID | None = Field(
        None, description="Batch ID for multi-receipt processing"
    )


class ReceiptCreate(ReceiptBase):
    """Schema for creating a new receipt."""

    pass


class ReceiptUpdate(BaseModel):
    """Schema for updating a receipt."""

    store_chain: str | None = None
    purchase_date: date | None = None
    processing_status: ReceiptStatus | None = None


class ReceiptResponse(ReceiptBase):
    """Schema for receipt API responses."""

    id: UUID
    ocr_raw_text: str | None = Field(None, description="Raw OCR or PDF text")
    content_sha256: str | None = Field(None, description="SHA-256 of the uploaded file")
    ocr_structured: dict[str, Any] | None = Field(
        None, description="Stored extraction (debugging)"
    )
    processing_status: ReceiptStatus = Field(..., description="Processing status")
    error: str | None = Field(None, description="Last processing failure, if any")
    queued_at: datetime | None = Field(None, description="When it entered the queue")
    processing_started_at: datetime | None = Field(
        None, description="When the worker started reading it"
    )
    items_extracted: int = Field(0, description="Number of items extracted")
    items_matched: int = Field(0, description="Number of items matched to products")
    extraction_method: Literal["text", "vision", "heuristic"] | None = Field(
        None,
        description="text or vision: the model; heuristic: the fallback line parser",
    )
    fallback_reason: str | None = Field(
        None,
        description=(
            "Why the heuristic parser was used instead of the model, or what the "
            "completeness check recovered or found not adding up (Q27)"
        ),
    )
    completeness: Completeness | None = Field(
        None,
        description="How completely the model read the receipt; null before Q27",
    )
    items: list[ExtractedItem] = Field(default_factory=list)
    gpu_wait: GpuWait | None = Field(
        None,
        description=(
            "Set on a `queued` receipt while the reader waits for a GPU (GQ2); filled by "
            "the GET endpoints"
        ),
    )
    created_at: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def derive_items(self) -> "ReceiptResponse":
        # Preserve already-derived items (e.g. with response-time display names attached,
        # FI1) when FastAPI re-validates a ReceiptResponse instance.
        if not self.items:
            self.items = items_from_structured(self.ocr_structured)
        self.completeness = completeness_from_structured(self.ocr_structured)
        self.extraction_method, self.fallback_reason = method_from_structured(
            self.ocr_structured
        )
        return self


class ReceiptSummary(BaseModel):
    """One receipt as the receipts list shows it (MVP-R8).

    The iPad polls the list, so it deliberately leaves out ``ocr_raw_text``,
    ``ocr_structured`` and the derived ``items``: on a real receipt those are tens of
    kilobytes each, and the list only renders counts and a status.
    """

    id: UUID
    store_chain: str | None = None
    purchase_date: date | None = None
    processing_status: ReceiptStatus
    error: str | None = None
    queued_at: datetime | None = None
    processing_started_at: datetime | None = None
    items_extracted: int = 0
    items_matched: int = 0
    extraction_method: Literal["text", "vision", "heuristic"] | None = None
    fallback_reason: str | None = None
    gpu_wait: GpuWait | None = Field(
        None, description="As on the receipt itself; `queued` receipts only (GQ2)"
    )
    created_at: datetime

    # Read to derive the two fields above; never serialised
    ocr_structured: dict[str, Any] | None = Field(None, exclude=True)

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def derive_method(self) -> "ReceiptSummary":
        self.extraction_method, self.fallback_reason = method_from_structured(
            self.ocr_structured
        )
        return self


class ConfirmedItemCreate(BaseModel):
    """One reviewed receipt item to add to inventory.

    Three ways to say what it is (RV1):

    - a certain match kept, or a product the cook picked: ``product_id`` alone;
    - the served ``suggestion`` left alone: ``product_id`` and ``untouched_suggestion``;
    - a new product: ``name`` and ``category``, which default to the receipt line's generic
      name and category. A name that already belongs to a product (its canonical name or one
      the cook taught) joins that product instead.

    ``line_id`` or ``index`` names the receipt line, so its printed name is learned as an
    alias.
    """

    index: int | None = Field(
        None,
        ge=0,
        description=(
            "Receipt line by position; its printed name is learned as an alias. "
            "Prefer `line_id`, which does not shift when a line is unreadable"
        ),
    )
    line_id: UUID | None = Field(
        None,
        description="Receipt line by identity; wins over `index` when both are given",
    )
    product_id: UUID | None = Field(None, description="Existing product")
    accepted_suggestion: bool = Field(
        False,
        description=(
            "The product is the line's served suggestion, which the cook accepted with a "
            "tap (CL8). Kept for older clients; `untouched_suggestion` wins over it"
        ),
    )
    untouched_suggestion: bool = Field(
        False,
        description=(
            "Sent with `product_id`: the uncertain match the screen pre-selected, which "
            "the cook left alone. It is stocked, but its printed name is verified only "
            "once confirmed untouched on a second receipt (RV1). Leave it out for a "
            "product the cook picked, even when that is the suggested one"
        ),
    )
    name: str | None = Field(
        None, description="Name for a new product when product_id is not given"
    )
    category: str | None = Field(None, description="Category id for a new product")
    quantity: float = Field(..., gt=0, description="Quantity to add")
    unit: str = Field(
        ..., description="Unit: dl, tsp, tbsp, g, pcs (others convert on write)"
    )
    purchase_date: date = Field(..., description="Purchase date for expiry calculation")
    expiry_date: date | None = Field(
        None, description="Override; default is purchase date + shelf life"
    )
    location: StorageLocation | None = Field(
        None, description="Override; default follows the product's storage type"
    )

    @model_validator(mode="after")
    def identifies_a_product(self) -> "ConfirmedItemCreate":
        if self.name is not None and not self.name.strip():
            self.name = None
        if (
            self.product_id is None
            and self.name is None
            and self.index is None
            and self.line_id is None
        ):
            raise ValueError("Each item needs a product_id, name, index or line_id")
        return self

    @model_validator(mode="after")
    def canonical_units(self) -> "ConfirmedItemCreate":
        from app.domain.units import canonical_factor, to_canonical_decimal

        _, canonical = canonical_factor(self.unit)
        converted = to_canonical_decimal(Decimal(str(self.quantity)), self.unit)
        self.quantity = float(converted) if converted is not None else self.quantity
        self.unit = canonical
        return self


class ReceiptConfirmRequest(BaseModel):
    """Schema for receipt confirmation request."""

    items: list[ConfirmedItemCreate] = Field(
        ..., description="Confirmed items to add to inventory"
    )
    non_food_indexes: list[int] = Field(
        default_factory=list,
        description="Lines the cook says are not food; their names are remembered (Q1)",
    )


class ReceiptConfirmResponse(BaseModel):
    """Schema for receipt confirmation response."""

    success: bool = Field(..., description="Whether confirmation succeeded")
    items_created: int = Field(0, description="Number of inventory items created")
    products_created: int = Field(0, description="New generic products created")
    aliases_learned: int = Field(0, description="Printed names learned or reinforced")
    error: str | None = Field(None, description="Error message if confirmation failed")


class ItemSourceResponse(BaseModel):
    """Which receipt line an inventory item was confirmed from (Q26).

    `GET /api/inventory/{item_id}/source`; null when the item has no receipt, or the
    receipt it names is gone. `line_text`/`line_index` are null for an item confirmed
    before this was tracked, or one added without a line - the sheet then shows the
    receipt alone.
    """

    receipt_id: UUID
    store_chain: str | None = Field(None, description="Chain key or manual value")
    purchase_date: date | None = Field(None, description="Purchase date")
    line_text: str | None = Field(None, description="The printed line, as read")
    line_index: int | None = Field(
        None, description="The line's stable raw position in ocr_structured"
    )

    model_config = {"from_attributes": True}


# How a receipt line's outcome reads on the audit view (Q28). `pending`: the receipt has
# not been confirmed yet. `stocked`: it became one or more inventory items. `household`:
# folded away as non-food. `skipped`: neither - the cook left it out. `removed`: it was
# stocked at confirm, but every item it produced has since been hard-deleted - there is no
# inventory_item row left to point at, only the mark confirm left on the line itself.
ReceiptLineOutcome = Literal["pending", "stocked", "household", "skipped", "removed"]


class ReceiptAuditItemRef(BaseModel):
    """One inventory item this receipt (or receipt line) produced."""

    id: UUID
    product_id: UUID | None = None
    product_name: str | None = None
    product_display_names: dict[str, str] = Field(
        default_factory=dict,
        description="Stocked product's display names by language code (FI1)",
    )


class ReceiptAuditLine(BaseModel):
    """One printed receipt line and what became of it (Q28)."""

    index: int = Field(..., description="The line's stable raw position")
    name: str = Field(..., description="Product name as printed")
    price: float | None = Field(None, description="The line total as printed")
    outcome: ReceiptLineOutcome
    items: list[ReceiptAuditItemRef] = Field(
        default_factory=list, description="Set when outcome is 'stocked'"
    )
    reanalysed: bool = Field(
        False, description="The cook asked the model again for this line alone (Q38)"
    )
    reanalyse_hint: str | None = Field(
        None,
        description="The cook's hint on the re-analyse that last touched this line",
    )


class ReceiptAuditResponse(BaseModel):
    """Everything the cook can check about how a receipt became stock (Q28).

    `GET /api/receipts/{id}/audit`, for any processing status. The original file is
    served separately, at `GET /api/receipts/{id}/file`.
    """

    id: UUID
    store_chain: str | None = None
    purchase_date: date | None = None
    processing_status: ReceiptStatus
    created_at: datetime
    ocr_raw_text: str | None = Field(None, description="Raw OCR or PDF text")
    model_raw_answer: str | None = Field(
        None, description="The model's raw completion, when stored (#131)"
    )
    model_raw_answer_retry: str | None = Field(
        None,
        description=(
            "The targeted re-read's raw completion (Q27), when the first read missed "
            "lines and a second call was needed"
        ),
    )
    file_content_type: str | None = Field(
        None,
        description=(
            "Content-Type GET /file would serve; null if the stored file is gone, so "
            "the viewer knows whether to render an <img> or a PDF viewer"
        ),
    )
    lines: list[ReceiptAuditLine] = Field(default_factory=list)
    unlinked_items: list[ReceiptAuditItemRef] = Field(
        default_factory=list,
        description=(
            "Items created from this receipt before its line index was tracked; "
            "shown as 'created from this receipt (line unknown)'"
        ),
    )


# The cook's hint outranks the printed text (Q38); a longer one is more likely pasted
# junk than a real answer, and the service - not this schema - is where that becomes a
# precise 400 rather than FastAPI's generic 422.
REANALYSE_HINT_MAX_LENGTH = 200


class ReanalyseLineRequest(BaseModel):
    """`POST /api/receipts/{id}/lines/{line_id}/reanalyse` (Q38).

    An empty or whitespace-only hint is the same as no hint at all. The length limit is
    enforced in `services/receipt_line_reanalyse.py`, which answers 400 for a hint over
    `REANALYSE_HINT_MAX_LENGTH` characters.
    """

    hint: str | None = Field(
        None, description="What the cook says this line actually is, e.g. 'cashew nuts'"
    )

    @model_validator(mode="after")
    def trim_hint(self) -> "ReanalyseLineRequest":
        if self.hint is not None:
            trimmed = self.hint.strip()
            self.hint = trimmed or None
        return self
