"""SL1: an item added straight to the freezer gets a freezer date.

Moving an item to the freezer re-dates it with the frozen figure (Q12, DEC-10, H52), but an
item *added* there was dated with the fridge figure: produce bought and frozen the same day
got 10 days instead of 240, and the model's later estimate re-dated it with another fridge
figure. Every path that stocks through `build_inventory_item` is covered: quick add, the
agents' stock add and receipt confirm.
"""

from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed_categories import SEED_CATEGORIES, seed_categories
from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.receipt import Receipt
from app.schemas.inventory_item import QuickAddRequest
from app.schemas.receipt import ConfirmedItemCreate, ReceiptStatus
from app.services import stock
from app.services.catalog_estimates import Estimate, estimate_products
from app.services.expiry_recompute import recompute_expiry_for_product
from app.services.quick_add import quick_add
from app.services.receipt_confirm import confirm_receipt

# In the past, so a date counted from today would differ
BOUGHT = date(2026, 9, 1)
SEED = {row["id"]: row for row in SEED_CATEGORIES}
PRODUCE_FRIDGE = SEED["produce"]["default_shelf_life_days"]
PRODUCE_FROZEN = SEED["produce"]["frozen_shelf_life_days"]


@pytest.fixture(autouse=True)
def broadcasts():
    with (
        patch(
            "app.services.receipt_confirm.broadcast_inventory_update",
            new_callable=AsyncMock,
        ),
        patch(
            "app.services.receipt_confirm.broadcast_receipt_status",
            new_callable=AsyncMock,
        ),
        patch(
            "app.services.quick_add.broadcast_inventory_update",
            new_callable=AsyncMock,
        ),
    ):
        yield


@pytest.fixture
async def db(db_session: AsyncSession) -> AsyncSession:
    await seed_categories(db_session)
    await db_session.commit()
    return db_session


async def _product(db: AsyncSession, name: str = "Spinach", **fields) -> ProductMaster:
    product = ProductMaster(
        **{
            "id": uuid4(),
            "canonical_name": name,
            "category": "produce",
            "storage_type": "refrigerator",
            "default_shelf_life_days": 6,
            "unit_type": "count",
            "default_unit": "pcs",
            **fields,
        }
    )
    db.add(product)
    await db.commit()
    return product


async def _receipt(db: AsyncSession) -> Receipt:
    receipt = Receipt(
        id=uuid4(),
        image_path=f"data/receipts/{uuid4()}.pdf",
        store_chain="s-group",
        purchase_date=BOUGHT,
        processing_status=ReceiptStatus.COMPLETED,
        ocr_structured={"method": "text", "lines": []},
        items_extracted=0,
        items_matched=0,
    )
    db.add(receipt)
    await db.commit()
    return receipt


async def _by_quick_add(db: AsyncSession, **fields) -> InventoryItem:
    request = QuickAddRequest(
        **{"quantity": 1, "unit": "pcs", "purchase_date": BOUGHT, **fields}
    )
    return (await quick_add(db, request)).item


async def _by_stock_add(db: AsyncSession, **fields) -> InventoryItem:
    request = QuickAddRequest(
        **{"quantity": 1, "unit": "pcs", "purchase_date": BOUGHT, **fields}
    )
    added = await stock.add_stock(db, request)
    item = await db.get(InventoryItem, added.response.item.id)
    assert item is not None
    return item


async def _by_confirm(db: AsyncSession, **fields) -> InventoryItem:
    receipt = await _receipt(db)
    item = ConfirmedItemCreate(
        **{"quantity": 1, "unit": "pcs", "purchase_date": BOUGHT, **fields}
    )
    result = await confirm_receipt(db, receipt.id, [item])
    return result.inventory_items[0][0]


@pytest.fixture(params=[_by_quick_add, _by_stock_add, _by_confirm])
def add(request):
    """Each way stock is added without a typed date to a shelf the cook names."""
    return request.param


def _dated(item: InventoryItem) -> tuple[int, str]:
    """Days from the purchase date, and where the date came from."""
    return (item.expiry_date - BOUGHT).days, str(item.expiry_source)


class TestAddedStraightToTheFreezer:
    async def test_a_new_product_takes_its_categorys_frozen_figure(self, db, add):
        item = await add(db, name="Kale", category="produce", location="freezer")
        assert _dated(item) == (PRODUCE_FROZEN, "frozen")

    async def test_an_existing_product_does_too(self, db, add):
        product = await _product(db)
        # As a request finds it: nothing loaded, so a lazy load of the category would fail
        db.expunge_all()
        item = await add(db, product_id=product.id, location="freezer")
        assert _dated(item) == (PRODUCE_FROZEN, "frozen")

    async def test_the_products_own_figure_beats_its_categorys(self, db, add):
        product = await _product(db, frozen_shelf_life_days=30)
        item = await add(db, product_id=product.id, location="freezer")
        assert _dated(item) == (30, "frozen")

    async def test_the_products_own_figure_is_enough(self, db, add):
        product = await _product(
            db, "Coffee", category="beverages", frozen_shelf_life_days=60
        )
        item = await add(db, product_id=product.id, location="freezer")
        assert _dated(item) == (60, "frozen")


