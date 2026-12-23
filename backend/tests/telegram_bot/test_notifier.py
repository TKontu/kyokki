"""The notifier edits the acknowledgement once the worker has read the receipt (MVP-R3)."""

import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.crud import telegram_receipt_message as crud_messages
from app.models.receipt import Receipt
from app.models.telegram_receipt_message import TelegramReceiptMessage
from app.schemas.receipt import ReceiptStatus
from app.services import gpu_wait
from app.telegram_bot.client import TelegramError
from app.telegram_bot.notifier import ResultNotifier
from tests.support import FakeRedis

from .conftest import FakeTelegram

LINES = [
    {
        "name": "KEVYTMAITOJUOMA",
        "generic_name": "Milk",
        "quantity": 1,
        "category": "dairy",
    }
]


async def _receipt(db, status: str, **fields) -> Receipt:
    receipt = Receipt(
        id=uuid4(),
        image_path=f"data/receipts/{uuid4()}.pdf",
        processing_status=status,
        store_chain="s-group",
        **{"items_extracted": 0, "items_matched": 0, **fields},
    )
    db.add(receipt)
    await db.commit()
    return receipt


async def test_completed_receipt_edits_the_message_with_the_summary(
    db_session, session_factory
):
    receipt = await _receipt(
        db_session,
        ReceiptStatus.COMPLETED,
        ocr_structured={"method": "text", "lines": LINES},
        items_extracted=1,
    )
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    assert await notifier.check_once() == 1

    ((chat_id, message_id, text),) = telegram.edited
    assert (chat_id, message_id) == (1001, 55)
    assert text.startswith("S-ryhmä, päivämäärää ei luettu: 1 tuote, 0 tunnistettu.")
    assert notifier.pending == {}


async def test_failed_receipt_edits_the_message_without_the_raw_error(
    db_session, session_factory, caplog
):
    raw_reason = "Receipt processing failed: ConnectionError: http://192.168.0.94:9292"
    receipt = await _receipt(db_session, ReceiptStatus.FAILED, error=raw_reason)
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    with caplog.at_level(logging.INFO):
        await notifier.check_once()

    text = telegram.edited[0][2]
    assert text.startswith("Kuittia ei voitu lukea.")
    assert "192.168" not in text
    assert "ConnectionError" not in text
    # The raw reason still reaches the log, just not the cook-facing reply.
    assert any(
        raw_reason == getattr(r, "reason", None)
        for r in caplog.records
        if r.levelno == logging.INFO
    )


@pytest.mark.parametrize("status", [ReceiptStatus.QUEUED, ReceiptStatus.PROCESSING])
async def test_unfinished_receipt_leaves_the_message_alone(
    db_session, session_factory, status
):
    receipt = await _receipt(db_session, status)
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    assert await notifier.check_once() == 0

    assert telegram.edited == []
    assert (receipt.id, 1001) in notifier.pending


async def test_deleted_receipt_is_reported_and_forgotten(db_session, session_factory):
    receipt = await _receipt(db_session, ReceiptStatus.QUEUED)
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)
    await db_session.delete(receipt)
    await db_session.commit()

    await notifier.check_once()

    assert telegram.edited[0][2].startswith("Kuitti poistettiin.")
    assert notifier.pending == {}


async def test_edit_failure_falls_back_to_a_new_message(db_session, session_factory):
    class NoEdit(FakeTelegram):
        async def edit_message_text(self, chat_id, message_id, text, reply_markup=None):
            raise TelegramError(
                "Telegram editMessageText failed: message to edit not found"
            )

    receipt = await _receipt(
        db_session, ReceiptStatus.FAILED, error="Receipt processing failed: bad file"
    )
    telegram = NoEdit()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    await notifier.check_once()

    assert telegram.sent[0][0] == 1001
    assert telegram.sent[0][1].startswith("Kuittia ei voitu lukea.")
    assert "bad file" not in telegram.sent[0][1]
    assert notifier.pending == {}


async def test_run_keeps_checking_until_cancelled(session_factory):
    import asyncio

    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory)
    checks = 0

    async def fake_check():
        nonlocal checks
        checks += 1
        if checks == 1:
            raise ConnectionError("database restarting")
        if checks == 3:
            raise asyncio.CancelledError
        return 0

    async def no_sleep(seconds):
        return None

    notifier.check_once = fake_check
    with pytest.raises(asyncio.CancelledError):
        await notifier.run(poll_seconds=3.0, sleep=no_sleep)
    assert checks == 3


