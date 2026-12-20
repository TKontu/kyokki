"""Every GPU call Kyokki makes runs under a lease that covers it (GQ1).

`gpu_host` ends every real connection and notes which claims were granted at that moment, so
these tests drive the real functions, not their doubles.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import json
import logging
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

import app.db.session as app_session
from app.core.config import settings
from app.models.product_master import IconStatus, ProductMaster
from app.services import (
    catalog_estimates,
    comfyui,
    display_names,
    gpuqueue,
    llm_extractor,
    ocr_service,
    product_emoji,
    product_icons,
    product_selection,
    receipt_line_reanalyse,
    shelf_life_on_create,
)
from app.services.llm_extractor import LLMExtractionError
from app.services.llm_http import MAX_PASS_RETRIES, LLMAuthError, post_chat
from tests.fake_gpu import REAL_KEY, until

# conftest replaces these so that no ordinary test reaches a model; here the model is ours
REAL_ESTIMATE = catalog_estimates.estimate_shelf_lives
REAL_EMOJI = product_emoji._post_proposal
REAL_NAMES = display_names._post_proposal

MODEL = "llm=c2.muse-glimmer"
PAYLOAD = {"model": "c2.muse-glimmer", "messages": []}


@pytest.fixture
def real_calls(monkeypatch: pytest.MonkeyPatch, _no_model_selection) -> None:
    monkeypatch.setattr(catalog_estimates, "estimate_shelf_lives", REAL_ESTIMATE)
    monkeypatch.setattr(product_emoji, "_post_proposal", REAL_EMOJI)
    monkeypatch.setattr(display_names, "_post_proposal", REAL_NAMES)


@pytest.fixture(autouse=True)
def _model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "LLM_MODEL", "c2.muse-glimmer")


@pytest.fixture(autouse=True)
def _fast_comfyui(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "COMFYUI_BASE_URL", "http://comfyui.test")
    monkeypatch.setattr(comfyui, "MIN_JOB_SPACING", 0.0)


@pytest.fixture
def photo(tmp_path: Path) -> str:
    path = tmp_path / "receipt.jpg"
    path.write_bytes(b"not really a jpeg")
    return str(path)


async def _chat(**kwargs) -> httpx.Response:
    async with httpx.AsyncClient() as client:
        return await post_chat(client, PAYLOAD, budget=10.0, **kwargs)


class TestEachCallerHoldsALease:
    async def _extraction(self) -> None:
        await llm_extractor.extract_from_text("MAITO 1,49", [])

    async def _vision(self) -> None:
        await llm_extractor.extract_from_image(b"x", "image/jpeg", [])

    async def _selection(self) -> None:
        line = product_selection.SelectionLine(
            line_id="1",
            printed="MAITO",
            generic="Milk",
            category=None,
            candidate_ids=(str(uuid4()),),
            candidate_names=("Milk",),
            proposed_name=None,
        )
        await product_selection.select_products([line])

    async def _read_again(self) -> None:
        await receipt_line_reanalyse._ask_model("which product is this?")

    async def _estimates(self) -> None:
        request = catalog_estimates.EstimateRequest("1", "Milk", "dairy")
        await REAL_ESTIMATE([request])

    async def _emoji(self) -> None:
        await REAL_EMOJI({**PAYLOAD})

    async def _names(self) -> None:
        await REAL_NAMES({**PAYLOAD})

    @pytest.mark.parametrize(
        "caller",
        [
            "extraction",
            "vision",
            "selection",
            "read_again",
            "estimates",
            "emoji",
            "names",
        ],
    )
    async def test_the_model(self, broker, gpu_host, caller) -> None:
        gpu_host.answer = '{"r": [], "i": [], "l": []}'
        broker.model = "c0.muse-glimmer"
        # What it makes of the answer is not the point
        with contextlib.suppress(LLMExtractionError):
            await getattr(self, f"_{caller}")()

        (request,) = gpu_host.seen
        assert request.claims == [MODEL]
        assert request.key == "Bearer gqp_secret1"
        assert request.model == "c0.muse-glimmer"
        assert broker.states() == ["released"]

    async def test_all_batches_of_a_re_estimate_share_one_lease(
        self, broker, gpu_host
    ) -> None:
        """Between two leases the gateway would unload the model."""
        gpu_host.answer = '{"r": []}'
        products = catalog_estimates.BATCH_SIZE + 1
        await REAL_ESTIMATE(
            [
                catalog_estimates.EstimateRequest(str(n), "Milk", "dairy")
                for n in range(products)
            ]
        )
        assert [request.claims for request in gpu_host.seen] == [[MODEL]] * 2
        assert broker.states() == ["released"]
        (asked,) = broker.sent("POST", "/leases")
        assert asked["est"] == 2 * catalog_estimates.BATCH_SECONDS

    async def test_mineru_gets_a_lease_and_no_key(
        self, broker, gpu_host, photo
    ) -> None:
        assert await ocr_service.extract_text_from_receipt(photo) == "MAITO 1,49"
        (request,) = gpu_host.seen
        assert (request.path, request.claims) == ("/file_parse", ["mineru"])
        assert request.key is None
        assert broker.nothing_left()

    async def test_comfyui_keeps_its_key_and_its_hold_protocol(
        self, broker, gpu_host
    ) -> None:
        await comfyui.render({})
        paths = [request.path for request in gpu_host.seen]
        assert paths == ["/prompt", "/history/p1", "/view", "/comfyui-hold/ack"]
        for request in gpu_host.seen:
            assert request.claims == ["comfyui.a2000"]
            assert request.key == f"Bearer {REAL_KEY}"
        assert broker.nothing_left()

    async def test_off_everything_is_sent_as_before(
        self, broker, gpu_host, photo, monkeypatch
    ) -> None:
        monkeypatch.setattr(settings, "GPUQUEUE_URL", "")
        await _chat()
        await ocr_service.extract_text_from_receipt(photo)
        chat, ocr = gpu_host.seen
        assert (chat.model, chat.key) == ("c2.muse-glimmer", f"Bearer {REAL_KEY}")
        assert (chat.read_timeout, ocr.read_timeout) == (10.0, settings.MINERU_TIMEOUT)
        assert broker.calls == []


ALLOWED_TO_KNOW_A_HOST = {
    "LLM_BASE_URL": {"app/core/config.py", "app/services/llm_http.py"},
    "MINERU_BASE_URL": {"app/core/config.py", "app/services/ocr_service.py"},
    # The last three only ask whether generation is configured at all
    "COMFYUI_BASE_URL": {
        "app/core/config.py",
        "app/services/comfyui.py",
        "app/services/product_icons.py",
        "app/schemas/product_master.py",
        "app/api/endpoints/products.py",
    },
}


def _used_settings(tree: ast.AST) -> set[str]:
    """Names used in code: attributes, variables and whole strings, not prose."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.add(node.value)
    return found


