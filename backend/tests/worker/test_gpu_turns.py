"""The receipt worker under the GPU queue (GQ1): it claims a receipt only once it has a lease."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

import app.db.session as app_session
from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.models.receipt import Receipt
from app.schemas.receipt import ReceiptStatus
from app.services import gpu_wait, gpuqueue, llm_http, receipt_processing, receipt_queue
from app.worker import gpu_turns, receipt_worker
from app.worker.gpu_turns import GpuTurns, plan_batch
from tests.fake_gpu import until

MODEL = "llm=c2.muse-glimmer"
ANSWER = json.dumps(
    {
        "s": "S-MARKET",
        "d": "2026-12-01",
        "lc": "fi",
        "cc": "FI",
        "t": None,
        "te": False,
        "p": [],
        "x": [{"l": 1, "k": "header", "a": None}],
    }
)


# It read the milk of "MAITO 1,49 / RUISLEIPA 4,99 / YHTEENSA 6,48" and not the bread
ONE_LINE_SHORT = json.dumps(
    {
        "s": "S-MARKET",
        "d": "2026-12-01",
        "lc": "fi",
        "cc": "FI",
        "t": 6.48,
        "te": False,
        "p": [
            {
                "n": "MAITO",
                "l": [1],
                "p": 1.49,
                "g": "Milk",
                "q": 1,
                "w": None,
                "c": None,
                "pw": None,
                "sl": None,
                "os": None,
            }
        ],
        "x": [],
    }
)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.writes: list[dict] = []
        self.lifetimes: list[int] = []
        self.hangs = False
        self.down = False

    async def _answer(self) -> None:
        if self.hangs:
            await asyncio.sleep(60)
        if self.down:
            raise ConnectionError("redis is down")

    async def set(self, key: str, value: str, ex: int) -> None:
        await self._answer()
        self.values[key] = value
        self.writes.append(json.loads(value))
        self.lifetimes.append(ex)

    async def get(self, key: str) -> bytes | None:
        value = self.values.get(key)
        return None if value is None else value.encode()

    async def delete(self, key: str) -> None:
        await self._answer()
        self.values.pop(key, None)


@pytest.fixture(autouse=True)
def _settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "LLM_MODEL", "c2.muse-glimmer")


@pytest.fixture(autouse=True)
def redis(monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    fake = FakeRedis()
    monkeypatch.setattr(gpu_turns, "get_redis_client", AsyncMock(return_value=fake))
    return fake


@pytest.fixture(autouse=True)
def said(monkeypatch: pytest.MonkeyPatch) -> list[tuple[UUID, str]]:
    """Every `receipt_status` broadcast, whoever sends it."""
    heard: list[tuple[UUID, str]] = []

    async def hear(*, receipt_id: UUID, status: str, **_: object) -> None:
        heard.append((receipt_id, status))

    for module in (gpu_turns, receipt_worker, receipt_queue, receipt_processing):
        monkeypatch.setattr(module, "broadcast_receipt_status", hear)
    return heard


def _sessions():
    return app_session.AsyncSessionLocal()


async def _queued(tmp_path, *, minutes_ago: int = 1, suffix: str = ".jpg") -> UUID:
    path = tmp_path / f"{uuid4()}{suffix}"
    path.write_bytes(b"a receipt")
    receipt_id = uuid4()
    async with _sessions() as db:
        db.add(
            Receipt(
                id=receipt_id,
                image_path=str(path),
                processing_status=ReceiptStatus.QUEUED,
                queued_at=datetime.now(UTC) - timedelta(minutes=minutes_ago),
                items_extracted=0,
                items_matched=0,
            )
        )
        await db.commit()
    return receipt_id


async def _row(receipt_id: UUID) -> Receipt:
    async with _sessions() as db:
        row = await db.execute(select(Receipt).where(Receipt.id == receipt_id))
        return row.scalar_one()


class Reader:
    """Stands in for the pipeline; notes what was granted while it read."""

    def __init__(self, broker) -> None:
        self.broker = broker
        self.read: list[UUID] = []
        self.granted: list[list[str]] = []
        self.fails: Exception | None = None
        self.during = None

    async def __call__(self, sessions, receipt_id: UUID) -> None:
        self.read.append(receipt_id)
        self.granted.append(self.broker.granted_claims())
        if self.during is not None:
            await self.during()
        async with sessions() as db:
            if self.fails is not None:
                await receipt_queue.put_back(db, receipt_id)
                raise self.fails
            await db.execute(
                update(Receipt)
                .where(Receipt.id == receipt_id)
                .values(processing_status=ReceiptStatus.COMPLETED)
            )
            await db.commit()


@pytest.fixture
def reader(broker, committed_db_session) -> Reader:
    return Reader(broker)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
async def turns(reader, clock):
    made = GpuTurns(_sessions, reader, clock=clock)
    yield made
    await made.close()


async def _wait_out(turns: GpuTurns) -> None:
    while await turns.step():
        pass


class TestTheWholeWait:
    @pytest.fixture
    async def api(self, client: AsyncClient):
        async def its_own_session():
            async with _sessions() as db:
                yield db

        app.dependency_overrides[get_db] = its_own_session
        yield client
        app.dependency_overrides.clear()

    async def test_a_receipt_that_waits_past_the_stale_window_is_still_read(
        self, committed_db_session, broker, gpu_host, api, tmp_path, monkeypatch
    ) -> None:
        """Acceptance 2, with the real worker loop, the real pipeline and the real GET."""
        broker.grant = False
        gpu_host.answer = ANSWER
        folder, mail = AsyncMock(), AsyncMock()
        receipt_id = await _queued(tmp_path)
        worker = asyncio.create_task(
            receipt_worker.run(
                _sessions,
                0.001,
                folder_watcher=folder,
                folder_poll_seconds=0,
                mail_poller=mail,
                mail_poll_seconds=0,
            )
        )
        try:
            await until(lambda: broker.states() == ["queued"])
            scans, polls = folder.scan_once.await_count, mail.poll_once.await_count
            # Twice the window goes by, for whatever the row says has started
            hours = timedelta(minutes=2 * settings.receipt_stale_minutes)
            async with _sessions() as db:
                await db.execute(
                    update(Receipt).values(
                        queued_at=Receipt.queued_at - hours,
                        processing_started_at=Receipt.processing_started_at - hours,
                    )
                )
                await db.commit()
            for _ in range(3):
                answer = await api.get(f"/api/receipts/{receipt_id}")
                assert answer.json()["processing_status"] == "queued"
            await until(lambda: folder.scan_once.await_count >= scans + 3)
            await until(lambda: mail.poll_once.await_count >= polls + 3)
            assert gpu_host.seen == []

            broker.grant = True
            await until(lambda: "released" in broker.states())
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

        row = await _row(receipt_id)
        assert row.processing_status == ReceiptStatus.COMPLETED, row.error
        assert [request.path for request in gpu_host.seen][:2] == [
            "/file_parse",
            "/v1/chat/completions",
        ]
        assert all(r.claims == ["mineru", MODEL] for r in gpu_host.seen)
        assert len(broker.leases) == 1

    async def test_no_step_waits_longer_than_ten_seconds(
        self, broker, reader, turns, tmp_path
    ) -> None:
        """The folder and the mailbox are polled between two steps."""
        await _queued(tmp_path)
        broker.grant = False
        for _ in range(4):
            before = len(broker.waits)
            await turns.step()
            assert sum(broker.waits[before:]) <= 10
        assert len(broker.waits) == 3  # the first step only asks

    async def test_no_connection_is_held_while_it_waits(
        self, broker, reader, turns, tmp_path
    ) -> None:
        await _queued(tmp_path)
        broker.grant = False
        held: list[int] = []
        broker.on_wait = lambda: held.append(app_session.engine.pool.checkedout())
        for _ in range(4):
            await turns.step()
        assert held == [0, 0, 0]

    async def test_off_the_worker_reads_without_a_broker(
        self, broker, reader, tmp_path, monkeypatch
    ) -> None:
        monkeypatch.setattr(settings, "GPUQUEUE_URL", "")
        monkeypatch.setattr(receipt_worker, "_read_claimed", reader)
        receipt_id = await _queued(tmp_path)
        worker = asyncio.create_task(receipt_worker.run(_sessions, 0.001))
        await until(lambda: reader.read)
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        assert reader.read == [receipt_id]
        assert broker.calls == []


class TestBatches:
    async def test_one_lease_covers_the_queue_and_ends_with_it(
        self, broker, reader, turns, tmp_path
    ) -> None:
        ids = [await _queued(tmp_path, minutes_ago=9 - n) for n in range(3)]
        await _wait_out(turns)
        assert reader.read == ids
        assert reader.granted == [["mineru", MODEL]] * 3
        assert broker.states() == ["released"]
        assert [holder["service"] for holder in broker.holders()] == ["worker"]

    async def test_it_is_given_back_before_the_next_scan(
        self, broker, reader, turns, tmp_path
    ) -> None:
        await _queued(tmp_path)
        while not reader.read:
            await turns.step()
        assert broker.nothing_left()

    async def test_five_at_most_and_never_more_than_the_longest_booking(
        self, tmp_path, broker, monkeypatch
    ) -> None:
        photos = [f"{n}.jpg" for n in range(9)]
        batch = await plan_batch(photos)
        assert (batch.receipts, batch.seconds) == (4, 840)
        assert batch.claims == ["mineru", MODEL]

        monkeypatch.setattr(gpu_turns, "needs_mineru", AsyncMock(return_value=False))
        batch = await plan_batch(photos)
        assert (batch.receipts, batch.seconds) == (5, gpuqueue.MAX_BOOKING)
        assert batch.claims == [MODEL]

    async def test_the_fifth_photo_gets_a_second_lease(
        self, broker, reader, turns, tmp_path
    ) -> None:
        for n in range(5):
            await _queued(tmp_path, minutes_ago=9 - n)
        await _wait_out(turns)
        assert len(reader.read) == 5
        assert broker.states() == ["released", "released"]
        assert [body["est"] for body in broker.sent("POST", "/leases")] == [840, 210]

    async def test_a_photo_that_arrives_under_a_model_lease_waits_for_its_own(
        self, broker, reader, turns, tmp_path, monkeypatch
    ) -> None:
        async def photos_only(path) -> bool:
            return str(path).endswith(".jpg")

        monkeypatch.setattr(gpu_turns, "needs_mineru", photos_only)
        for n in range(2):
            await _queued(tmp_path, minutes_ago=9 - n, suffix=".pdf")

        async def one_arrives() -> None:
            reader.during = None
            await _queued(tmp_path, minutes_ago=99)

        reader.during = one_arrives
        await _wait_out(turns)
        assert reader.granted == [[MODEL], ["mineru", MODEL], ["mineru", MODEL]]

    async def test_an_empty_queue_asks_for_nothing(self, broker, turns) -> None:
        assert await turns.step() is False
        assert broker.calls == []

    async def test_receipts_deleted_while_waiting_leave_the_queue(
        self, broker, reader, turns, redis, tmp_path
    ) -> None:
        receipt_id = await _queued(tmp_path)
        broker.grant = False
        await turns.step()
        await turns.step()
        async with _sessions() as db:
            await db.delete(await db.get(Receipt, receipt_id))
            await db.commit()
        assert await turns.step() is False
        assert broker.states() == ["cancelled"]
        assert redis.values == {}


class TestWhenItGoesWrong:
    async def test_a_lease_lost_while_queued_is_asked_for_again(
        self, broker, reader, turns, tmp_path
    ) -> None:
        receipt_id = await _queued(tmp_path)
        broker.grant = False
        await turns.step()
        broker.end("expired")
        await turns.step()
        broker.grant = True
        await _wait_out(turns)
        assert reader.read == [receipt_id]
        assert broker.states() == ["expired", "released"]

    async def test_one_lost_while_reading_finishes_that_receipt_and_asks_again(
        self, broker, reader, turns, tmp_path, monkeypatch
    ) -> None:
        monkeypatch.setattr(gpuqueue, "HEARTBEAT_SECONDS", 0.001)
        ids = [await _queued(tmp_path, minutes_ago=9 - n) for n in range(2)]

        async def lose_it() -> None:
            reader.during = None
            broker.end("expired")
            beats = len(broker.sent("POST", "/heartbeat"))
            await until(lambda: len(broker.sent("POST", "/heartbeat")) > beats)
            await asyncio.sleep(0.01)

        reader.during = lose_it
        await _wait_out(turns)
        assert reader.read == ids
        assert broker.states() == ["expired", "released"]

    async def test_a_broker_that_is_down_does_not_stop_receipts(
        self, broker, reader, turns, tmp_path
    ) -> None:
        receipt_id = await _queued(tmp_path)
        broker.down = True
        await _wait_out(turns)
        assert reader.read == [receipt_id]
        assert reader.granted == [[]]

    async def test_a_broker_that_dies_while_they_wait_is_given_a_while(
        self, broker, reader, turns, tmp_path, monkeypatch
    ) -> None:
        receipt_id = await _queued(tmp_path)
        broker.grant = False
        await turns.step()
        broker.down = True
        await turns.step()
        assert reader.read == []
        assert (await _row(receipt_id)).processing_status == ReceiptStatus.QUEUED
        monkeypatch.setattr(gpuqueue, "BROKER_GRACE", 0.0)
        await _wait_out(turns)
        assert reader.read == [receipt_id]

    async def test_a_refused_claim_keeps_the_receipt_and_is_tried_again_later(
        self, broker, reader, turns, clock, redis, tmp_path
    ) -> None:
        receipt_id = await _queued(tmp_path)
        broker.refuse = "every card is paused"
        assert await turns.step() is False
        assert (await _row(receipt_id)).processing_status == ReceiptStatus.QUEUED
        assert redis.writes[-1]["state"] == "refused"
        assert redis.writes[-1]["predicted_start"] is None

        await turns.step()
        assert len(broker.sent("POST", "/leases")) == 1  # not every two seconds

        broker.refuse = None
        clock.now += gpu_turns.ASK_AGAIN_SECONDS
        await _wait_out(turns)
        assert reader.read == [receipt_id]
        assert redis.values == {}

    async def test_a_gpu_busy_in_spite_of_the_lease_is_tried_again_later(
        self, broker, reader, turns, clock, redis, tmp_path
    ) -> None:
        receipt_id = await _queued(tmp_path)
        reader.fails = gpuqueue.GpuBusy("the gateway is busy")
        await _wait_out(turns)
        assert broker.nothing_left()
        assert redis.writes[-1]["state"] == "waiting"
        row = await _row(receipt_id)
        assert row.processing_status == ReceiptStatus.QUEUED
        assert row.processing_started_at is None

        reader.fails = None
        clock.now += gpu_turns.ASK_AGAIN_SECONDS
        await _wait_out(turns)
        assert reader.read == [receipt_id, receipt_id]

    async def test_the_pipeline_puts_the_receipt_back_and_stores_no_error(
        self, committed_db_session, broker, gpu_host, clock, tmp_path
    ) -> None:
        """Through the real pipeline: neither `failed` nor a reading without its OCR text."""

        receipt_id = await _queued(tmp_path)
        gpu_host.special = lambda request: httpx.Response(
            503, headers={"Retry-After": "900"}, request=request
        )
        turns = GpuTurns(_sessions, receipt_worker._read_claimed, clock=clock)
        await _wait_out(turns)
        await turns.close()
        row = await _row(receipt_id)
        assert row.processing_status == ReceiptStatus.QUEUED
        assert row.processing_started_at is None
        assert row.error is None
        assert broker.nothing_left()

    @pytest.mark.parametrize("second", ["busy", "pass refused"])
    async def test_nor_does_the_second_model_call_settle_for_less(
        self,
        committed_db_session,
        broker,
        gpu_host,
        clock,
        redis,
        tmp_path,
        monkeypatch,
        second,
    ) -> None:
        """The first read left a line out; the model was then not free for the re-read."""
        monkeypatch.setattr(llm_http, "PASS_RETRY_WAIT", 0.001)
        receipt_id = await _queued(tmp_path)
        chats = 0

        def answer(request: httpx.Request) -> httpx.Response | None:
            nonlocal chats
            if request.url.path == "/file_parse":
                text = "MAITO 1,49\nRUISLEIPA 4,99\nYHTEENSA 6,48"
                results = {"receipt": {"md_content": text}}
                return httpx.Response(200, json={"results": results}, request=request)
            chats += 1
            if chats == 1:
                message = {"message": {"content": ONE_LINE_SHORT}}
                return httpx.Response(200, json={"choices": [message]}, request=request)
            if second == "busy":
                return httpx.Response(
                    503, headers={"Retry-After": "900"}, request=request
                )
            return httpx.Response(403, request=request)

        gpu_host.special = answer
        turns = GpuTurns(_sessions, receipt_worker._read_claimed, clock=clock)
        await _wait_out(turns)
        assert chats > 1
        row = await _row(receipt_id)
        assert row.processing_status == ReceiptStatus.QUEUED
        assert row.processing_started_at is None
        state = "waiting" if second == "busy" else "refused"
        assert redis.writes[-1]["state"] == state
        await turns.close()
        assert broker.nothing_left()

    async def test_a_database_error_while_waiting_leaves_the_queue(
        self, broker, reader, turns, tmp_path, monkeypatch
    ) -> None:
        """A lease granted meanwhile would hold a GPU that nobody uses."""
        receipt_id = await _queued(tmp_path)
        broker.grant = False
        await turns.step()
        with monkeypatch.context() as broken:
            broken.setattr(
                receipt_queue, "next_waiting", AsyncMock(side_effect=OSError("db"))
            )
            with pytest.raises(OSError):
                await turns.step()
        assert broker.states() == ["cancelled"]

        broker.grant = True
        await _wait_out(turns)
        assert reader.read == [receipt_id]

    async def test_a_crash_outside_a_read_gives_the_lease_back(
        self, broker, reader, turns, tmp_path, monkeypatch
    ) -> None:
        await _queued(tmp_path)
        monkeypatch.setattr(
            receipt_queue, "claim_next", AsyncMock(side_effect=OSError("database"))
        )
        with pytest.raises(OSError):
            await _wait_out(turns)
        assert broker.nothing_left()


class TestShutdown:
    @pytest.mark.parametrize("granted", [False, True])
    async def test_stopping_the_worker_gives_everything_back(
        self, broker, reader, redis, tmp_path, monkeypatch, granted
    ) -> None:
        broker.grant = granted
        monkeypatch.setattr(receipt_worker, "_read_claimed", reader)

        async def read_for_ever() -> None:
            await asyncio.sleep(60)

        reader.during = read_for_ever
        await _queued(tmp_path)
        worker = asyncio.create_task(receipt_worker.run(_sessions, 0.001))
        await until(lambda: reader.read if granted else redis.values)
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        assert broker.states() == ["released" if granted else "cancelled"]
        assert redis.values == {}


class TestWhatTheScreensAreTold:
    """The contract with the display lane (GQ1 part 2)."""

    async def test_written_refreshed_and_deleted(
        self, broker, reader, turns, clock, redis, tmp_path
    ) -> None:
        await _queued(tmp_path)
        broker.grant = False
        broker.predicted_start = 1_800_000_000.0
        await turns.step()
        (first,) = redis.writes
        assert set(first) == {"state", "since", "predicted_start"}
        assert first["state"] == "waiting"
        assert first["predicted_start"] == "2027-01-15T08:00:00+00:00"
        assert datetime.fromisoformat(first["since"]).utcoffset() == timedelta(0)
        assert list(redis.values) == ["kyokki:gpu_wait:receipts"]
        assert redis.lifetimes == [120]

        for _ in range(4):
            clock.now += gpu_turns.WAIT_SECONDS
            await turns.step()
        assert len(redis.writes) == 5  # every 10 s: the contract allows 30
        assert {write["since"] for write in redis.writes} == {first["since"]}

        broker.grant = True
        reader.during = self._gone(redis)
        await _wait_out(turns)
        assert redis.values == {}

    async def test_since_is_when_this_state_began(
        self, broker, reader, turns, clock, redis, tmp_path
    ) -> None:
        await _queued(tmp_path)
        broker.refuse = "every card is paused"
        await turns.step()
        broker.refuse, broker.grant = None, False
        clock.now += gpu_turns.ASK_AGAIN_SECONDS
        await turns.step()
        broker.refuse = "every card is paused"
        broker.end("expired")
        await turns.step()  # lost
        await turns.step()  # and refused

        began: list[tuple[str, str]] = []
        for write in redis.writes:
            if (write["state"], write["since"]) not in began:
                began.append((write["state"], write["since"]))
        assert [state for state, _ in began] == ["refused", "waiting", "refused"]
        times = [since for _, since in began]
        assert times == sorted(set(times))

    @pytest.mark.parametrize("start", [None, 1_800_000_000.0])
    async def test_the_reader_understands_what_the_worker_writes(
        self, broker, reader, turns, redis, tmp_path, monkeypatch, start
    ) -> None:
        monkeypatch.setattr(gpu_wait, "get_redis_client", AsyncMock(return_value=redis))
        assert await gpu_wait.current() is None
        await _queued(tmp_path)
        broker.grant = False
        broker.predicted_start = start
        await turns.step()
        seen = await gpu_wait.current()
        assert seen is not None and seen.state == "waiting"
        assert seen.since == datetime.fromisoformat(redis.writes[0]["since"])
        told = seen.predicted_start
        assert (told and told.timestamp()) == start

        broker.grant = True
        await _wait_out(turns)
        assert await gpu_wait.current() is None

    async def test_and_a_refusal(
        self, broker, reader, turns, redis, tmp_path, monkeypatch
    ) -> None:
        monkeypatch.setattr(gpu_wait, "get_redis_client", AsyncMock(return_value=redis))
        await _queued(tmp_path)
        broker.refuse = "every card is paused"
        await turns.step()
        seen = await gpu_wait.current()
        assert seen is not None
        assert (seen.state, seen.predicted_start) == ("refused", None)

    @staticmethod
    def _gone(redis: FakeRedis):
        async def check() -> None:
            assert redis.values == {}  # already while it reads

        return check

    async def test_broadcast_on_entry_and_when_the_prediction_moves(
        self, broker, turns, said, tmp_path
    ) -> None:
        ids = [await _queued(tmp_path, minutes_ago=99 - n) for n in range(7)]
        broker.grant = False
        broker.predicted_start = 1_800_000_000.0
        await turns.step()
        assert said == [(each, "queued") for each in ids[:5]]

        said.clear()
        broker.predicted_start += 299
        await turns.step()
        assert said == []
        broker.predicted_start += 1  # 300 s since the one last told
        await turns.step()
        assert said == [(each, "queued") for each in ids[:5]]

    async def test_no_pass_is_ever_written(
        self, broker, turns, redis, tmp_path, caplog
    ) -> None:
        await _queued(tmp_path)
        broker.grant = False
        with caplog.at_level("DEBUG"):
            await turns.step()
            await turns.step()
            broker.grant = True
            await _wait_out(turns)
        assert broker.passes()
        logged = "".join(str(vars(record)) for record in caplog.records)
        for secret in broker.passes():
            assert secret not in json.dumps(redis.writes)
            assert secret not in logged

    @pytest.mark.parametrize("how", ["down", "hangs"])
    async def test_redis_that_fails_does_not_stop_the_worker(
        self, broker, reader, turns, redis, tmp_path, monkeypatch, how
    ) -> None:
        monkeypatch.setattr(gpu_turns, "REDIS_SECONDS", 0.01)
        setattr(redis, how, True)
        receipt_id = await _queued(tmp_path)
        broker.grant = False
        await turns.step()
        await turns.step()
        broker.grant = True
        await _wait_out(turns)
        assert reader.read == [receipt_id]