# CL5: the watch list lives in the database, other sources reach Telegram, and the
# message links to the review page.


async def _row(db, receipt_id, chat_id) -> TelegramReceiptMessage | None:
    return await db.get(
        TelegramReceiptMessage, (receipt_id, chat_id), populate_existing=True
    )


async def test_a_watched_receipt_is_edited_by_a_restarted_notifier_exactly_once(
    db_session, session_factory
):
    receipt = await _receipt(db_session, ReceiptStatus.QUEUED)
    before_restart = ResultNotifier(FakeTelegram(), session_factory)
    await before_restart.watch(receipt.id, chat_id=1001, message_id=55)

    # The worker reads it while the bot is down
    receipt.processing_status = ReceiptStatus.COMPLETED
    receipt.ocr_structured = {"method": "text", "lines": LINES}
    await db_session.commit()

    telegram = FakeTelegram()
    after_restart = ResultNotifier(telegram, session_factory)
    assert await after_restart.check_once() == 1

    ((chat_id, message_id, text),) = telegram.edited
    assert (chat_id, message_id) == (1001, 55)
    assert text.startswith("S-ryhmä, päivämäärää ei luettu: 1 tuote, 0 tunnistettu.")
    row = await _row(db_session, receipt.id, 1001)
    assert row is not None and row.notified_at is not None

    # Neither this instance nor yet another restart edits it again
    assert await after_restart.check_once() == 0
    assert await ResultNotifier(telegram, session_factory).check_once() == 0
    assert len(telegram.edited) == 1
    assert telegram.sent == []


async def test_watch_writes_an_unnotified_row(db_session, session_factory):
    receipt = await _receipt(db_session, ReceiptStatus.QUEUED)
    notifier = ResultNotifier(FakeTelegram(), session_factory)

    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    row = await _row(db_session, receipt.id, 1001)
    assert row is not None
    assert row.message_id == 55
    assert row.notified_at is None


async def test_a_mail_or_folder_receipt_read_after_start_goes_to_every_allowed_chat_once(
    db_session, session_factory
):
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory, chat_ids=[1001, 2002])
    receipt = await _receipt(
        db_session,
        ReceiptStatus.COMPLETED,
        ocr_structured={"method": "text", "lines": LINES},
        items_extracted=1,
    )

    assert await notifier.check_once() == 2
    assert await notifier.check_once() == 0
    restarted = ResultNotifier(telegram, session_factory, chat_ids=[1001, 2002])
    assert await restarted.check_once() == 0

    assert telegram.edited == []
    assert sorted(chat for chat, _ in telegram.sent) == [1001, 2002]
    for _, text in telegram.sent:
        assert text.startswith(
            "S-ryhmä, päivämäärää ei luettu: 1 tuote, 0 tunnistettu."
        )
    for chat_id in (1001, 2002):
        row = await _row(db_session, receipt.id, chat_id)
        assert row is not None and row.notified_at is not None


async def test_a_failed_mail_receipt_is_reported_too(db_session, session_factory):
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory, chat_ids=[1001])
    await _receipt(db_session, ReceiptStatus.FAILED, error="Receipt processing failed")

    assert await notifier.check_once() == 1
    assert telegram.sent[0][1].startswith("Kuittia ei voitu lukea.")


async def test_a_receipt_still_being_read_is_not_announced_yet(
    db_session, session_factory
):
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory, chat_ids=[1001])
    receipt = await _receipt(db_session, ReceiptStatus.PROCESSING)

    assert await notifier.check_once() == 0
    assert telegram.sent == []

    receipt.processing_status = ReceiptStatus.COMPLETED
    await db_session.commit()
    assert await notifier.check_once() == 1


async def test_receipts_created_before_the_bot_started_are_not_replayed(
    db_session, session_factory
):
    await _receipt(db_session, ReceiptStatus.COMPLETED)
    await _receipt(db_session, ReceiptStatus.FAILED)
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory, chat_ids=[1001])

    assert await notifier.check_once() == 0
    assert telegram.sent == []


async def test_a_receipt_uploaded_through_the_bot_is_not_sent_twice(
    db_session, session_factory
):
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory, chat_ids=[1001, 2002])
    receipt = await _receipt(db_session, ReceiptStatus.QUEUED)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    receipt.processing_status = ReceiptStatus.COMPLETED
    await db_session.commit()

    assert await notifier.check_once() == 1
    assert await notifier.check_once() == 0
    assert [(chat, message) for chat, message, _ in telegram.edited] == [(1001, 55)]
    assert telegram.sent == []
    assert await _row(db_session, receipt.id, 2002) is None


