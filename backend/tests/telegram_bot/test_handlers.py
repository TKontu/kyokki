"""One Telegram update in, the right reply and ingest out."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.inventory_item import InventoryItem
from app.models.product_master import ProductMaster
from app.models.product_name import ProductName
from app.models.receipt import Receipt
from app.models.shopping_list_item import ShoppingListItem
from app.schemas.receipt import ReceiptStatus
from app.telegram_bot import messages
from app.telegram_bot.client import TelegramError
from app.telegram_bot.handlers import BotHandler
from app.telegram_bot.nl_router import (
    NLClassifier,
    NLClassifierUnavailable,
    ShoppingAddIntent,
    ShoppingIntent,
)

from .conftest import FakeTelegram

ALLOWED = 1001
STRANGER = 2002
PDF = b"%PDF-1.4 S-kaupat order"


def _update(chat_id: int, **message) -> dict:
    return {
        "update_id": 1,
        "message": {"message_id": 7, "chat": {"id": chat_id}, **message},
    }


def _document(file_id: str = "doc-1", mime: str = "application/pdf", size: int = 100):
    return {
        "file_id": file_id,
        "file_unique_id": f"u-{file_id}",
        "file_name": "tilaus.pdf",
        "mime_type": mime,
        "file_size": size,
    }


class FakeNotifier:
    """Records which acknowledgements the handler asked to update later."""

    def __init__(self):
        self.watched: list[tuple] = []

    async def watch(self, receipt_id, chat_id: int, message_id: int) -> None:
        self.watched.append((receipt_id, chat_id, message_id))

    def empty(self) -> bool:
        return not self.watched


async def _unclear_classifier(_text: str) -> ShoppingIntent:
    return ShoppingIntent(action="unclear", reason="test")


def _handler(
    telegram: FakeTelegram,
    session_factory,
    *,
    nl_classifier: NLClassifier = _unclear_classifier,
) -> tuple[BotHandler, FakeNotifier]:
    notifier = FakeNotifier()
    handler = BotHandler(
        client=telegram,
        session_factory=session_factory,
        notifier=notifier,
        allowed_chat_ids=[ALLOWED],
        nl_classifier=nl_classifier,
    )
    return handler, notifier


async def _receipt_count(db: AsyncSession) -> int:
    return (await db.execute(select(func.count()).select_from(Receipt))).scalar_one()


class TestAccess:
    async def test_unknown_chat_start_replies_with_the_chat_id(self, session_factory):
        telegram = FakeTelegram()
        handler, _ = _handler(telegram, session_factory)

        await handler.handle_update(_update(STRANGER, text="/start"))

        assert telegram.sent == [(STRANGER, messages.unknown_chat_text(STRANGER))]

    async def test_unknown_chat_file_is_ignored(self, session_factory, db_session):
        telegram = FakeTelegram({"doc-1": (PDF, len(PDF))})
        handler, queue = _handler(telegram, session_factory)

        await handler.handle_update(_update(STRANGER, document=_document()))

        assert telegram.sent == []
        assert telegram.downloads == []
        assert queue.empty()
        assert await _receipt_count(db_session) == 0

    async def test_update_without_a_message_is_ignored(self, session_factory):
        telegram = FakeTelegram()
        handler, _ = _handler(telegram, session_factory)

        await handler.handle_update({"update_id": 3, "edited_message": {}})

        assert telegram.sent == []

    async def test_allowed_help_and_empty_text_get_help_while_unclear_plain_text_asks(
        self, session_factory
    ):
        telegram = FakeTelegram()
        handler, _ = _handler(telegram, session_factory)

        await handler.handle_update(_update(ALLOWED, text="/help"))
        await handler.handle_update(_update(ALLOWED, text="   "))
        await handler.handle_update(_update(ALLOWED, text="hello"))

        assert telegram.sent == [
            (ALLOWED, messages.help_text()),
            (ALLOWED, messages.help_text()),
            (ALLOWED, messages.nl_unclear_text()),
        ]

    async def test_plain_text_when_llm_unavailable_returns_fallback(
        self, session_factory
    ):
        async def _broken(_text: str) -> ShoppingIntent:
            raise NLClassifierUnavailable("gateway down")

        telegram = FakeTelegram()
        handler, _ = _handler(telegram, session_factory, nl_classifier=_broken)

        await handler.handle_update(_update(ALLOWED, text="lisää maitoa"))

        assert telegram.sent == [(ALLOWED, messages.nl_unavailable_text())]


class TestFiles:
    async def test_pdf_is_ingested_acknowledged_and_queued(
        self, session_factory, db_session
    ):
        telegram = FakeTelegram({"doc-1": (PDF, len(PDF))})
        handler, queue = _handler(telegram, session_factory)

        await handler.handle_update(_update(ALLOWED, document=_document()))

        receipt = (await db_session.execute(select(Receipt))).scalar_one()
        assert receipt.image_path.endswith(".pdf")
        # The worker service reads it from the database queue (MVP-R3)
        assert receipt.processing_status == ReceiptStatus.QUEUED
        assert telegram.sent == [(ALLOWED, messages.received_text(0))]
        assert queue.watched == [(receipt.id, ALLOWED, 101)]

    async def test_queue_position_comes_from_the_database(
        self, session_factory, db_session
    ):
        db_session.add(
            Receipt(
                id=uuid4(),
                image_path="data/receipts/other.pdf",
                processing_status=ReceiptStatus.PROCESSING,
                queued_at=datetime.now(UTC) - timedelta(minutes=1),
                processing_started_at=datetime.now(UTC),
                items_extracted=0,
                items_matched=0,
            )
        )
        await db_session.commit()
        telegram = FakeTelegram({"doc-1": (PDF, len(PDF))})
        handler, _ = _handler(telegram, session_factory)

        await handler.handle_update(_update(ALLOWED, document=_document("doc-1")))

        assert telegram.sent == [(ALLOWED, messages.received_text(1))]

    async def test_queue_position_is_reported(self, session_factory):
        telegram = FakeTelegram(
            {"doc-1": (PDF, len(PDF)), "doc-2": (PDF + b"2", len(PDF) + 1)}
        )
        handler, _ = _handler(telegram, session_factory)

        await handler.handle_update(_update(ALLOWED, document=_document("doc-1")))
        await handler.handle_update(_update(ALLOWED, document=_document("doc-2")))

        assert telegram.sent[1] == (ALLOWED, messages.received_text(1))

    async def test_photo_uses_the_largest_size(self, session_factory, db_session):
        telegram = FakeTelegram(
            {"small": (b"small jpeg", 10), "large": (b"large jpeg", 900)}
        )
        handler, queue = _handler(telegram, session_factory)
        photo = [
            {"file_id": "small", "file_unique_id": "s", "width": 90, "file_size": 10},
            {
                "file_id": "large",
                "file_unique_id": "l",
                "width": 1080,
                "file_size": 900,
            },
        ]

        await handler.handle_update(_update(ALLOWED, photo=photo))

        assert telegram.downloads == ["path/large"]
        receipt = (await db_session.execute(select(Receipt))).scalar_one()
        assert receipt.image_path.endswith(".jpg")
        assert not queue.empty()

    async def test_unsupported_document_is_refused(self, session_factory, db_session):
        telegram = FakeTelegram({"doc-1": (b"PK zip", 6)})
        handler, queue = _handler(telegram, session_factory)

        await handler.handle_update(
            _update(ALLOWED, document=_document(mime="application/zip"))
        )

        assert telegram.sent == [(ALLOWED, messages.unsupported_text())]
        assert telegram.downloads == []
        assert queue.empty()
        assert await _receipt_count(db_session) == 0

    async def test_too_large_file_is_refused_before_download(
        self, session_factory, db_session
    ):
        size = 25 * 1024 * 1024
        telegram = FakeTelegram({"doc-1": (PDF, size)})
        handler, queue = _handler(telegram, session_factory)

        await handler.handle_update(_update(ALLOWED, document=_document(size=size)))

        assert telegram.sent == [(ALLOWED, messages.too_large_text())]
        assert telegram.downloads == []
        assert queue.empty()
        assert await _receipt_count(db_session) == 0

    async def test_same_file_twice_is_a_duplicate(self, session_factory, db_session):
        telegram = FakeTelegram(
            {"doc-1": (PDF, len(PDF)), "doc-again": (PDF, len(PDF))}
        )
        handler, queue = _handler(telegram, session_factory)

        await handler.handle_update(_update(ALLOWED, document=_document("doc-1")))
        await handler.handle_update(_update(ALLOWED, document=_document("doc-again")))

        assert await _receipt_count(db_session) == 1
        assert len(queue.watched) == 1
        assert telegram.sent[1][1].startswith("Kuitti on jo vastaanotettu")

    async def test_download_failure_replies_and_queues_nothing(
        self, session_factory, db_session
    ):
        class Broken(FakeTelegram):
            async def download_file(self, file_path: str) -> bytes:
                raise TelegramError("Telegram download failed")

        telegram = Broken({"doc-1": (PDF, len(PDF))})
        handler, queue = _handler(telegram, session_factory)

        await handler.handle_update(_update(ALLOWED, document=_document()))

        assert telegram.sent[0][1].startswith(
            "Tiedoston lataus Telegramista epäonnistui"
        )
        assert queue.empty()
        assert await _receipt_count(db_session) == 0


class TestPlainFinnishStockQuestions:
    async def test_plain_stock_and_expiring_questions_never_mutate_or_clobber_undo(
        self, session_factory, db_session, sample_category
    ):
        milk = ProductMaster(
            id=uuid4(),
            canonical_name="Maito",
            category="dairy",
            storage_type="refrigerator",
            default_shelf_life_days=7,
            unit_type="volume",
            default_unit="dl",
        )
        cheese = ProductMaster(
            id=uuid4(),
            canonical_name="Juusto",
            category="dairy",
            storage_type="refrigerator",
            default_shelf_life_days=14,
            unit_type="weight",
            default_unit="g",
        )
        db_session.add_all(
            [
                milk,
                cheese,
                ProductName(
                    product_master_id=milk.id, name="maito", source="canonical"
                ),
                ProductName(
                    product_master_id=cheese.id, name="juusto", source="canonical"
                ),
            ]
        )
        await db_session.flush()
        db_session.add_all(
            [
                InventoryItem(
                    id=uuid4(),
                    product_master_id=milk.id,
                    initial_quantity=Decimal("10"),
                    current_quantity=Decimal("10"),
                    unit="dl",
                    status="sealed",
                    expiry_date=date.today() + timedelta(days=1),
                    location="main_fridge",
                ),
                InventoryItem(
                    id=uuid4(),
                    product_master_id=cheese.id,
                    initial_quantity=Decimal("300"),
                    current_quantity=Decimal("300"),
                    unit="g",
                    status="sealed",
                    expiry_date=date.today() + timedelta(days=6),
                    location="main_fridge",
                ),
            ]
        )
        await db_session.commit()

        async def _classify(text: str) -> ShoppingIntent:
            mapping = {
                "lisää leipää": ShoppingIntent(
                    action="add", items=[ShoppingAddIntent(name="leipä")]
                ),
                "onko meillä maitoa?": ShoppingIntent(action="stock", query="maito"),
                "mitä meillä on varastossa?": ShoppingIntent(
                    action="stock", query=None
                ),
                "mikä vanhenee?": ShoppingIntent(action="expiring", days=None),
                "mikä vanhenee viikon sisällä?": ShoppingIntent(
                    action="expiring", days=7
                ),
                "onko meillä kaviaaria?": ShoppingIntent(
                    action="stock", query="kaviaari"
                ),
            }
            return mapping.get(text, ShoppingIntent(action="unclear"))

        telegram = FakeTelegram()
        handler, _ = _handler(telegram, session_factory, nl_classifier=_classify)

        with patch(
            "app.telegram_bot.commands.broadcast_shopping_list_update",
            new_callable=AsyncMock,
        ):
            # 1. Create a shopping-list undo entry first
            await handler.handle_update(_update(ALLOWED, text="lisää leipää"))
            # 2. Ask plain Finnish stock & expiring questions
            await handler.handle_update(_update(ALLOWED, text="onko meillä maitoa?"))
            await handler.handle_update(
                _update(ALLOWED, text="mitä meillä on varastossa?")
            )
            await handler.handle_update(_update(ALLOWED, text="mikä vanhenee?"))
            await handler.handle_update(
                _update(ALLOWED, text="mikä vanhenee viikon sisällä?")
            )
            await handler.handle_update(_update(ALLOWED, text="onko meillä kaviaaria?"))
            # 3. Verify /peru still undoes the earlier shopping add
            await handler.handle_update(_update(ALLOWED, text="/peru"))

        replies = [text for _, text in telegram.sent]

        # "onko meillä maitoa?"
        assert replies[1].startswith("Ymmärsin: tarkista varasto (maito).")
        assert "Maito: 10 dl (jääkaappi)" in replies[1]
        assert "huomenna" in replies[1]
        assert "/peru" not in replies[1]

        # "mitä meillä on varastossa?"
        assert replies[2].startswith("Ymmärsin: näytä varasto.")
        assert "Maito — 10 dl" in replies[2]
        assert "Juusto — 300 g" in replies[2]
        assert "/peru" not in replies[2]

        # "mikä vanhenee?" (default 3 days -> Maito only)
        assert replies[3].startswith("Ymmärsin: näytä pian vanhenevat tuotteet.")
        assert "Maito — huomenna" in replies[3]
        assert "Juusto" not in replies[3]
        assert "/peru" not in replies[3]

        # "mikä vanhenee viikon sisällä?" (7 days -> Maito + Juusto)
        assert replies[4].startswith("Ymmärsin: näytä vanhenevat tuotteet (7 pv).")
        assert "Maito — huomenna" in replies[4]
        assert "Juusto —" in replies[4]
        assert "/peru" not in replies[4]

        # "onko meillä kaviaaria?" -> exact-key miss, no product created
        assert replies[5].startswith("Ymmärsin: tarkista varasto (kaviaari).")
        assert messages.stock_not_found_text("kaviaari") in replies[5]
        assert "/peru" not in replies[5]

        # Undo still worked on the shopping item
        assert replies[6].startswith("Peruttu: poistettu listalta")
        shopping_count = (
            await db_session.execute(select(func.count()).select_from(ShoppingListItem))
        ).scalar_one()
        assert shopping_count == 0
        # Inventory and ProductMaster counts untouched
        product_count = (
            await db_session.execute(select(func.count()).select_from(ProductMaster))
        ).scalar_one()
        inventory_count = (
            await db_session.execute(select(func.count()).select_from(InventoryItem))
        ).scalar_one()
        assert product_count == 2
        assert inventory_count == 2
