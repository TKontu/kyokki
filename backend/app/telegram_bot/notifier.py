"""Tell the allowed chats each receipt's result once the worker service has read it (CL5).

Receipts are read by ``python -m app.worker`` from the Postgres queue (MVP-R3). The bot
records which chat is owed which receipt's result in ``telegram_receipt_message`` and polls
their status:

- A receipt sent to the bot gets a row for that chat pointing at its "Received" message,
  which is edited with the result.
- A receipt that arrived another way (e-mail, the watched folder) and finished reading after
  this process started gets a row per allowed chat, and the result goes out as a new message.
  Receipts from before the start are left alone, so a first deploy does not replay history.

While a receipt waits for the GPU (``services.gpu_wait``, GQ2) its acknowledgement says so,
with the expected start. That is only ever an edit: a chat gets no message for a wait, and a
failed edit is left until there is something new to say. What an acknowledgement shows is
kept in memory, so after a restart it is edited once more, to the same text.

The table is the truth: rows still owed are reloaded on every poll, so a bot restart while a
receipt is being read still delivers its result, and ``notified_at`` keeps it from being
delivered twice. The in-memory map only remembers acknowledgements whose row went away with
a deleted receipt, so that one can still say so.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from app.core.logging import get_logger
from app.crud import telegram_receipt_message as crud_messages
from app.models.receipt import Receipt
from app.schemas.receipt import ReceiptResponse, ReceiptStatus
from app.services import gpu_wait
from app.telegram_bot import messages
from app.telegram_bot.client import TelegramError
from app.telegram_bot.commands import SessionFactory
from app.telegram_bot.handlers import BotApi

logger = get_logger(__name__)

DEFAULT_POLL_SECONDS = 3.0
# Receipts from other sources are looked for this far back at most (and never before the
# process started), a bounded number per poll.
DISCOVERY_WINDOW = timedelta(days=1)
DISCOVERY_LIMIT = 20
# A smaller move of the expected start is not worth another edit
START_MOVED = timedelta(minutes=15)


@dataclass(frozen=True)
class ShownWait:
    """What an acknowledgement says about the wait for the GPU."""

    state: Literal["waiting", "refused"]
    start: datetime | None

    def is_news_after(self, shown: "ShownWait | None") -> bool:
        if shown is None or shown.state != self.state:
            return True
        if self.start is None:
            # No longer knowing the start says less than the message already does
            return False
        return shown.start is None or abs(self.start - shown.start) >= START_MOVED


@dataclass
class Pending:
    chat_id: int
    # The acknowledgement to edit; None sends the result as a new message
    message_id: int | None
    # The last wait this acknowledgement was edited to, or that was tried
    shown: ShownWait | None = None


@dataclass(frozen=True)
class _ReceiptReply:
    text: str | None
    reply_markup: dict[str, Any] | None = None
    is_queued: bool = False


class ResultNotifier:
    def __init__(
        self,
        client: BotApi,
        session_factory: SessionFactory,
        chat_ids: Iterable[int] = (),
        public_url: str | None = None,
        started_at: datetime | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.client = client
        self.session_factory = session_factory
        self.chat_ids = tuple(chat_ids)
        self.public_url = public_url
        self.started_at = started_at or datetime.now(UTC)
        self._now = now
        self.pending: dict[tuple[UUID, int], Pending] = {}

    async def watch(self, receipt_id: UUID, chat_id: int, message_id: int) -> None:
        self.pending[(receipt_id, chat_id)] = Pending(
            chat_id=chat_id, message_id=message_id
        )
        async with self.session_factory() as db:
            await crud_messages.watch(db, receipt_id, chat_id, message_id)
            await db.commit()

    async def _load(self) -> None:
        """Claim newly finished receipts from other sources, then reload what is owed."""
        async with self.session_factory() as db:
            if self.chat_ids:
                since = max(self.started_at, datetime.now(UTC) - DISCOVERY_WINDOW)
                found = await crud_messages.unannounced_finished_receipt_ids(
                    db, since=since, limit=DISCOVERY_LIMIT
                )
                for receipt_id in found:
                    await crud_messages.claim_for_chats(db, receipt_id, self.chat_ids)
                if found:
                    await db.commit()
                    logger.info(
                        "Receipts from other sources to report",
                        extra={"receipts": len(found)},
                    )
            for row in await crud_messages.unnotified(db):
                self.pending.setdefault(
                    (row.receipt_id, row.chat_id),
                    Pending(chat_id=row.chat_id, message_id=row.message_id),
                )

    async def _text_for(self, receipt_id: UUID) -> _ReceiptReply:
        """The reply once the receipt is finished, else None and whether it is queued."""
        async with self.session_factory() as db:
            receipt = await db.get(Receipt, receipt_id, populate_existing=True)
            if receipt is None:
                return _ReceiptReply(
                    text=messages.failure_text("the receipt was deleted")
                )
            response = ReceiptResponse.model_validate(receipt)
        reply_markup: dict[str, Any] | None = None
        if response.processing_status in (
            ReceiptStatus.COMPLETED,
            ReceiptStatus.CONFIRMED,
        ):
            text = messages.result_text(response)
            if messages.is_telegram_confirmable(response):
                reply_markup = messages.receipt_confirm_markup(receipt_id)
        elif response.processing_status == ReceiptStatus.FAILED:
            # The raw reason can carry gateway/model internals; it goes only to the log
            # (never the image), and the cook gets a short, generic sentence instead.
            logger.info(
                "Receipt failed, replying without the internal reason",
                extra={"receipt_id": str(receipt_id), "reason": response.error},
            )
            text = messages.failure_text(response.error)
        else:
            return _ReceiptReply(
                text=None, is_queued=response.processing_status == ReceiptStatus.QUEUED
            )
        return _ReceiptReply(
            text=messages.with_review_link(text, self.public_url, receipt_id),
            reply_markup=reply_markup,
        )

    async def _reply(
        self,
        target: Pending,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        if target.message_id is None:
            await self.client.send_message(
                target.chat_id, text, reply_markup=reply_markup
            )
            return
        try:
            await self.client.edit_message_text(
                target.chat_id, target.message_id, text, reply_markup=reply_markup
            )
        except TelegramError as exc:
            # The acknowledgement may be gone; send the result as a new message instead
            logger.warning(
                "Could not edit the acknowledgement", extra={"error": str(exc)}
            )
            await self.client.send_message(
                target.chat_id, text, reply_markup=reply_markup
            )

    async def _show_wait(self, queued: list[Pending]) -> None:
        """Say on each queued receipt's acknowledgement that it waits for the GPU."""
        wait = await gpu_wait.current()
        if wait is None:
            return
        now = self._now()
        start = wait.predicted_start if wait.state == "waiting" else None
        if start is not None and start <= now:
            start = None  # Already past: it would promise a time that did not hold
        current = ShownWait(state=wait.state, start=start)
        text = (
            messages.gpu_refused_text()
            if current.state == "refused"
            else messages.gpu_waiting_text(start, now)
        )
        for target in queued:
            if target.message_id is None or not current.is_news_after(target.shown):
                continue
            # Before the attempt: a refused edit is not repeated on every poll
            target.shown = current
            try:
                await self.client.edit_message_text(
                    target.chat_id, target.message_id, text
                )
            except TelegramError as exc:
                logger.info(
                    "Could not show the GPU wait on the acknowledgement",
                    extra={"chat_id": target.chat_id, "error": str(exc)},
                )

    async def check_once(self) -> int:
        """Answer every finished receipt; returns how many messages were delivered."""
        await self._load()
        answered = 0
        replies: dict[UUID, _ReceiptReply] = {}
        queued: list[Pending] = []
        for key, target in list(self.pending.items()):
            receipt_id = key[0]
            if receipt_id not in replies:
                replies[receipt_id] = await self._text_for(receipt_id)
            reply = replies[receipt_id]
            if reply.text is None:
                if reply.is_queued:
                    queued.append(target)
                continue
            try:
                await self._reply(target, reply.text, reply.reply_markup)
            except TelegramError as exc:
                # Stays owed and is retried on the next poll; other chats still get theirs
                logger.warning(
                    "Could not deliver the result",
                    extra={"chat_id": target.chat_id, "error": str(exc)},
                )
                continue
            async with self.session_factory() as db:
                await crud_messages.mark_notified(db, receipt_id, target.chat_id)
                await db.commit()
            del self.pending[key]
            answered += 1
        # After the results, which matter more than a progress note
        if queued:
            await self._show_wait(queued)
        return answered

    async def run(
        self,
        poll_seconds: float = DEFAULT_POLL_SECONDS,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        while True:
            try:
                await self.check_once()
            except Exception:
                logger.exception("Telegram result check failed")
            await sleep(poll_seconds)