class TestUnchanged:
    async def test_no_figure_anywhere_invents_nothing(self, db, add):
        product = await _product(
            db, "Squash", category="beverages", default_shelf_life_days=100
        )
        item = await add(db, product_id=product.id, location="freezer")
        assert _dated(item) == (100, "calculated")

    @pytest.mark.parametrize("location", ["freezer", None])
    async def test_a_product_that_lives_in_the_freezer(self, db, add, location):
        """Its ordinary shelf life already says how long it keeps there."""
        product = await _product(
            db,
            "Peas",
            category="frozen",
            storage_type="freezer",
            default_shelf_life_days=300,
            frozen_shelf_life_days=30,
        )
        item = await add(db, product_id=product.id, location=location)
        assert item.location == "freezer"
        assert _dated(item) == (300, "calculated")

    @pytest.mark.parametrize("location", ["main_fridge", "pantry", None])
    async def test_any_other_location(self, db, add, location):
        product = await _product(db, frozen_shelf_life_days=30)
        item = await add(db, product_id=product.id, location=location)
        assert _dated(item) == (6, "calculated")

    async def test_a_frozen_product_put_in_the_fridge(self, db, add):
        product = await _product(
            db,
            "Peas",
            category="frozen",
            storage_type="freezer",
            default_shelf_life_days=300,
        )
        item = await add(db, product_id=product.id, location="main_fridge")
        assert _dated(item) == (300, "calculated")

    async def test_a_typed_date_is_kept_as_typed(self, db, add):
        product = await _product(db, frozen_shelf_life_days=30)
        item = await add(
            db,
            product_id=product.id,
            location="freezer",
            expiry_date=BOUGHT + timedelta(days=77),
        )
        assert _dated(item) == (77, "manual")


class TestTheFrozenDateStays:
    async def test_a_later_estimate_does_not_move_it(self, db, add):
        """Creating a product schedules an estimate, which used to re-date the item."""
        item = await add(db, name="Kale", category="produce", location="freezer")
        product = await db.get(ProductMaster, item.product_master_id)

        with patch(
            "app.services.catalog_estimates.estimate_shelf_lives",
            new_callable=AsyncMock,
            return_value=[
                Estimate(
                    id=str(product.id), shelf_life_days=5, opened_shelf_life_days=None
                )
            ],
        ):
            refresh = await estimate_products(db, [product], apply=True)

        assert product.default_shelf_life_days == 5
        assert refresh.moved == []
        await db.refresh(item)
        assert _dated(item) == (PRODUCE_FROZEN, "frozen")

    async def test_a_later_shelf_life_change_moves_only_the_fridge_item(self, db, add):
        product = await _product(db)
        in_fridge = await add(db, product_id=product.id)
        in_freezer = await add(db, product_id=product.id, location="freezer")

        product.default_shelf_life_days = 3
        moved = await recompute_expiry_for_product(db, product)
        await db.commit()

        assert [row.id for row in moved] == [in_fridge.id]
        await db.refresh(in_freezer)
        assert _dated(in_freezer) == (PRODUCE_FROZEN, "frozen")


@contextmanager
def _statements(db: AsyncSession):
    """The SQL the session sends while this is open."""
    seen: list[str] = []
    engine = db.bind.sync_engine

    def record(conn, cursor, statement, *args):
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


class TestQueriesPerConfirm:
    CATEGORIES = ("produce", "fruits", "meat", "fish", "dairy", "cheese", "bread")

    async def _category_reads(
        self, db: AsyncSession, lines: int, location: str | None, **fields
    ) -> int:
        """How often a confirm of `lines` products, each in the next category, reads them."""
        products = [
            await _product(
                db,
                f"Food {uuid4()}",
                category=self.CATEGORIES[i % len(self.CATEGORIES)],
                **fields,
            )
            for i in range(lines)
        ]
        receipt = await _receipt(db)
        items = [
            ConfirmedItemCreate(
                product_id=product.id,
                quantity=1,
                unit="pcs",
                purchase_date=BOUGHT,
                location=location,
            )
            for product in products
        ]
        db.expunge_all()
        with _statements(db) as seen:
            await confirm_receipt(db, receipt.id, items)
        return sum("FROM category" in sql for sql in seen)

    async def test_many_freezer_lines_read_the_categories_once(self, db):
        assert await self._category_reads(db, 1, "freezer") == 1
        assert await self._category_reads(db, 14, "freezer") == 1

        dated = (
            await db.execute(
                select(ProductMaster.category, InventoryItem.expiry_date).join(
                    InventoryItem, InventoryItem.product_master_id == ProductMaster.id
                )
            )
        ).all()
        assert len(dated) == 15
        for category, expiry in dated:
            assert (expiry - BOUGHT).days == SEED[category]["frozen_shelf_life_days"]

    async def test_nothing_is_read_when_no_figure_is_needed(self, db):
        assert await self._category_reads(db, 3, None) == 0
        assert (
            await self._category_reads(db, 3, "freezer", frozen_shelf_life_days=30) == 0
        )