async def test_a_failed_send_to_one_chat_does_not_block_the_others(
    db_session, session_factory
):
    class OneChatDown(FakeTelegram):
        async def send_message(self, chat_id, text, reply_markup=None):
            if chat_id == 2002:
                raise TelegramError("Telegram sendMessage failed: chat not found")
            return await super().send_message(chat_id, text, reply_markup=reply_markup)

    telegram = OneChatDown()
    notifier = ResultNotifier(telegram, session_factory, chat_ids=[1001, 2002])
    receipt = await _receipt(db_session, ReceiptStatus.COMPLETED)

    assert await notifier.check_once() == 1
    assert [chat for chat, _ in telegram.sent] == [1001]
    # The other chat stays pending and is retried on a later poll
    row = await _row(db_session, receipt.id, 2002)
    assert row is not None and row.notified_at is None


@pytest.mark.parametrize(
    "public_url", ["https://kyokki.example", "https://kyokki.example/"]
)
async def test_the_result_links_to_the_review_page_when_a_public_url_is_set(
    db_session, session_factory, public_url
):
    receipt = await _receipt(db_session, ReceiptStatus.COMPLETED)
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory, public_url=public_url)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    await notifier.check_once()

    text = telegram.edited[0][2]
    assert text.endswith(f"\nhttps://kyokki.example/receipt/{receipt.id}")
    assert "example//receipt" not in text


async def test_without_a_public_url_there_is_no_link(db_session, session_factory):
    receipt = await _receipt(db_session, ReceiptStatus.COMPLETED)
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory, public_url="")
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    await notifier.check_once()

    text = telegram.edited[0][2]
    assert "/receipt/" not in text
    assert text.endswith("Tarkista iPadilla.")


# GQ2: while the receipt worker waits for the GPU, the acknowledgement says so.

WAIT_KEY = "kyokki:gpu_wait:receipts"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)  # 14:00 in Helsinki, a Sunday
START = datetime(2026, 12, 20, 14, 10, tzinfo=UTC)  # 16:10 in Helsinki
AT_1610 = "Odotetaan näytönohjainta. Lukeminen alkaa arviolta klo 16:10."


class NoEdit(FakeTelegram):
    """Telegram refuses every edit, and counts how often it was asked."""

    def __init__(self):
        super().__init__()
        self.attempts = 0

    async def edit_message_text(self, chat_id, message_id, text, reply_markup=None):
        self.attempts += 1
        raise TelegramError(
            "Telegram editMessageText failed: message to edit not found"
        )


class Wait:
    """What the worker writes, as the contract pins it."""

    def __init__(self, redis: FakeRedis):
        self.redis = redis

    def set(self, start: datetime | None, state: str = "waiting") -> None:
        self.redis.values[WAIT_KEY] = json.dumps(
            {
                "state": state,
                "since": NOW.isoformat(),
                "predicted_start": start.isoformat() if start else None,
            }
        ).encode()

    def end(self) -> None:
        self.redis.values.pop(WAIT_KEY, None)


@pytest.fixture
def wait(monkeypatch) -> Wait:
    redis = FakeRedis()
    monkeypatch.setattr(gpu_wait, "get_redis_client", redis.client)
    return Wait(redis)


def _notifier(telegram, session_factory, **kwargs) -> ResultNotifier:
    return ResultNotifier(telegram, session_factory, now=lambda: NOW, **kwargs)


async def _queued(db, notifier, chat_id=1001, message_id=55) -> Receipt:
    receipt = await _receipt(db, ReceiptStatus.QUEUED)
    await notifier.watch(receipt.id, chat_id=chat_id, message_id=message_id)
    return receipt


async def _finish(db, receipt) -> None:
    receipt.processing_status = ReceiptStatus.COMPLETED
    receipt.ocr_structured = {"method": "text", "lines": LINES}
    await db.commit()


async def test_a_wait_edits_the_acknowledgement_once(db_session, session_factory, wait):
    telegram = FakeTelegram()
    notifier = _notifier(telegram, session_factory)
    receipt = await _queued(db_session, notifier)
    wait.set(START)

    assert await notifier.check_once() == 0
    await notifier.check_once()

    assert telegram.edited == [(1001, 55, AT_1610)]
    assert telegram.sent == []
    assert (receipt.id, 1001) in notifier.pending


