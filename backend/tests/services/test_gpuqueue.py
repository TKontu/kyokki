"""The gpuqueue client (GQ1): taking, keeping, losing and giving back leases."""

import asyncio
import logging

import httpx
import pytest

from app.core.config import settings
from app.services import gpuqueue
from tests.fake_gpu import REAL_KEY, FakeBroker, until

MODEL = ["llm=c2.muse-glimmer"]


def _lease(claims=MODEL, est=60, note="a test"):
    return gpuqueue.lease(claims, est=est, note=note)


class TestOff:
    async def test_no_url_means_no_broker_call_and_todays_key(
        self, broker: FakeBroker, monkeypatch
    ) -> None:
        monkeypatch.setattr(settings, "GPUQUEUE_URL", "")

        async with _lease() as held:
            assert held.model_for("c2.muse-glimmer") == "c2.muse-glimmer"
            assert held.api_key == REAL_KEY
            assert held.take_load_seconds(MODEL[0]) == 0
            async with _lease(["mineru"]):  # no lease in force, so nothing to cover
                pass

        assert broker.calls == []


class TestTaking:
    async def test_the_request_carries_what_the_contract_says(self, broker) -> None:
        async with _lease(est=90, note="one model call") as held:
            assert broker.granted_claims() == MODEL
            assert held.api_key == "gqp_secret1"

        (asked,) = broker.sent("POST", "/leases")
        assert asked == {
            "holder": {
                "project": "kyokki",
                "repo": "kyokki",
                "service": "api",
                "note": "one model call",
            },
            "claims": MODEL,
            "est": 90,
            "priority": 0,
            "heartbeat": True,
        }
        assert broker.states() == ["released"]

    async def test_only_work_somebody_waits_for_names_a_service(self, broker) -> None:
        """The broker puts every lease with a `service` ahead of development work."""
        with gpuqueue.patient():
            async with _lease():
                pass
        request = gpuqueue.Request(MODEL, est=60, note="a test", service="worker")
        held = await request.step(1)
        assert held is not None
        await held.release()

        nobody_waits, somebody_waits = broker.holders()
        assert nobody_waits == {
            "project": "kyokki",
            "repo": "kyokki",
            "note": "a test",
        }
        assert somebody_waits["service"] == "worker"

    async def test_no_booking_is_above_900_seconds(self, broker) -> None:
        async with _lease(est=5000):
            pass
        (asked,) = broker.sent("POST", "/leases")
        assert asked["est"] == 900

    async def test_the_model_id_is_the_leases_not_the_settings(self, broker) -> None:
        broker.model = "c0.muse-glimmer"
        async with _lease(["llm=muse-glimmer"]) as held:
            assert held.model_for("muse-glimmer") == "c0.muse-glimmer"

    async def test_a_nested_call_reuses_the_lease(self, broker) -> None:
        async with _lease(["mineru", *MODEL]) as outer:
            async with _lease() as inner:
                assert inner is outer
            assert broker.states() == ["granted"]
        assert len(broker.leases) == 1

    async def test_a_claim_the_lease_does_not_cover_raises_at_once(
        self, broker
    ) -> None:
        async with _lease():
            with pytest.raises(gpuqueue.ClaimNotCovered):
                async with _lease(["mineru"]):
                    pass
        assert len(broker.leases) == 1


class TestWaiting:
    async def test_a_screen_gives_up_after_the_short_wait_and_leaves_nothing(
        self, broker, monkeypatch
    ) -> None:
        broker.grant = False
        monkeypatch.setattr(settings, "GPUQUEUE_INTERACTIVE_WAIT", 0.05)

        with pytest.raises(gpuqueue.GpuBusy):
            async with _lease():
                pytest.fail("ran without a lease")

        assert broker.states() == ["cancelled"]

    async def test_a_patient_caller_waits_longer_than_that(
        self, broker, monkeypatch
    ) -> None:
        broker.grant = False
        monkeypatch.setattr(settings, "GPUQUEUE_INTERACTIVE_WAIT", 0.01)
        waits = 0

        def later() -> None:
            nonlocal waits
            waits += 1
            broker.grant = waits >= 3

        broker.on_wait = later
        with gpuqueue.patient():
            async with _lease():
                assert broker.granted_claims() == MODEL
        assert waits == 3

    async def test_patient_callers_take_turns(self, broker) -> None:
        most = 0

        async def job() -> None:
            nonlocal most
            with gpuqueue.patient():
                async with _lease():
                    active = [s for s in broker.states() if s in ("queued", "granted")]
                    most = max(most, len(active))
                    await asyncio.sleep(0.005)

        await asyncio.gather(*(job() for _ in range(4)))

        assert len(broker.leases) == 4
        assert most == 1

    async def test_a_lease_lost_while_queued_is_asked_for_again(self, broker) -> None:
        broker.grant = False

        def lose() -> None:
            broker.on_wait = None
            broker.end("expired")
            broker.grant = True

        broker.on_wait = lose
        with gpuqueue.patient():
            async with _lease():
                assert broker.states() == ["expired", "granted"]

    async def test_one_the_broker_no_longer_knows_too(self, broker) -> None:
        broker.grant = False

        def forget() -> None:
            broker.on_wait = None
            broker.forget()
            broker.grant = True

        broker.on_wait = forget
        with gpuqueue.patient():
            async with _lease():
                assert len(broker.sent("POST", "/leases")) == 2


