import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base_class import Base


class InventoryItem(Base):
    """Individual items in the refrigerator/freezer/pantry.

    Tracks quantity, expiry, and status of actual physical items.
    Uses approximate quantity tracking (1/4, 1/2, 3/4).
    """

    __tablename__ = "inventory_item"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    product_master_id = Column(
        UUID(as_uuid=True), ForeignKey("product_master.id"), nullable=False, index=True
    )
    receipt_id = Column(
        UUID(as_uuid=True), ForeignKey("receipt.id"), nullable=True, index=True
    )
    # The receipt line this item was confirmed from (Q26): the stable raw position in
    # `receipt.ocr_structured`'s line list, not the readable-only position `ExtractedItem.index`
    # sends. NULL for a hand-added item, or one confirmed before this column existed - those
    # show the receipt without the line (no backfill).
    receipt_line_index = Column(Integer, nullable=True)
    # The printed name as read, capped, kept alongside the index so the item's sheet still
    # reads right if `ocr_structured` is ever re-read differently.
    receipt_line_text = Column(Text, nullable=True)
    # The line's own `line_id` in `receipt.ocr_structured` (CL8): survives a re-read that
    # moves the line to another position. Backfilled from `receipt_line_index` where the
    # stored line still carries one.
    receipt_line_id = Column(UUID(as_uuid=True), nullable=True)
    # How this item came to be on its product, and by which key (CL8 provenance, filled in by
    # the identity lane; NULL until then): `docs/PRODUCT_IDENTITY_SPEC.md`.
    join_source = Column(String, nullable=True)
    join_key = Column(String, nullable=True)

    # Quantity (approximate tracking)
    initial_quantity = Column(Numeric(10, 2), nullable=False)
    current_quantity = Column(Numeric(10, 2), nullable=False)
    unit = Column(String, nullable=False)  # dl, tsp, tbsp, g, pcs (MVP-U1)

    # Status
    status = Column(
        String, nullable=False, default="sealed", index=True
    )  # sealed, opened, partial, empty, discarded
    purchase_date = Column(Date, nullable=True)
    expiry_date = Column(Date, nullable=False, index=True)
    expiry_source = Column(
        String, nullable=False, default="calculated"
    )  # scanned, calculated, manual, frozen - schemas.inventory_item.ExpirySource
    opened_date = Column(Date, nullable=True)
    # Freezer thaw tracking (SL2): when the item entered the freezer and what expiry it
    # had beforehand, so a same-day unfreeze restores the old date and a later thaw caps it.
    frozen_at = Column(Date, nullable=True)
    pre_freeze_expiry_date = Column(Date, nullable=True)
    pre_freeze_expiry_source = Column(String, nullable=True)

    # Tracking
    batch_number = Column(String, nullable=True)  # From GS1 DataMatrix
    location = Column(
        String, nullable=False, default="main_fridge"
    )  # main_fridge, freezer, pantry
    notes = Column(Text, nullable=True)

    # Timestamps
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    consumed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    product_master = relationship("ProductMaster", back_populates="inventory_items")
    receipt = relationship("Receipt", back_populates="inventory_items")
    # No delete cascade: the waste record outlives the item (operator, 2026-09-22). The FK is
    # ON DELETE SET NULL, and `passive_deletes` leaves that to the database.
    consumption_logs = relationship(
        "ConsumptionLog",
        back_populates="inventory_item",
        passive_deletes=True,
    )

    # Read-only product details for API responses. Callers must eager-load
    # product_master and product_master.category_rel (see crud.inventory_item);
    # an unloaded relationship raises in async code instead of lazy-loading.
    @property
    def product_name(self) -> str:
        return self.product_master.canonical_name

    @property
    def opened_shelf_life_days(self) -> int | None:
        days = self.product_master.opened_shelf_life_days
        return None if days is None else int(days)

    @property
    def avg_piece_grams(self) -> Decimal | None:
        grams = self.product_master.avg_piece_grams
        return None if grams is None else Decimal(str(grams))

    @property
    def category(self) -> str:
        return self.product_master.category

    @property
    def category_name(self) -> str:
        return self.product_master.category_rel.display_name

    @property
    def category_icon(self) -> str | None:
        return self.product_master.category_rel.icon

    @property
    def product_icon_version(self) -> int | None:
        """The product's generated icon, for its URL (Q18-G2): /products/{id}/icon.png?v=.

        None: the tile shows category_icon.
        """
        version = self.product_master.icon_version
        return None if version is None else int(version)

    @property
    def product_display_names(self) -> dict[str, str]:
        """The product's per-language names (Post-MVP frontier item 13), by language code.

        `ProductMaster.display_name_rows` loads itself (`lazy="selectin"`) however
        `product_master` got here, so this needs no eager-load option added to this
        query's own chain (`crud/inventory_item.py`, a sibling lane's file this round).
        """
        return self.product_master.display_names
