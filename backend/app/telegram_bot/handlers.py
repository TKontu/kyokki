"""Turn one Telegram update into a reply and a receipt queued for the worker service."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, cast
from uuid import UUID

import httpx

from app.core.logging import get_logger
from app.models.receipt import Receipt
from app.schemas.receipt import ConfirmedItemCreate, ReceiptResponse, ReceiptStatus
from app.services import gpuqueue, min_stock, receipt_confirm, receipt_queue
from app.services.llm_http import LLMAuthError
from app.services.receipt_ingest import (
    ALLOWED_CONTENT_TYPES,
    UnsupportedReceiptType,
    ingest_receipt_file,
)
from app.services.runout import TZ
from app.telegram_bot import messages
from app.telegram_bot.client import MAX_FILE_BYTES, TelegramError
from app.telegram_bot.commands import Commands, SessionFactory
from app.telegram_bot.nl_router import (
    NLClassifier,
    NLClassifierUnavailable,
    classify_shopping_message,
)

logger = get_logger(__name__)


class BotApi(Protocol):
    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> int: ...

    async def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None: ...

    async def answer_callback_query(
        self, callback_query_id: str, text: str | None = None
    ) -> None: ...

    async def get_file(self, file_id: str) -> dict[str, Any]: ...

    async def download_file(self, file_path: str) -> bytes: ...


class Notifier(Protocol):
    async def watch(self, receipt_id: UUID, chat_id: int, message_id: int) -> None: ...


@dataclass(frozen=True)
class _IncomingFile:
    file_id: str
    filename: str
    content_type: str
    size: int | None


class BotHandler:
    def __init__(
        self,
        client: BotApi,
        session_factory: SessionFactory,
        notifier: Notifier,
        allowed_chat_ids: Iterable[int],
        nl_classifier: NLClassifier | None = None,
        public_url: str | None = None,
    ):
        self.client = client
        self.session_factory = session_factory
        self.notifier = notifier
        self.allowed_chat_ids = frozenset(allowed_chat_ids)
        self.commands = Commands(session_factory)
        self.nl_classifier: NLClassifier = nl_classifier or classify_shopping_message
        self.public_url = public_url

    async def handle_update(self, update: dict[str, Any]) -> None:
        callback_query = update.get("callback_query")
        if isinstance(callback_query, dict):
            await self._handle_callback_query(callback_query)
            return

        message = update.get("message")
        if not isinstance(message, dict):
            return
        chat_id = (message.get("chat") or {}).get("id")
        if not isinstance(chat_id, int):
            return
        text = (message.get("text") or "").strip()

        if chat_id not in self.allowed_chat_ids:
            # Log the id only: never the content of a stranger's message
            logger.warning(
                "Message from a chat not in the allowlist", extra={"chat_id": chat_id}
            )
            if text.startswith("/start"):
                await self.client.send_message(
                    chat_id, messages.unknown_chat_text(chat_id)
                )
            return

        incoming = _incoming_file(message)
        if incoming is None:
            if not text:
                reply = messages.help_text()
            elif text.startswith("/"):
                reply = await self.commands.handle(chat_id, text)
            else:
                reply = await self._handle_plain_text(chat_id, text)
            await self.client.send_message(chat_id, reply)
            return
        await self._receive(chat_id, incoming)

    async def _handle_callback_query(self, callback_query: dict[str, Any]) -> None:
        callback_query_id = callback_query.get("id")
        message = callback_query.get("message")
        chat_id = (
            (message.get("chat") or {}).get("id") if isinstance(message, dict) else None
        )
        message_id = message.get("message_id") if isinstance(message, dict) else None
        if not isinstance(chat_id, int):
            return
        if chat_id not in self.allowed_chat_ids:
            logger.warning(
                "Callback query from a chat not in the allowlist",
                extra={"chat_id": chat_id},
            )
            return
        if not isinstance(callback_query_id, str) or not callback_query_id:
            return
        raw_message_id = message_id if isinstance(message_id, int) else None

        data = callback_query.get("data")
        if not isinstance(data, str) or ":" not in data:
            await self._safe_answer_callback(
                callback_query_id, messages.callback_invalid_text()
            )
            return
        action, raw_id = data.split(":", 1)
        if action not in ("rc", "rr"):
            await self._safe_answer_callback(
                callback_query_id, messages.callback_invalid_text()
            )
            return
        try:
            receipt_id = UUID(hex=raw_id)
        except ValueError:
            await self._safe_answer_callback(
                callback_query_id, messages.callback_invalid_text()
            )
            return

        if action == "rr":
            await self._handle_dismiss_to_ipad(
                callback_query_id, chat_id, raw_message_id, receipt_id
            )
            return
        await self._handle_confirm_receipt(
            callback_query_id, chat_id, raw_message_id, receipt_id
        )

    async def _handle_dismiss_to_ipad(
        self,
        callback_query_id: str,
        chat_id: int,
        message_id: int | None,
        receipt_id: UUID,
    ) -> None:
        async with self.session_factory() as db:
            receipt = await db.get(Receipt, receipt_id, populate_existing=True)
            response = (
                ReceiptResponse.model_validate(receipt) if receipt is not None else None
            )
        if response is None:
            text = messages.failure_text("the receipt was deleted")
        else:
            text = messages.with_review_link(
                messages.result_text(response, allow_telegram_confirm=False),
                self.public_url,
                receipt_id,
            )
        await self._safe_answer_callback(
            callback_query_id, messages.callback_dismissed_text()
        )
        await self._safe_edit_message(
            chat_id, message_id, text, reply_markup=messages.EMPTY_REPLY_MARKUP
        )

    async def _handle_confirm_receipt(
        self,
        callback_query_id: str,
        chat_id: int,
        message_id: int | None,
        receipt_id: UUID,
    ) -> None:
        async with self.session_factory() as db:
            receipt = await db.get(Receipt, receipt_id, populate_existing=True)
            if receipt is None:
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_deleted_text()
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.failure_text("the receipt was deleted"),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return
            response = ReceiptResponse.model_validate(receipt)
            if response.processing_status == ReceiptStatus.CONFIRMED:
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_already_confirmed_text()
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.with_review_link(
                        messages.result_text(response, allow_telegram_confirm=False),
                        self.public_url,
                        receipt_id,
                    ),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return
            if response.processing_status != ReceiptStatus.COMPLETED:
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_not_ready_text()
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.receipt_not_ready_text(),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return
            if not messages.is_telegram_confirmable(response):
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_needs_ipad_text()
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.with_review_link(
                        messages.result_text(response, allow_telegram_confirm=False),
                        self.public_url,
                        receipt_id,
                    ),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return

            purchase_date = response.purchase_date or datetime.now(TZ).date()
            food_items = [item for item in response.items if not item.non_food]
            confirmed_items = [
                ConfirmedItemCreate(
                    line_id=item.line_id if item.line_id else None,
                    index=None if item.line_id else item.index,
                    product_id=item.product_id,
                    accepted_suggestion=False,
                    untouched_suggestion=False,
                    name=None,
                    category=None,
                    quantity=item.quantity,
                    unit=item.unit,
                    purchase_date=purchase_date,
                    expiry_date=None,
                    location=None,
                )
                for item in food_items
            ]
            non_food_indexes = [item.index for item in response.items if item.non_food]

            try:
                result = await receipt_confirm.confirm_receipt(
                    db, receipt_id, confirmed_items, non_food_indexes
                )
            except receipt_confirm.ReceiptAlreadyConfirmed:
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_already_confirmed_text()
                )
                confirmed_view = response.model_copy(
                    update={"processing_status": ReceiptStatus.CONFIRMED}
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.with_review_link(
                        messages.result_text(
                            confirmed_view, allow_telegram_confirm=False
                        ),
                        self.public_url,
                        receipt_id,
                    ),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return
            except receipt_confirm.ReceiptNotFound:
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_deleted_text()
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.failure_text("the receipt was deleted"),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return
            except receipt_confirm.ReceiptNotConfirmable:
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_not_ready_text()
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.receipt_not_ready_text(),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return
            except receipt_confirm.InvalidConfirmItem as exc:
                logger.warning(
                    "Telegram receipt confirmation rejected",
                    extra={
                        "receipt_id": str(receipt_id),
                        "chat_id": chat_id,
                        "error": str(exc),
                    },
                )
                await self._safe_answer_callback(
                    callback_query_id, messages.callback_invalid_text()
                )
                await self._safe_edit_message(
                    chat_id,
                    message_id,
                    messages.with_review_link(
                        messages.receipt_confirm_failed_text(),
                        self.public_url,
                        receipt_id,
                    ),
                    reply_markup=messages.EMPTY_REPLY_MARKUP,
                )
                return

            await min_stock.after_stock_increase(
                db,
                [cast(UUID, product.id) for _item, product in result.inventory_items],
            )

        logger.info(
            "Receipt confirmed from Telegram",
            extra={
                "receipt_id": str(receipt_id),
                "chat_id": chat_id,
                "items_created": result.items_created,
            },
        )
        await self._safe_answer_callback(
            callback_query_id, messages.callback_confirmed_text(result.items_created)
        )
        await self._safe_edit_message(
            chat_id,
            message_id,
            messages.with_review_link(
                messages.receipt_confirmed_text(response, result.items_created),
                self.public_url,
                receipt_id,
            ),
            reply_markup=messages.EMPTY_REPLY_MARKUP,
        )

    async def _safe_answer_callback(
        self, callback_query_id: str, text: str | None = None
    ) -> None:
        try:
            await self.client.answer_callback_query(callback_query_id, text=text)
        except TelegramError as exc:
            logger.warning("Could not answer callback query", extra={"error": str(exc)})

    async def _safe_edit_message(
        self,
        chat_id: int,
        message_id: int | None,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        if message_id is None:
            return
        try:
            await self.client.edit_message_text(
                chat_id, message_id, text, reply_markup=reply_markup
            )
        except TelegramError as exc:
            logger.warning(
                "Could not edit receipt message",
                extra={"chat_id": chat_id, "error": str(exc)},
            )

    async def _handle_plain_text(self, chat_id: int, text: str) -> str:
        try:
            intent = await self.nl_classifier(text)
        except (
            NLClassifierUnavailable,
            LLMAuthError,
            gpuqueue.GpuQueueError,
            httpx.HTTPError,
        ) as exc:
            logger.warning(
                "Telegram NL classification unavailable",
                extra={"chat_id": chat_id, "error_type": type(exc).__name__},
            )
            return messages.nl_unavailable_text()
        return await self.commands.handle_plain(chat_id, intent)

    async def _receive(self, chat_id: int, incoming: _IncomingFile) -> None:
        if incoming.content_type not in ALLOWED_CONTENT_TYPES:
            await self.client.send_message(chat_id, messages.unsupported_text())
            return
        if incoming.size is not None and incoming.size > MAX_FILE_BYTES:
            await self.client.send_message(chat_id, messages.too_large_text())
            return

        try:
            info = await self.client.get_file(incoming.file_id)
            if int(info.get("file_size") or 0) > MAX_FILE_BYTES:
                await self.client.send_message(chat_id, messages.too_large_text())
                return
            content = await self.client.download_file(str(info["file_path"]))
        except (TelegramError, KeyError) as exc:
            logger.warning(
                "Receipt download failed", extra={"chat_id": chat_id, "error": str(exc)}
            )
            await self.client.send_message(chat_id, messages.download_failed_text())
            return

        async with self.session_factory() as db:
            try:
                result = await ingest_receipt_file(
                    db,
                    content=content,
                    filename=incoming.filename,
                    content_type=incoming.content_type,
                )
            except UnsupportedReceiptType:
                await self.client.send_message(chat_id, messages.unsupported_text())
                return
            receipt = ReceiptResponse.model_validate(result.receipt)
            ahead = (
                0
                if result.duplicate
                else await receipt_queue.queue_position(db, result.receipt)
            )

        if result.duplicate:
            logger.info(
                "Duplicate receipt from Telegram", extra={"receipt_id": str(receipt.id)}
            )
            await self.client.send_message(chat_id, messages.duplicate_text(receipt))
            return

        message_id = await self.client.send_message(
            chat_id, messages.received_text(ahead)
        )
        # The worker service reads it from the queue; the notifier edits the acknowledgement,
        # durably (CL5)
        await self.notifier.watch(receipt.id, chat_id, message_id)
        logger.info(
            "Receipt received from Telegram",
            extra={"receipt_id": str(receipt.id), "queued_ahead": ahead},
        )


def _incoming_file(message: dict[str, Any]) -> _IncomingFile | None:
    document = message.get("document")
    if isinstance(document, dict) and document.get("file_id"):
        return _IncomingFile(
            file_id=str(document["file_id"]),
            filename=str(
                document.get("file_name")
                or f"telegram-{document.get('file_unique_id')}"
            ),
            content_type=str(document.get("mime_type") or ""),
            size=document.get("file_size"),
        )

    photos = message.get("photo")
    if isinstance(photos, list) and photos:
        # Telegram sends several sizes of a compressed photo; OCR wants the largest
        largest = max(
            photos, key=lambda p: (p.get("file_size") or 0, p.get("width") or 0)
        )
        return _IncomingFile(
            file_id=str(largest["file_id"]),
            filename=f"telegram-{largest.get('file_unique_id') or largest['file_id']}.jpg",
            content_type="image/jpeg",
            size=largest.get("file_size"),
        )
    return None