def test_no_other_module_can_reach_a_gpu_service() -> None:
    """A call that goes round these modules goes round the queue as well."""
    backend = Path(__file__).resolve().parents[2]
    offenders = []
    for path in sorted((backend / "app").rglob("*.py")):
        name = str(path.relative_to(backend))
        used = _used_settings(ast.parse(path.read_text(encoding="utf-8")))
        offenders += [
            f"{name} uses {setting}"
            for setting, allowed in ALLOWED_TO_KNOW_A_HOST.items()
            if setting in used and name not in allowed
        ]
    assert offenders == []


class TestTheModelRequest:
    async def test_a_model_that_must_load_gets_the_longer_budget_once(
        self, broker, gpu_host
    ) -> None:
        broker.loads = {"loaded": False, "slowest_s": 130}
        async with gpuqueue.lease([MODEL], est=60, note="a test"):
            await _chat()
            await _chat()
        assert [r.read_timeout for r in gpu_host.seen] == [140.0, 10.0]

    async def test_a_loaded_one_does_not(self, broker, gpu_host) -> None:
        await _chat()
        assert gpu_host.seen[0].read_timeout == 10.0

    async def test_mineru_that_must_load_too(self, broker, gpu_host, photo) -> None:
        broker.loads = {"loaded": False, "typical_s": 35, "slowest_s": None}
        await ocr_service.extract_text_from_receipt(photo)
        assert gpu_host.seen[0].read_timeout == settings.MINERU_TIMEOUT + 35

    async def test_a_refused_pass_finishes_with_the_key_when_the_lease_is_gone(
        self, broker, gpu_host
    ) -> None:
        def refuse_the_pass(request: httpx.Request) -> httpx.Response | None:
            if "gqp_" in request.headers["authorization"]:
                broker.end("expired")
                return httpx.Response(403, request=request)
            return None

        gpu_host.special = refuse_the_pass
        response = await _chat()

        assert response.status_code == 200
        assert [r.key for r in gpu_host.seen] == [
            "Bearer gqp_secret1",
            f"Bearer {REAL_KEY}",
        ]

    async def test_a_refused_pass_of_a_lease_that_stands_is_tried_again(
        self, broker, gpu_host
    ) -> None:
        """The gateway hears of a new lease a moment later than its holder."""
        answers = [403, 403]
        gpu_host.special = lambda request: (
            httpx.Response(answers.pop(), request=request) if answers else None
        )
        sleep = AsyncMock()
        assert (await _chat(sleep=sleep)).status_code == 200
        assert {r.key for r in gpu_host.seen} == {"Bearer gqp_secret1"}
        assert sleep.await_count == 2

    async def test_and_is_never_reported_as_a_wrong_key(
        self, broker, gpu_host, caplog
    ) -> None:
        gpu_host.special = lambda request: httpx.Response(403, request=request)
        with (
            caplog.at_level(logging.ERROR),
            pytest.raises(gpuqueue.GpuQueueRefused) as caught,
        ):
            await _chat(sleep=AsyncMock())
        assert len(gpu_host.seen) == MAX_PASS_RETRIES + 1
        assert "gqp_" not in str(caught.value)
        # An error, as a claim the broker refuses is: somebody must look at it
        (record,) = [r for r in caplog.records if r.name.endswith("llm_http")]
        assert record.levelno == logging.ERROR
        assert "gqp_" not in str(vars(record))

    async def test_a_lease_given_back_mid_call_finishes_with_the_key(
        self, broker, gpu_host
    ) -> None:
        """A shutdown releases every lease; the call under way must not go round for ever."""

        def refuse_the_pass(request: httpx.Request) -> httpx.Response | None:
            assert len(gpu_host.seen) < 5, "it keeps sending the pass"
            if "gqp_" in request.headers["authorization"]:
                return httpx.Response(403, request=request)
            return None

        gpu_host.special = refuse_the_pass
        async with gpuqueue.lease([MODEL], est=60, note="a test") as held:
            real_still_held = held.still_held

            async def released_meanwhile() -> bool:
                await held.release()
                return await real_still_held()

            held.still_held = released_meanwhile
            response = await _chat()
        assert response.status_code == 200
        assert gpu_host.seen[-1].key == f"Bearer {REAL_KEY}"

    @pytest.mark.parametrize("queue", ["on", "off"])
    async def test_a_payload_without_a_model_is_sent_as_it_is(
        self, broker, gpu_host, monkeypatch, queue
    ) -> None:
        if queue == "off":
            monkeypatch.setattr(settings, "GPUQUEUE_URL", "")
        async with httpx.AsyncClient() as client:
            response = await post_chat(client, {"messages": []}, budget=10.0)
        assert response.status_code == 200
        assert [request.model for request in gpu_host.seen] == [None]

    async def test_a_refused_key_still_is(self, broker, gpu_host) -> None:
        broker.down = True  # no lease, so no pass
        gpu_host.special = lambda request: httpx.Response(403, request=request)
        with pytest.raises(LLMAuthError):
            await _chat()

    async def test_a_gateway_that_stays_busy_is_busy_not_broken(
        self, broker, gpu_host
    ) -> None:
        """As an HTTP error it would send a receipt to the heuristic parser."""
        gpu_host.special = lambda request: httpx.Response(
            503, headers={"Retry-After": "60"}, request=request
        )
        with pytest.raises(gpuqueue.GpuBusy):
            await _chat()
        assert broker.nothing_left()

    async def test_mineru_that_is_busy_is_not_unavailable(
        self, broker, gpu_host, photo
    ) -> None:
        """As `OCRUnavailableError` the photo would be read without its OCR text."""
        gpu_host.special = lambda request: httpx.Response(
            503, headers={"Retry-After": "60"}, request=request
        )
        with pytest.raises(gpuqueue.GpuBusy):
            await ocr_service.extract_text_from_receipt(photo)


