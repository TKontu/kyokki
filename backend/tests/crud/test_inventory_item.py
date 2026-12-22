"""SL2: re-dating food taken out of the freezer, plus undo snapshot support."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.inventory_item import (
    apply_snapshot,
    get_inventory_item,
    snapshot,
    update_inventory_item,
)
from app.db.seed_categories import seed_categories
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.schemas.inventory_item import InventoryItemUpdate, QuickAddRequest
from app.services.quick_add import quick_add


@pytest.fixture
async def db(db_session: AsyncSession) -> AsyncSession:
    await seed_categories(db_session)
    await db_session.commit()
    return db_session


async def _meat_product(db: AsyncSession, **overrides) -> ProductMaster:
    product = ProductMaster(
        **{
            "id": uuid4(),
            "canonical_name": f"Ground beef {uuid4()}",
            "category": "meat",
            "storage_type": "refrigerator",
            "default_shelf_life_days": 5,
            "unit_type": "weight",
            "default_unit": "g",
            **overrides,
        }
    )
    db.add(product)
    await db.commit()
    return product


async def _fridge_item(
    db: AsyncSession, product: ProductMaster, **overrides
) -> InventoryItem:
    today = date.today()
    item = InventoryItem(
        **{
            "id": uuid4(),
            "product_master_id": product.id,
            "initial_quantity": Decimal("400"),
            "current_quantity": Decimal("400"),
            "unit": "g",
            "status": "sealed",
            "purchase_date": today,
            "expiry_date": today + timedelta(days=5),
            "expiry_source": "calculated",
            "location": "main_fridge",
            **overrides,
        }
    )
    db.add(item)
    await db.commit()
    return item


class TestFreezerThawDates:
    @pytest.mark.parametrize("original_source", ["calculated", "manual"])
    async def test_same_day_move_back_restores_original_date_and_source(
        self, db: AsyncSession, original_source: str
    ) -> None:
        today = date.today()
        original_expiry = today + timedelta(days=7)
        product = await _meat_product(db)
        item = await _fridge_item(
            db,
            product,
            expiry_date=original_expiry,
            expiry_source=original_source,
        )

        frozen, _ = await update_inventory_item(
            db, item.id, InventoryItemUpdate(location="freezer")
        )
        assert frozen is not None
        assert frozen.expiry_date == today + timedelta(days=180)
        assert frozen.expiry_source == "frozen"
        assert frozen.frozen_at == today
        assert frozen.pre_freeze_expiry_date == original_expiry
        assert frozen.pre_freeze_expiry_source == original_source

        restored, _ = await update_inventory_item(
            db, item.id, InventoryItemUpdate(location="main_fridge")
        )
        assert restored is not None
        assert restored.expiry_date == original_expiry
        assert restored.expiry_source == original_source
        assert restored.frozen_at is None
        assert restored.pre_freeze_expiry_date is None
        assert restored.pre_freeze_expiry_source is None

    async def test_later_day_thaw_caps_expiry_at_three_days(
        self, db: AsyncSession
    ) -> None:
        today = date.today()
        product = await _meat_product(db)
        item = await _fridge_item(db, product)

        frozen, _ = await update_inventory_item(
            db, item.id, InventoryItemUpdate(location="freezer")
        )
        assert frozen is not None

        # Simulate having been frozen 2 days ago
        frozen.frozen_at = today - timedelta(days=2)
        await db.commit()

        thawed, _ = await update_inventory_item(
            db, item.id, InventoryItemUpdate(location="main_fridge")
        )
        assert thawed is not None
        assert thawed.expiry_date == today + timedelta(days=3)
        assert thawed.expiry_source == "frozen"
        assert thawed.frozen_at is None
        assert thawed.pre_freeze_expiry_date is None
        assert thawed.pre_freeze_expiry_source is None

    async def test_legacy_frozen_item_without_frozen_at_caps_at_three_days(
        self, db: AsyncSession
    ) -> None:
        today = date.today()
        product = await _meat_product(db)
        item = await _fridge_item(
            db,
            product,
            location="freezer",
            expiry_date=today + timedelta(days=150),
            expiry_source="frozen",
            frozen_at=None,
            pre_freeze_expiry_date=None,
            pre_freeze_expiry_source=None,
        )

        thawed, _ = await update_inventory_item(
            db, item.id, InventoryItemUpdate(location="main_fridge")
        )
        assert thawed is not None
        assert thawed.expiry_date == today + timedelta(days=3)
        assert thawed.expiry_source == "frozen"
        assert thawed.frozen_at is None

    async def test_thaw_cap_never_extends_shorter_expiry(
        self, db: AsyncSession
    ) -> None:
        today = date.today()
        short_expiry = today + timedelta(days=1)
        product = await _meat_product(db)
        item = await _fridge_item(
            db,
            product,
            location="freezer",
            expiry_date=short_expiry,
            expiry_source="frozen",
            frozen_at=today - timedelta(days=179),
            pre_freeze_expiry_date=today - timedelta(days=174),
            pre_freeze_expiry_source="calculated",
        )

        thawed, _ = await update_inventory_item(
            db, item.id, InventoryItemUpdate(location="main_fridge")
        )
        assert thawed is not None
        assert thawed.expiry_date == short_expiry
        assert thawed.expiry_source == "frozen"
        assert thawed.frozen_at is None
        assert thawed.pre_freeze_expiry_date is None
        assert thawed.pre_freeze_expiry_source is None

    async def test_sl1_direct_add_to_freezer_moved_same_day_restores_fridge_expiry(
        self, db: AsyncSession
    ) -> None:
        today = date.today()
        product = await _meat_product(db, default_shelf_life_days=5)

        with patch(
            "app.services.quick_add.broadcast_inventory_update",
            new_callable=AsyncMock,
        ):
            result = await quick_add(
                db,
                QuickAddRequest(
                    product_id=product.id,
                    quantity=Decimal("400"),
                    unit="g",
                    purchase_date=today,
                    location="freezer",
                ),
            )

        added = result.item
        assert added.expiry_date == today + timedelta(days=180)
        assert added.expiry_source == "frozen"
        assert added.frozen_at == today
        assert added.pre_freeze_expiry_date == today + timedelta(days=5)
        assert added.pre_freeze_expiry_source == "calculated"

        restored, _ = await update_inventory_item(
            db, added.id, InventoryItemUpdate(location="main_fridge")
        )
        assert restored is not None
        assert restored.expiry_date == today + timedelta(days=5)
        assert restored.expiry_source == "calculated"
        assert restored.frozen_at is None
        assert restored.pre_freeze_expiry_date is None
        assert restored.pre_freeze_expiry_source is None

    async def test_sl1_direct_add_to_freezer_moved_later_day_caps_at_three_days(
        self, db: AsyncSession
    ) -> None:
        today = date.today()
        product = await _meat_product(db, default_shelf_life_days=5)

        with patch(
            "app.services.quick_add.broadcast_inventory_update",
            new_callable=AsyncMock,
        ):
            result = await quick_add(
                db,
                QuickAddRequest(
                    product_id=product.id,
                    quantity=Decimal("400"),
                    unit="g",
                    purchase_date=today - timedelta(days=10),
                    location="freezer",
                ),
            )

        added = result.item
        assert added.frozen_at == today - timedelta(days=10)

        thawed, _ = await update_inventory_item(
            db, added.id, InventoryItemUpdate(location="main_fridge")
        )
        assert thawed is not None
        assert thawed.expiry_date == today + timedelta(days=3)
        assert thawed.expiry_source == "frozen"
        assert thawed.frozen_at is None
        assert thawed.pre_freeze_expiry_date is None
        assert thawed.pre_freeze_expiry_source is None

    async def test_explicit_expiry_date_in_same_patch_wins_and_clears_tracking(
        self, db: AsyncSession
    ) -> None:
        today = date.today()
        chosen_date = today + timedelta(days=6)
        product = await _meat_product(db)
        item = await _fridge_item(db, product)

        frozen, _ = await update_inventory_item(
            db, item.id, InventoryItemUpdate(location="freezer")
        )
        assert frozen is not None
        assert frozen.frozen_at == today

        moved, _ = await update_inventory_item(
            db,
            item.id,
            InventoryItemUpdate(location="main_fridge", expiry_date=chosen_date),
        )
        assert moved is not None
        assert moved.expiry_date == chosen_date
        assert moved.expiry_source == "frozen"
        assert moved.frozen_at is None
        assert moved.pre_freeze_expiry_date is None
        assert moved.pre_freeze_expiry_source is None


class TestFreezerSnapshot:
    async def test_snapshot_and_apply_snapshot_preserve_freeze_tracking(
        self, db: AsyncSession
    ) -> None:
        today = date.today()
        product = await _meat_product(db)
        item = await _fridge_item(
            db,
            product,
            location="freezer",
            expiry_date=today + timedelta(days=180),
            expiry_source="frozen",
            frozen_at=today,
            pre_freeze_expiry_date=today + timedelta(days=5),
            pre_freeze_expiry_source="calculated",
        )
        loaded = await get_inventory_item(db, item.id)
        assert loaded is not None

        saved = snapshot(loaded)
        assert saved["frozen_at"] == today.isoformat()
        assert (
            saved["pre_freeze_expiry_date"] == (today + timedelta(days=5)).isoformat()
        )
        assert saved["pre_freeze_expiry_source"] == "calculated"

        loaded.location = "main_fridge"
        loaded.expiry_date = today + timedelta(days=5)
        loaded.expiry_source = "calculated"
        loaded.frozen_at = None
        loaded.pre_freeze_expiry_date = None
        loaded.pre_freeze_expiry_source = None

        apply_snapshot(loaded, saved)
        assert loaded.location == "freezer"
        assert loaded.expiry_date == today + timedelta(days=180)
        assert loaded.expiry_source == "frozen"
        assert loaded.frozen_at == today
        assert loaded.pre_freeze_expiry_date == today + timedelta(days=5)
        assert loaded.pre_freeze_expiry_source == "calculated"

    def test_apply_snapshot_handles_legacy_snapshots_without_freeze_keys(self) -> None:
        today = date.today()
        item = InventoryItem(
            id=uuid4(),
            product_master_id=uuid4(),
            initial_quantity=Decimal("400"),
            current_quantity=Decimal("200"),
            unit="g",
            status="partial",
            purchase_date=today,
            expiry_date=today + timedelta(days=180),
            expiry_source="frozen",
            frozen_at=today,
            pre_freeze_expiry_date=today + timedelta(days=5),
            pre_freeze_expiry_source="calculated",
            location="freezer",
        )
        legacy_snapshot = {
            "current_quantity": "400",
            "initial_quantity": "400",
            "status": "sealed",
            "opened_date": None,
            "expiry_date": (today + timedelta(days=5)).isoformat(),
            "expiry_source": "calculated",
            "location": "main_fridge",
            "consumed_at": None,
        }

        apply_snapshot(item, legacy_snapshot)
        assert item.current_quantity == Decimal("400")
        assert item.status == "sealed"
        assert item.expiry_date == today + timedelta(days=5)
        assert item.expiry_source == "calculated"
        assert item.location == "main_fridge"
        assert item.frozen_at is None
        assert item.pre_freeze_expiry_date is None
        assert item.pre_freeze_expiry_source is None