async def test_the_edit_follows_the_start_only_in_steps_of_15_minutes(
    db_session, session_factory, wait
):
    telegram = FakeTelegram()
    notifier = _notifier(telegram, session_factory)
    await _queued(db_session, notifier)

    # Small moves add up: they are measured from the start the message shows
    for minutes in (0, 5, -10, 14, 15):
        wait.set(START + timedelta(minutes=minutes))
        await notifier.check_once()
    wait.set(START)
    await notifier.check_once()

    assert [text for _, _, text in telegram.edited] == [
        AT_1610,
        "Odotetaan näytönohjainta. Lukeminen alkaa arviolta klo 16:25.",
        AT_1610,
    ]


async def test_an_unknown_start_is_left_out_and_added_once_known(
    db_session, session_factory, wait
):
    telegram = FakeTelegram()
    notifier = _notifier(telegram, session_factory)
    await _queued(db_session, notifier)

    for start in (None, None, START, None, START):
        wait.set(start)
        await notifier.check_once()

    # A start that becomes unknown again is no better news than the one already shown
    assert [text for _, _, text in telegram.edited] == [
        "Odotetaan näytönohjainta.",
        AT_1610,
    ]


async def test_a_start_already_past_is_not_promised(db_session, session_factory, wait):
    telegram = FakeTelegram()
    notifier = _notifier(telegram, session_factory)
    await _queued(db_session, notifier)
    wait.set(NOW - timedelta(minutes=1))

    await notifier.check_once()

    assert [text for _, _, text in telegram.edited] == ["Odotetaan näytönohjainta."]


async def test_a_refusal_and_its_end_are_each_said_once(
    db_session, session_factory, wait
):
    telegram = FakeTelegram()
    notifier = _notifier(telegram, session_factory)
    await _queued(db_session, notifier)

    for state in ("waiting", "refused", "refused", "waiting"):
        wait.set(START, state)
        await notifier.check_once()

    assert [text for _, _, text in telegram.edited] == [
        AT_1610,
        "Kuitti on tallennettu, mutta lukeminen on pysähtynyt. Tarkista palvelimen asetukset.",
        AT_1610,
    ]
    assert telegram.sent == []


async def test_the_result_replaces_the_wait(db_session, session_factory, wait):
    telegram = FakeTelegram()
    notifier = _notifier(telegram, session_factory)
    receipt = await _queued(db_session, notifier)
    wait.set(START)
    await notifier.check_once()

    wait.end()
    receipt.processing_status = ReceiptStatus.PROCESSING
    await db_session.commit()
    assert await notifier.check_once() == 0
    await _finish(db_session, receipt)
    assert await notifier.check_once() == 1

    assert len(telegram.edited) == 2
    assert telegram.edited[-1][2].startswith("S-ryhmä, päivämäärää ei luettu: 1 tuote")
    assert telegram.sent == []
    assert notifier.pending == {}


async def test_a_failed_wait_edit_sends_nothing_and_is_not_hammered(
    db_session, session_factory, wait
):
    telegram = NoEdit()
    notifier = _notifier(telegram, session_factory)
    receipt = await _queued(db_session, notifier)
    wait.set(START)

    await notifier.check_once()
    await notifier.check_once()

    assert telegram.attempts == 1
    assert telegram.sent == []

    # The result still arrives, as a new message as it always did
    await _finish(db_session, receipt)
    assert await notifier.check_once() == 1
    ((chat_id, text),) = telegram.sent
    assert chat_id == 1001
    assert text.startswith("S-ryhmä, päivämäärää ei luettu: 1 tuote")


async def test_the_result_still_arrives_after_a_restart_during_the_wait(
    db_session, session_factory, wait
):
    before = _notifier(FakeTelegram(), session_factory)
    receipt = await _queued(db_session, before)
    wait.set(START)
    await before.check_once()

    telegram = FakeTelegram()
    after = _notifier(telegram, session_factory)
    await after.check_once()
    await after.check_once()
    # What the last process showed is not stored: the same text goes out once more
    assert telegram.edited == [(1001, 55, AT_1610)]

    await _finish(db_session, receipt)
    assert await after.check_once() == 1
    assert telegram.edited[-1][2].startswith("S-ryhmä, päivämäärää ei luettu: 1 tuote")
    assert telegram.sent == []