class TestBrokerTrouble:
    async def test_unreachable_at_the_start_runs_without_a_lease(
        self, broker, caplog
    ) -> None:
        broker.down = True
        with caplog.at_level(logging.WARNING):
            async with _lease() as held:
                assert held.api_key == REAL_KEY
                assert held.model_for("m") == "m"
        assert "working without a lease" in caplog.text

    async def test_a_5xx_is_unreachable_too(self, broker, monkeypatch) -> None:
        monkeypatch.setattr(
            gpuqueue,
            "_transport",
            httpx.MockTransport(lambda _request: httpx.Response(502)),
        )
        async with _lease() as held:
            assert held.api_key == REAL_KEY

    async def test_gone_while_queued_is_retried_before_giving_up(
        self, broker, monkeypatch
    ) -> None:
        broker.grant = False
        broker.on_wait = lambda: setattr(broker, "down", True)
        request = gpuqueue.Request(MODEL, est=60, note="a test")

        assert await request.step(1) is None  # queued
        assert await request.step(1) is None  # the broker goes away after this one
        assert await request.step(1) is None  # retried, still inside the grace
        monkeypatch.setattr(gpuqueue, "BROKER_GRACE", 0.0)
        held = await request.step(1)

        assert held is not None and held.id is None

    async def test_back_within_the_grace_keeps_its_place(self, broker) -> None:
        broker.grant = False
        request = gpuqueue.Request(MODEL, est=60, note="a test")
        assert await request.step(1) is None
        broker.down = True
        assert await request.step(1) is None
        broker.down, broker.grant = False, True

        held = await request.step(1)

        assert held is not None and held.id == "lease1"
        await held.release()

    async def test_a_refused_claim_does_not_run(self, broker, caplog) -> None:
        broker.refuse = "GPU 4 is paused: overheating"
        with caplog.at_level(logging.ERROR), pytest.raises(gpuqueue.GpuQueueRefused):
            async with _lease():
                pytest.fail("ran a refused claim")
        (record,) = [r for r in caplog.records if r.name.endswith("gpuqueue")]
        assert record.reason == "GPU 4 is paused: overheating"


class TestKeeping:
    async def test_it_heartbeats_and_extends_work_that_outlasts_its_estimate(
        self, broker, monkeypatch
    ) -> None:
        monkeypatch.setattr(gpuqueue, "HEARTBEAT_SECONDS", 0.01)
        async with _lease(est=1) as held:
            held._ends = 0  # past its estimate
            await until(lambda: broker.sent("PATCH"))
        assert broker.sent("POST", "/heartbeat")
        assert broker.sent("PATCH")[0] == {"extend": "600s"}
        assert broker.states() == ["released"]

    async def test_lost_while_working_is_logged_and_the_work_goes_on(
        self, broker, monkeypatch, caplog
    ) -> None:
        monkeypatch.setattr(gpuqueue, "HEARTBEAT_SECONDS", 0.005)
        with caplog.at_level(logging.WARNING):
            async with _lease() as held:
                broker.end("expired")
                await until(lambda: held.lost)
                async with _lease() as nested:  # the work in hand is finished
                    assert nested is held
                    assert nested.api_key == REAL_KEY
        assert "Lost a GPU lease while working" in caplog.text

    async def test_a_broker_hiccup_does_not_lose_the_lease(
        self, broker, monkeypatch
    ) -> None:
        monkeypatch.setattr(gpuqueue, "HEARTBEAT_SECONDS", 0.005)
        async with _lease() as held:
            broker.down = True
            before = len(broker.calls)
            await until(lambda: len(broker.calls) > before + 2)
            assert not held.lost
            broker.down = False

    async def test_a_refused_heartbeat_of_a_lease_that_ended_loses_it(
        self, broker, monkeypatch
    ) -> None:
        monkeypatch.setattr(gpuqueue, "HEARTBEAT_SECONDS", 0.005)
        async with _lease() as held:
            broker.refuse_beats = "lease is not active"
            broker.end("expired")
            await until(lambda: held.lost, seconds=1)
            assert held.api_key == REAL_KEY

    @pytest.mark.parametrize("broker_dies", [False, True])
    async def test_a_refused_heartbeat_alone_does_not(
        self, broker, monkeypatch, broker_dies
    ) -> None:
        """It still stands, or nobody can say: the next heartbeat asks again."""
        monkeypatch.setattr(gpuqueue, "HEARTBEAT_SECONDS", 0.005)
        async with _lease() as held:
            broker.refuse_beats = "try again"
            await until(lambda: len(broker.sent("POST", "/heartbeat")) >= 2)
            broker.down = broker_dies
            beats = len(broker.sent("POST", "/heartbeat"))
            await until(lambda: len(broker.sent("POST", "/heartbeat")) >= beats + 2)
            assert not held.lost
            assert held.api_key == "gqp_secret1"
            broker.down = False

    async def test_a_released_lease_no_longer_offers_its_pass(self, broker) -> None:
        async with _lease() as held:
            assert held.has_pass
        assert not held.has_pass
        assert held.api_key == REAL_KEY

    async def test_a_model_that_must_load_books_the_time(self, broker) -> None:
        broker.loads = {"loaded": False, "typical_s": 40, "slowest_s": 130}
        async with _lease() as held:
            await until(lambda: broker.sent("PATCH"))
            assert broker.sent("PATCH") == [{"extend": "130s"}]
            assert held.take_load_seconds(MODEL[0]) == 130
            assert held.take_load_seconds(MODEL[0]) == 0  # only the first request

    @pytest.mark.parametrize(
        ("load", "extra"),
        [
            ({"loaded": True, "slowest_s": 130}, 0),
            ({"loaded": False}, 600),
            ({"loaded": False, "slowest_s": 4000}, 600),
            ({"loaded": False, "typical_s": 35, "slowest_s": None}, 35),
        ],
    )
    async def test_the_extra_time_is_bounded(self, broker, load, extra) -> None:
        broker.loads = load
        async with _lease() as held:
            assert held.take_load_seconds(MODEL[0]) == extra

    async def test_two_loads_share_one_allowance_and_the_model_comes_first(
        self, broker
    ) -> None:
        broker.loads = {
            MODEL[0]: {"loaded": False, "slowest_s": 590},
            "mineru": {"loaded": False, "typical_s": 35},
        }
        async with _lease(["mineru", *MODEL]) as held:
            assert held.take_load_seconds(MODEL[0]) == 590
            assert held.take_load_seconds("mineru") == 10