class TestWhichReceiptsNeedMinerU:
    async def test_a_photo_does(self, photo) -> None:
        assert await ocr_service.needs_mineru(photo)

    @pytest.mark.parametrize(("text", "needed"), [("MAITO 1,49", False), (" \n", True)])
    async def test_a_pdf_only_without_a_text_layer(
        self, tmp_path, text, needed
    ) -> None:
        path = tmp_path / "receipt.pdf"
        with patch.object(ocr_service, "_extract_from_pdf", return_value=text):
            assert await ocr_service.needs_mineru(path) is needed

    async def test_a_pdf_that_cannot_be_opened_fails_before_mineru(
        self, tmp_path
    ) -> None:
        path = tmp_path / "receipt.pdf"
        path.write_bytes(b"not a pdf")
        assert not await ocr_service.needs_mineru(path)


async def _product(db, name: str = "Gap food", **fields) -> ProductMaster:
    from app.db.seed_categories import seed_categories

    await seed_categories(db)
    product = ProductMaster(
        id=uuid4(),
        canonical_name=name,
        category="produce",
        storage_type="refrigerator",
        default_shelf_life_days=10,
        shelf_life_source="category",
        unit_type="count",
        default_unit="pcs",
        **fields,
    )
    db.add(product)
    await db.commit()
    return product