async def test_a_receipt_without_an_acknowledgement_gets_no_message_about_the_wait(
    db_session, session_factory, wait
):
    receipt = await _receipt(db_session, ReceiptStatus.QUEUED)
    await crud_messages.claim_for_chats(db_session, receipt.id, [1001])
    await db_session.commit()
    telegram = FakeTelegram()
    wait.set(START)

    await _notifier(telegram, session_factory, chat_ids=[1001]).check_once()

    assert (telegram.sent, telegram.edited) == ([], [])


async def test_one_poll_reads_the_wait_once_and_only_for_a_queued_receipt(
    db_session, session_factory, wait
):
    telegram = FakeTelegram()
    notifier = _notifier(telegram, session_factory)
    reading = await _receipt(db_session, ReceiptStatus.PROCESSING)
    await notifier.watch(reading.id, chat_id=1001, message_id=50)
    wait.set(START)
    await notifier.check_once()
    assert wait.redis.reads == []

    for message_id in (55, 56, 57):
        await _queued(db_session, notifier, message_id=message_id)
    await notifier.check_once()

    assert wait.redis.reads == [WAIT_KEY]
    assert sorted(message for _, message, _ in telegram.edited) == [55, 56, 57]


# CL1: inline confirm buttons for fully exact-key matched completed receipts.


def _exact_matched_lines() -> list[dict]:
    return [
        {
            "name": "KEVYTMAITO",
            "generic_name": "Maito",
            "quantity": 1,
            "category": "dairy",
            "product_id": str(uuid4()),
            "product_name": "Maito",
            "resolution": {"source": "alias", "verified": True, "suggestion": None},
        },
        {
            "name": "MUOVIKASSI",
            "quantity": 1,
            "category": "other",
            "non_food": True,
        },
    ]


async def test_exact_key_matched_completed_receipt_attaches_inline_buttons(
    db_session, session_factory
):
    receipt = await _receipt(
        db_session,
        ReceiptStatus.COMPLETED,
        ocr_structured={"method": "text", "lines": _exact_matched_lines()},
        items_extracted=2,
        items_matched=1,
    )
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    assert await notifier.check_once() == 1

    assert len(telegram.edited) == 1
    assert "Vahvista varastoon alta" in telegram.edited[0][2]
    assert telegram.edited_markups[0] == {
        "inline_keyboard": [
            [
                {
                    "text": "Vahvista varastoon",
                    "callback_data": f"rc:{receipt.id.hex}",
                },
                {
                    "text": "Tarkista iPadilla",
                    "callback_data": f"rr:{receipt.id.hex}",
                },
            ]
        ]
    }


async def test_exact_key_matched_receipt_fallback_send_preserves_inline_buttons(
    db_session, session_factory
):
    receipt = await _receipt(
        db_session,
        ReceiptStatus.COMPLETED,
        ocr_structured={"method": "text", "lines": _exact_matched_lines()},
        items_extracted=2,
        items_matched=1,
    )
    telegram = NoEdit()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    assert await notifier.check_once() == 1

    assert len(telegram.sent) == 1
    assert telegram.sent_markups[0] is not None
    assert (
        telegram.sent_markups[0]["inline_keyboard"][0][0]["callback_data"]
        == f"rc:{receipt.id.hex}"
    )


@pytest.mark.parametrize(
    ("status", "structured"),
    [
        (
            ReceiptStatus.COMPLETED,
            {"method": "text", "lines": LINES},
        ),
        (
            ReceiptStatus.COMPLETED,
            {
                "method": "text",
                "lines": [
                    {
                        "name": "KEVYTMAITO",
                        "quantity": 1,
                        "category": "dairy",
                        "resolution": {
                            "source": "none",
                            "verified": False,
                            "suggestion": {
                                "product_id": str(uuid4()),
                                "product_name": "Maito",
                                "reason": "selected",
                            },
                        },
                    }
                ],
            },
        ),
        (
            ReceiptStatus.COMPLETED,
            {"method": "heuristic", "lines": _exact_matched_lines()},
        ),
        (
            ReceiptStatus.FAILED,
            None,
        ),
    ],
)
async def test_ineligible_receipt_omits_inline_buttons(
    db_session, session_factory, status, structured
):
    receipt = await _receipt(
        db_session,
        status,
        ocr_structured=structured,
        error="Receipt processing failed" if status == ReceiptStatus.FAILED else None,
    )
    telegram = FakeTelegram()
    notifier = ResultNotifier(telegram, session_factory)
    await notifier.watch(receipt.id, chat_id=1001, message_id=55)

    assert await notifier.check_once() == 1

    assert telegram.edited_markups == [None]