class TestGivingBack:
    @pytest.mark.parametrize("error", [RuntimeError("boom"), TimeoutError()])
    async def test_an_error_releases_and_stays_the_error(self, broker, error) -> None:
        with pytest.raises(type(error)) as caught:
            async with _lease():
                raise error
        assert caught.value is error
        assert broker.states() == ["released"]

    async def test_a_failing_release_never_hides_the_error(self, broker) -> None:
        with pytest.raises(RuntimeError, match="boom"):
            async with _lease():
                broker.down = True
                raise RuntimeError("boom")

    @pytest.mark.parametrize("granted", [True, False])
    async def test_cancellation_releases(self, broker, granted) -> None:
        broker.grant = granted

        async def job() -> None:
            with gpuqueue.patient():
                async with _lease():
                    await asyncio.sleep(60)

        task = asyncio.create_task(job())
        await until(lambda: broker.leases)
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert broker.states() == ["released" if granted else "cancelled"]

    async def test_cancelled_while_asking_gives_back_what_was_granted(
        self, broker, monkeypatch
    ) -> None:
        """The answer with the lease's id was still on its way."""
        real = broker.handle_async_request

        async def slow(request: httpx.Request) -> httpx.Response:
            response = await real(request)
            await asyncio.sleep(0.02)
            return response

        monkeypatch.setattr(broker, "handle_async_request", slow)

        async def job() -> None:
            async with _lease():
                pytest.fail("ran")

        task = asyncio.create_task(job())
        await until(lambda: broker.leases)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert broker.states() == ["released"]

    async def test_close_gives_back_what_is_held_and_what_waits(self, broker) -> None:
        held = gpuqueue.Request(MODEL, est=60, note="a test")
        assert await held.step(1) is not None
        broker.grant = False
        waiting = gpuqueue.Request(MODEL, est=60, note="a test")
        assert await waiting.step(1) is None

        await gpuqueue.close()

        assert broker.states() == ["released", "cancelled"]


class TestTheRefusedPass:
    async def test_the_pass_is_in_no_log_repr_or_error(
        self, broker, caplog, monkeypatch
    ) -> None:
        monkeypatch.setattr(gpuqueue, "HEARTBEAT_SECONDS", 0.005)
        with caplog.at_level(logging.DEBUG):
            async with _lease(["mineru", *MODEL]) as held:
                assert held.api_key.startswith("gqp_")
                assert "gqp_" not in repr(held) + str(held)
                with pytest.raises(gpuqueue.ClaimNotCovered) as caught:
                    async with _lease(["comfyui.a2000"]):
                        pass
                assert "gqp_" not in str(caught.value)
                broker.end("expired")
                await until(lambda: held.lost)
        everything = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
        assert "Lost a GPU lease" in everything
        assert "gqp_" not in everything
