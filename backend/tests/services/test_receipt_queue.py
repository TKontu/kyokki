"""Postgres-backed receipt queue: enqueue, FIFO claim, stale recovery (MVP-R3)."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.receipt import Receipt
from app.schemas.receipt import ReceiptStatus
from app.services import receipt_queue

NOW = datetime(2026, 9, 14, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def broadcasts():
    with patch(
        "app.services.receipt_queue.broadcast_receipt_status", new_callable=AsyncMock
    ) as broadcast:
        yield broadcast


async def _receipt(db: AsyncSession, status: str, **fields) -> Receipt:
    receipt = Receipt(
        id=uuid4(),
        image_path=f"data/receipts/{uuid4()}.pdf",
        processing_status=status,
        items_extracted=0,
        items_matched=0,
        **fields,
    )
    db.add(receipt)
    await db.commit()
    return receipt


class TestEnqueue:
    async def test_marks_queued_and_resets_previous_failure(
        self, db_session, broadcasts
    ):
        receipt = await _receipt(
            db_session,
            ReceiptStatus.FAILED,
            error="LLM timed out",
            processing_started_at=NOW - timedelta(minutes=30),
        )

        await receipt_queue.enqueue(db_session, receipt, now=NOW)

        await db_session.refresh(receipt)
        assert receipt.processing_status == ReceiptStatus.QUEUED
        assert receipt.queued_at == NOW
        assert receipt.error is None
        assert receipt.processing_started_at is None
        broadcasts.assert_awaited_once()
        assert broadcasts.await_args.kwargs["status"] == "queued"


class TestClaim:
    async def test_takes_the_oldest_queued_receipt(self, db_session, broadcasts):
        newer = await _receipt(db_session, ReceiptStatus.QUEUED, queued_at=NOW)
        older = await _receipt(
            db_session, ReceiptStatus.QUEUED, queued_at=NOW - timedelta(minutes=5)
        )
        await _receipt(
            db_session, ReceiptStatus.FAILED, queued_at=NOW - timedelta(hours=1)
        )

        claimed = await receipt_queue.claim_next(db_session, now=NOW)

        assert claimed is not None
        assert claimed.id == older.id
        assert claimed.processing_status == ReceiptStatus.PROCESSING
        assert claimed.processing_started_at == NOW
        assert broadcasts.await_args.kwargs["status"] == "processing"
        second = await receipt_queue.claim_next(db_session, now=NOW)
        assert second is not None and second.id == newer.id

    async def test_empty_queue_returns_none(self, db_session, broadcasts):
        await _receipt(db_session, ReceiptStatus.COMPLETED, queued_at=NOW)

        assert await receipt_queue.claim_next(db_session, now=NOW) is None
        broadcasts.assert_not_awaited()

    async def test_retried_receipt_goes_behind_newer_ones(self, db_session):
        failed = await _receipt(
            db_session, ReceiptStatus.FAILED, queued_at=NOW - timedelta(hours=1)
        )
        waiting = await _receipt(
            db_session, ReceiptStatus.QUEUED, queued_at=NOW - timedelta(minutes=1)
        )

        await receipt_queue.enqueue(db_session, failed, now=NOW)

        first = await receipt_queue.claim_next(db_session, now=NOW)
        assert first is not None and first.id == waiting.id

    async def test_a_locked_receipt_is_skipped_by_another_claimer(
        self, db_engine, committed_db_session
    ):
        # Two more connections have to see these rows, so they are committed for
        # real rather than living in the transaction db_session rolls back.
        locked = await _receipt(
            committed_db_session,
            ReceiptStatus.QUEUED,
            queued_at=NOW - timedelta(minutes=2),
        )
        free = await _receipt(
            committed_db_session,
            ReceiptStatus.QUEUED,
            queued_at=NOW - timedelta(minutes=1),
        )
        factory = sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

        async with factory() as holder, factory() as claimer:
            # The first worker has claimed `locked` but not committed yet
            await holder.execute(
                select(Receipt).where(Receipt.id == locked.id).with_for_update()
            )
            claimed = await receipt_queue.claim_next(claimer, now=NOW)
            await holder.rollback()

        assert claimed is not None
        assert claimed.id == free.id


class TestStale:
    async def test_only_old_processing_receipts_fail(self, db_session, broadcasts):
        window = settings.receipt_stale_minutes
        stale = await _receipt(
            db_session,
            ReceiptStatus.PROCESSING,
            processing_started_at=NOW - timedelta(minutes=window + 1),
        )
        fresh = await _receipt(
            db_session,
            ReceiptStatus.PROCESSING,
            processing_started_at=NOW - timedelta(minutes=window - 1),
        )
        done = await _receipt(
            db_session,
            ReceiptStatus.COMPLETED,
            processing_started_at=NOW - timedelta(hours=2),
        )

        assert await receipt_queue.fail_stale(db_session, now=NOW) == 1

        for receipt in (stale, fresh, done):
            await db_session.refresh(receipt)
        assert stale.processing_status == ReceiptStatus.FAILED
        assert f"did not finish within {window} minutes" in stale.error
        assert fresh.processing_status == ReceiptStatus.PROCESSING
        assert done.processing_status == ReceiptStatus.COMPLETED
        broadcasts.assert_awaited_once()
        assert broadcasts.await_args.kwargs["status"] == "failed"

    async def test_a_receipt_inside_the_model_budget_is_never_stale(
        self, db_session, broadcasts, monkeypatch
    ):
        """Q27 verdict #1: a first read, a re-read and the product selection may each
        run to LLM_TIMEOUT; an explicit old window of 10 minutes must not cut that off."""
        monkeypatch.setattr(settings, "RECEIPT_STALE_MINUTES", 10)
        monkeypatch.setattr(settings, "LLM_TIMEOUT", 420.0)
        slow = await _receipt(
            db_session,
            ReceiptStatus.PROCESSING,
            processing_started_at=NOW - timedelta(seconds=120 + 3 * 420 + 300),
        )

        assert await receipt_queue.fail_stale(db_session, now=NOW) == 0

        await db_session.refresh(slow)
        assert slow.processing_status == ReceiptStatus.PROCESSING

    async def test_nothing_stale_does_nothing(self, db_session, broadcasts):
        assert await receipt_queue.fail_stale(db_session, now=NOW) == 0
        broadcasts.assert_not_awaited()


class TestQueuePosition:
    async def test_counts_earlier_waiting_or_running_receipts(self, db_session):
        await _receipt(
            db_session,
            ReceiptStatus.PROCESSING,
            queued_at=NOW - timedelta(minutes=3),
            processing_started_at=NOW,
        )
        await _receipt(
            db_session, ReceiptStatus.QUEUED, queued_at=NOW - timedelta(minutes=2)
        )
        await _receipt(
            db_session, ReceiptStatus.COMPLETED, queued_at=NOW - timedelta(minutes=4)
        )
        mine = await _receipt(
            db_session, ReceiptStatus.QUEUED, queued_at=NOW - timedelta(minutes=1)
        )
        await _receipt(db_session, ReceiptStatus.QUEUED, queued_at=NOW)

        assert await receipt_queue.queue_position(db_session, mine) == 2


class TestEnqueueIsConditional:
    """`enqueue` used to be an unconditional attribute write on a row the caller
    had read in an earlier statement. `confirm_receipt` holds a row lock while it
    sets `confirmed`, so /process could block on that lock and then land `queued`
    on top of it - putting a confirmed receipt back through the reader (H07)."""

    async def test_a_confirmed_receipt_is_refused(self, db_session: AsyncSession):
        receipt = await _receipt(db_session, ReceiptStatus.CONFIRMED)

        with pytest.raises(receipt_queue.NotEnqueueable):
            await receipt_queue.enqueue(db_session, receipt, now=NOW)

    async def test_the_status_is_left_alone_when_it_is_refused(
        self, db_session: AsyncSession
    ):
        receipt = await _receipt(db_session, ReceiptStatus.CONFIRMED)

        with pytest.raises(receipt_queue.NotEnqueueable):
            await receipt_queue.enqueue(db_session, receipt, now=NOW)

        refreshed = await db_session.get(Receipt, receipt.id, populate_existing=True)
        assert refreshed.processing_status == ReceiptStatus.CONFIRMED

    @pytest.mark.parametrize(
        "status",
        [ReceiptStatus.UPLOADED, ReceiptStatus.COMPLETED, ReceiptStatus.FAILED],
    )
    async def test_a_finished_receipt_can_be_queued_again(
        self, db_session: AsyncSession, status: str
    ):
        receipt = await _receipt(db_session, status, error="something went wrong")

        await receipt_queue.enqueue(db_session, receipt, now=NOW)

        refreshed = await db_session.get(Receipt, receipt.id, populate_existing=True)
        assert refreshed.processing_status == ReceiptStatus.QUEUED
        assert refreshed.queued_at == NOW
        assert refreshed.error is None

    async def test_the_upload_path_only_queues_a_fresh_receipt(
        self, db_session: AsyncSession
    ):
        """Ingest passes its own allowed set; a re-upload of something already read
        must not silently restart it."""
        receipt = await _receipt(db_session, ReceiptStatus.COMPLETED)

        with pytest.raises(receipt_queue.NotEnqueueable):
            await receipt_queue.enqueue(
                db_session,
                receipt,
                allowed_statuses=receipt_queue.ENQUEUEABLE_ON_UPLOAD,
                now=NOW,
            )

    async def test_the_refusal_names_the_status_it_found(
        self, db_session: AsyncSession
    ):
        receipt = await _receipt(db_session, ReceiptStatus.CONFIRMED)

        with pytest.raises(receipt_queue.NotEnqueueable) as excinfo:
            await receipt_queue.enqueue(db_session, receipt, now=NOW)

        assert "confirmed" in str(excinfo.value)


class TestUnderTheGpuQueue:
    """GQ1: look at the queue without claiming, claim one receipt, put it back."""

    async def test_next_waiting_is_the_order_they_are_claimed_in(
        self, db_session, broadcasts
    ) -> None:
        for minutes in (1, 9, 5):
            await _receipt(
                db_session,
                ReceiptStatus.QUEUED,
                queued_at=NOW - timedelta(minutes=minutes),
            )
        waiting = await receipt_queue.next_waiting(db_session, 2)
        assert len(waiting) == 2
        for each in waiting:
            claimed = await receipt_queue.claim_next(db_session, now=NOW)
            assert claimed is not None
            assert (claimed.id, claimed.image_path) == (each.id, each.path)

    async def test_claim_one_receipt_and_never_another(
        self, db_session, broadcasts
    ) -> None:
        await _receipt(
            db_session, ReceiptStatus.QUEUED, queued_at=NOW - timedelta(minutes=5)
        )
        wanted = await _receipt(db_session, ReceiptStatus.QUEUED, queued_at=NOW)
        claimed = await receipt_queue.claim_next(
            db_session, now=NOW, receipt_id=wanted.id
        )
        assert claimed is not None and claimed.id == wanted.id
        again = await receipt_queue.claim_next(
            db_session, now=NOW, receipt_id=wanted.id
        )
        assert again is None

    async def test_one_put_back_is_first_in_line_again(
        self, db_session, broadcasts
    ) -> None:
        first = await _receipt(
            db_session, ReceiptStatus.QUEUED, queued_at=NOW - timedelta(minutes=5)
        )
        await _receipt(db_session, ReceiptStatus.QUEUED, queued_at=NOW)
        await receipt_queue.claim_next(db_session, now=NOW)

        await receipt_queue.put_back(db_session, first.id)

        assert first.processing_status == ReceiptStatus.QUEUED
        assert first.processing_started_at is None
        assert broadcasts.await_args.kwargs["status"] == "queued"
        (waiting,) = await receipt_queue.next_waiting(db_session, 1)
        assert waiting.id == first.id