async def _reload(product: ProductMaster) -> ProductMaster:
    async with app_session.AsyncSessionLocal() as db:
        return (
            await db.execute(
                select(ProductMaster).where(ProductMaster.id == product.id)
            )
        ).scalar_one()


@pytest.fixture
def quiet_broadcasts():
    modules = ("product_icons", "product_emoji", "display_names")
    patches = [
        patch(f"app.services.{m}.broadcast_product_update", new_callable=AsyncMock)
        for m in modules
    ]
    for each in patches:
        each.start()
    yield
    for each in patches:
        each.stop()


def _answer_new_products(product: ProductMaster):
    """One answer that suits the estimate, the emoji and the display-name question."""

    def answer(request: httpx.Request) -> httpx.Response | None:
        if not request.url.path.endswith("/chat/completions"):
            return None
        rows = [{"id": str(product.id), "d": 12, "o": None}]
        prompt = json.loads(request.content)["messages"][0]["content"]
        if str(product.id) not in prompt:
            rows = [{"i": 1, "fi": "Aukkoruoka", "e": None, "m": "none"}]
        message = {"message": {"content": json.dumps({"r": rows})}}
        return httpx.Response(200, json={"choices": [message]}, request=request)

    return answer


@pytest.mark.usefixtures("real_calls", "quiet_broadcasts")
class TestNewProducts:
    async def test_the_model_jobs_share_one_lease_and_the_icon_comes_after(
        self, committed_db_session, broker, gpu_host
    ) -> None:
        product = await _product(committed_db_session)
        gpu_host.special = _answer_new_products(product)
        with patch.object(product_icons, "_downscale", return_value=b"icon"):
            await shelf_life_on_create.decorate_new_products([product.id])

        claims = [lease["claims"] for lease in broker.leases.values()]
        assert claims == [[MODEL], ["comfyui.a2000"]]
        chats = [r for r in gpu_host.seen if r.path.endswith("/chat/completions")]
        assert len(chats) == 3  # the estimate, the emoji, the display name
        assert all(r.claims == [MODEL] for r in chats)
        assert all(
            r.claims == ["comfyui.a2000"] for r in gpu_host.seen if r not in chats
        )
        stored = await _reload(product)
        assert stored.default_shelf_life_days == 12
        assert stored.icon_status == "ready"
        assert broker.nothing_left()

    async def test_no_connection_is_held_while_they_wait(
        self, committed_db_session, broker, gpu_host
    ) -> None:
        product = await _product(committed_db_session)
        broker.grant = False
        held_while_waiting: list[int] = []
        broker.on_wait = lambda: held_while_waiting.append(
            app_session.engine.pool.checkedout()
        )
        job = asyncio.create_task(
            shelf_life_on_create.decorate_new_products([product.id])
        )
        await until(lambda: len(held_while_waiting) >= 3)
        waits_for_the_model = len(held_while_waiting)
        gpu_host.special = _answer_new_products(product)
        broker.end("cancelled")  # and is asked for again
        broker.grant = True
        with patch.object(product_icons, "_downscale", return_value=b"icon"):
            await job

        assert waits_for_the_model >= 3
        assert set(held_while_waiting) == {0}
        assert (await _reload(product)).default_shelf_life_days == 12

    async def test_the_estimate_alone_takes_its_lease_before_its_session(
        self, committed_db_session, broker, gpu_host
    ) -> None:
        product = await _product(committed_db_session)
        broker.grant = False
        held: list[int] = []

        def waited() -> None:
            held.append(app_session.engine.pool.checkedout())
            broker.grant = len(held) >= 3

        broker.on_wait = waited
        gpu_host.special = _answer_new_products(product)
        await shelf_life_on_create.estimate_new_products([product.id])
        assert held == [0, 0, 0]
        assert (await _reload(product)).default_shelf_life_days == 12

    async def test_a_refused_claim_leaves_the_placeholder(
        self, committed_db_session, broker, gpu_host, caplog
    ) -> None:
        product = await _product(committed_db_session)
        broker.refuse = "every card is paused"
        with caplog.at_level(logging.WARNING):
            await shelf_life_on_create.decorate_new_products([product.id])
        assert gpu_host.seen == []
        stored = await _reload(product)
        assert stored.default_shelf_life_days == 10
        assert stored.icon_status == "failed"  # never "Generating..." for ever

    @pytest.mark.parametrize(
        "job",
        [
            shelf_life_on_create.decorate_new_products,
            shelf_life_on_create.estimate_new_products,
            product_emoji.apply_emoji_for_new_products,
            display_names.propose_display_names_for_new_products,
            product_icons.draw_icons,
        ],
        ids=lambda job: job.__name__,
    )
    async def test_each_job_outlasts_the_short_wait_at_the_normal_level(
        self, committed_db_session, broker, gpu_host, monkeypatch, job
    ) -> None:
        """Nobody waits for it: it may take hours, and it goes ahead of no one."""
        product = await _product(committed_db_session)
        monkeypatch.setattr(settings, "GPUQUEUE_INTERACTIVE_WAIT", 0.01)
        broker.grant = False
        waits = 0

        def later() -> None:
            nonlocal waits
            waits += 1
            broker.grant = waits >= 4  # each of them is longer than the short wait

        broker.on_wait = later
        gpu_host.special = _answer_new_products(product)
        with patch.object(product_icons, "_downscale", return_value=b"icon"):
            await job([product.id])

        assert waits >= 4
        assert gpu_host.seen, "gave up"
        assert set(broker.states()) == {"released"}
        assert all("service" not in holder for holder in broker.holders())

    def test_with_the_queue_on_they_are_scheduled_as_one_job(self, broker) -> None:
        from fastapi import BackgroundTasks

        tasks = BackgroundTasks()
        ids = [uuid4()]
        shelf_life_on_create.schedule_estimates(tasks, ids)
        (task,) = tasks.tasks
        assert task.func is shelf_life_on_create.decorate_new_products
        assert task.args == (ids,)


@pytest.mark.usefixtures("quiet_broadcasts")
class TestAWaitingIcon:
    @pytest.fixture(autouse=True)
    def _short_window(self, monkeypatch) -> None:
        # The stale window is twice this
        monkeypatch.setattr(settings, "COMFYUI_TIMEOUT", 0.2)

    async def test_one_that_waited_past_its_window_is_not_stale_and_a_dead_one_is(
        self, committed_db_session, broker, gpu_host
    ) -> None:
        waiting = await _product(committed_db_session, "Waiting food")
        dead = await _product(
            committed_db_session, "Dead food", icon_status=IconStatus.PENDING.value
        )
        broker.grant = False
        with patch.object(product_icons, "_downscale", return_value=b"icon"):
            job = asyncio.create_task(product_icons.draw_icon(waiting.id))
            await until(lambda: broker.states() == ["queued"])
            # Twice the window. Each renewal borrows a connection for a moment; none stays
            held = []
            for _ in range(80):
                await asyncio.sleep(0.01)
                held.append(app_session.engine.pool.checkedout())
            assert held.count(0) > len(held) / 2

            async with app_session.AsyncSessionLocal() as db:
                picked = [p.id for p in await product_icons.products_to_generate(db)]
            assert picked == [dead.id]

            broker.grant = True
            await job
        # The render and its lock had their full time after hours of waiting
        assert (await _reload(waiting)).icon_status == "ready"
        assert broker.nothing_left()

    async def test_one_cleared_while_it_waited_is_not_rendered(
        self, committed_db_session, broker, gpu_host
    ) -> None:
        product = await _product(committed_db_session)
        broker.grant = False
        job = asyncio.create_task(product_icons.draw_icon(product.id))
        await until(lambda: broker.states() == ["queued"])
        async with app_session.AsyncSessionLocal() as db:
            await product_icons.clear_icon(db, product.id)
        broker.grant = True
        await job
        assert gpu_host.seen == []
        assert (await _reload(product)).icon_status == "cleared"
        assert broker.nothing_left()

    async def test_the_lease_comes_before_the_render_lock(
        self, committed_db_session, broker, gpu_host
    ) -> None:
        product = await _product(committed_db_session)
        order: list[str] = []
        broker.on_wait = lambda: order.append("waits")
        broker.grant = False
        real = product_icons._gateway_turn

        def lock():
            order.append(f"locks under {broker.granted_claims()}")
            return real()

        with (
            patch.object(product_icons, "_gateway_turn", lock),
            patch.object(product_icons, "_downscale", return_value=b"icon"),
        ):
            job = asyncio.create_task(product_icons.draw_icon(product.id))
            await until(lambda: len(order) >= 2)
            broker.grant = True
            await job
        assert order[-1] == "locks under ['comfyui.a2000']"
        assert set(order[:-1]) == {"waits"}


class TestScripts:
    """A bulk script never goes ahead of the work of other projects."""

    def test_a_blocking_one(self, broker, gpu_host) -> None:
        from scripts._gpu import run_under_lease

        def work(_lease: gpuqueue.Lease) -> int:
            return asyncio.run(_chat()).status_code

        assert run_under_lease(work, model="c2.muse-glimmer", est=60, note="x") == 200
        assert gpu_host.seen[0].claims == [MODEL]
        assert [set(holder) for holder in broker.holders()] == [
            {"project", "repo", "note"}
        ]

    async def test_an_async_one(self, broker) -> None:
        from scripts.backfill_emoji import propose_in_batches

        await propose_in_batches([ProductMaster(id=uuid4(), canonical_name="Milk")])
        assert [set(holder) for holder in broker.holders()] == [
            {"project", "repo", "note"}
        ]

    def test_ctrl_c_stops_a_blocking_one(self) -> None:
        """Its thread cannot be stopped and would take a new lease for every request."""
        script = """
import asyncio, signal, threading, time
from app.core.config import settings
from app.services import gpuqueue
from scripts._gpu import run_under_lease
from tests.fake_gpu import FakeBroker

class Broker(FakeBroker):
    async def handle_async_request(self, request):
        print(request.method, request.url.path, flush=True)
        return await super().handle_async_request(request)

async def one_request():
    async with gpuqueue.lease([gpuqueue.model_claim()], est=60, note="x"):
        pass

def work(_lease):
    signal.pthread_kill(threading.main_thread().ident, signal.SIGINT)
    for _ in range(20):
        time.sleep(0.05)
        asyncio.run(one_request())

settings.GPUQUEUE_URL = "http://broker.test"
gpuqueue._transport = Broker()
run_under_lease(work, model=settings.LLM_MODEL, est=60, note="x")
"""
        done = subprocess.run(
            [sys.executable, "-c", script],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            timeout=60,
        )
        calls = done.stdout.splitlines()
        assert calls.count("POST /leases") == 1, done.stdout + done.stderr
        assert "DELETE /leases/lease1" in calls
        assert done.returncode == 130
