"""The `X-Kyokki-Error-Code` header on plain-string errors a cook can reach (FI2).

The app shows an error in the cook's language by its code. The header is additive: the CLI
and the bot read `detail`, so every test here pins `detail` whole, next to the code.
"""

from collections.abc import Callable
from io import BytesIO
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.category import Category
from app.models.product_master import EmojiMatch, ProductMaster
from app.models.receipt import Receipt
from app.services import receipt_line_reanalyse, receipt_queue
from app.services.llm_http import LLMAuthError

HEADER = "X-Kyokki-Error-Code"
EXPIRY = "2099-01-01"
MISSING = "00000000-0000-0000-0000-000000000000"


def assert_coded(
    response: httpx.Response, status: int, code: str, detail: str | dict[str, Any]
) -> None:
    assert (response.status_code, response.json()) == (status, {"detail": detail})
    assert response.headers.get(HEADER) == code


async def _item(client: AsyncClient, product: ProductMaster, **fields: Any) -> str:
    body = {
        "product_master_id": str(product.id),
        "initial_quantity": 10,
        "current_quantity": 10,
        "unit": "dl",
        "expiry_date": EXPIRY,
        **fields,
    }
    response = await client.post("/api/inventory", json=body)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def _receipt(db: AsyncSession, status: str = "completed", **fields: Any) -> str:
    receipt = Receipt(
        id=uuid4(),
        processing_status=status,
        image_path=f"data/receipts/{uuid4()}.jpg",
        items_matched=0,
        **{"items_extracted": 1, **fields},
    )
    db.add(receipt)
    await db.commit()
    return str(receipt.id)


class TestStock:
    async def test_an_item_that_is_gone(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        url = f"/api/inventory/{MISSING}"
        detail = f"Inventory item with ID '{MISSING}' not found"

        for response in (
            await client.patch(url, json={"location": "pantry"}),
            await client.delete(url),
            await client.post(f"{url}/consume", json={"quantity": 1}),
        ):
            assert_coded(response, 404, "not_found", detail)

    async def test_a_thrown_away_item(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        url = f"/api/inventory/{await _item(client, sample_product)}"
        await client.patch(url, json={"status": "discarded"})

        eaten = await client.post(f"{url}/consume", json={"quantity": 1})
        edited = await client.patch(url, json={"current_quantity": 3})

        restore = "Restore it first if it was not really thrown away."
        assert_coded(
            eaten,
            409,
            "item_discarded",
            f"An item marked 'discarded' cannot be changed by 'consume'. {restore}",
        )
        assert_coded(
            edited,
            409,
            "item_discarded",
            f"An item marked 'discarded' cannot be changed by 'correct'. {restore}",
        )

    async def test_more_than_is_left(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        item_id = await _item(client, sample_product)

        response = await client.post(
            f"/api/inventory/{item_id}/consume", json={"quantity": 25}
        )

        assert_coded(
            response,
            400,
            "insufficient_stock",
            "Cannot consume 25 - only 10.00 available",
        )

    async def test_an_amount_refused_for_another_reason_has_no_code(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        item_id = await _item(client, sample_product)

        response = await client.post(
            f"/api/inventory/{item_id}/consume", json={"quantity": 1, "unit": "pcs"}
        )

        assert response.status_code == 400
        assert HEADER not in response.headers

    async def test_an_undo_that_came_too_late(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        response = await client.post(
            "/api/inventory/undo", json={"batch_id": str(uuid4())}
        )

        assert_coded(
            response,
            409,
            "undo_stale",
            "Something newer has happened since; nothing was undone",
        )

    async def test_quick_add(
        self, client: AsyncClient, test_db: AsyncSession, sample_category: Category
    ) -> None:
        url = "/api/inventory/quick-add"

        unknown = await client.post(url, json={"product_id": MISSING, "quantity": 1})
        uncategorised = await client.post(url, json={"name": "Quince", "quantity": 1})
        bad_category = await client.post(
            url, json={"name": "Quince", "category": "nope", "quantity": 1}
        )

        assert_coded(
            unknown, 400, "product_not_found", f"product '{MISSING}' not found"
        )
        assert_coded(
            uncategorised,
            400,
            "category_required",
            "Category required for new product 'Quince'",
        )
        assert_coded(
            bad_category,
            400,
            "category_required",
            "Unknown category 'nope' for new product 'Quince'",
        )


class TestProducts:
    async def test_a_product_that_is_gone(
        self,
        client: AsyncClient,
        test_db: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "COMFYUI_BASE_URL", "http://comfyui.test")
        url = f"/api/products/{MISSING}"
        detail = f"Product with ID '{MISSING}' not found"

        for response in (
            await client.patch(url, json={"pack_grams": 5}),
            await client.post(f"{url}/icon"),
            await client.delete(f"{url}/icon"),
            await client.put(f"{url}/emoji", json={"emoji": None}),
            await client.post(f"{url}/emoji/confirm"),
            await client.post(f"{url}/emoji/reject"),
        ):
            assert_coded(response, 404, "not_found", detail)

    async def test_a_split_whose_product_is_gone(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        response = await client.post(
            f"/api/products/{MISSING}/split",
            json={"item_ids": [str(uuid4())], "target": {"product_id": str(uuid4())}},
        )

        assert_coded(
            response,
            404,
            "product_not_found",
            f"Product with ID '{MISSING}' not found",
        )

    async def test_a_name_another_product_has(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        other = ProductMaster(
            id=uuid4(),
            canonical_name="Cream",
            category="dairy",
            storage_type="refrigerator",
            default_shelf_life_days=7,
            unit_type="volume",
            default_unit="dl",
        )
        test_db.add(other)
        await test_db.commit()

        response = await client.patch(
            f"/api/products/{other.id}", json={"canonical_name": "Test Milk 1L"}
        )

        assert_coded(response, 409, "already_exists", "Record already exists.")

    async def test_a_display_name_that_is_too_long(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        response = await client.patch(
            f"/api/products/{sample_product.id}",
            json={"display_names": {"fi": "m" * 101}},
        )

        assert_coded(
            response,
            400,
            "name_too_long",
            "a display name is at most 100 characters (101 given)",
        )

    async def test_icons_switched_off(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        response = await client.post(f"/api/products/{sample_product.id}/icon")

        assert_coded(
            response,
            409,
            "icon_generation_off",
            "Icon generation is not configured on this server",
        )

    async def test_an_icon_for_a_product_that_shows_an_emoji(
        self,
        client: AsyncClient,
        test_db: AsyncSession,
        sample_product: ProductMaster,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "COMFYUI_BASE_URL", "http://comfyui.test")
        row: Any = sample_product
        row.emoji, row.emoji_match = "🥛", EmojiMatch.EXACT.value
        await test_db.commit()

        response = await client.post(f"/api/products/{sample_product.id}/icon")

        assert_coded(
            response,
            409,
            "emoji_already_shown",
            "This product shows an exact emoji; clear the emoji first",
        )

    async def test_an_emoji_already_settled(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        for action in ("confirm", "reject"):
            response = await client.post(
                f"/api/products/{sample_product.id}/emoji/{action}"
            )
            assert_coded(
                response,
                409,
                "emoji_not_proposed",
                f"product '{sample_product.id}' has no emoji to {action}",
            )

    async def test_still_in_use(
        self, client: AsyncClient, test_db: AsyncSession, sample_product: ProductMaster
    ) -> None:
        await _item(client, sample_product)

        product = await client.delete(f"/api/products/{sample_product.id}")
        category = await client.delete("/api/categories/dairy")

        assert product.headers.get(HEADER) == "still_in_use"
        assert product.json()["detail"].startswith("Cannot delete: still referenced by")
        assert_coded(
            category,
            409,
            "still_in_use",
            "Cannot delete: still referenced by 1 product.",
        )


class TestReceiptUpload:
    async def _scan(
        self, client: AsyncClient, content: bytes, content_type: str = "image/jpeg"
    ) -> httpx.Response:
        return await client.post(
            "/api/receipts/scan",
            files={"file": ("r", BytesIO(content), content_type)},
        )

    async def test_a_file_we_cannot_read(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        response = await self._scan(client, b"hello", "text/plain")

        assert response.status_code == 400
        assert response.headers.get(HEADER) == "unsupported_file_type"
        assert response.json()["detail"].startswith(
            "Unsupported file type: text/plain. Allowed types: "
        )

    async def test_a_file_over_the_limit(
        self,
        client: AsyncClient,
        test_db: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "MAX_RECEIPT_UPLOAD_BYTES", 1_000_000)

        response = await self._scan(client, b"x" * 2_000_000)

        assert_coded(
            response, 413, "file_too_large", "Receipt is 2 MB; the limit is 1 MB"
        )

    async def test_the_same_file_twice(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        first = await self._scan(client, b"the same receipt")
        second = await self._scan(client, b"the same receipt")

        assert_coded(
            second,
            409,
            "receipt_duplicate",
            {"message": "Receipt already uploaded", "receipt_id": first.json()["id"]},
        )


class TestReceiptProcess:
    async def test_a_receipt_that_is_gone(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        detail = f"Receipt '{MISSING}' not found"

        process = await client.post(f"/api/receipts/{MISSING}/process")
        confirm = await client.post(
            f"/api/receipts/{MISSING}/confirm", json={"items": []}
        )
        line = await client.post(
            f"/api/receipts/{MISSING}/lines/{uuid4()}/reanalyse", json={"hint": None}
        )

        for response in (process, confirm, line):
            assert_coded(response, 404, "not_found", detail)

    async def test_one_that_is_being_read(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        receipt_id = await _receipt(test_db, "queued")

        response = await client.post(f"/api/receipts/{receipt_id}/process")

        assert_coded(
            response,
            409,
            "receipt_being_read",
            "Receipt is already queued or processing",
        )

    async def test_one_that_was_read(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        receipt_id = await _receipt(test_db, ocr_structured={"method": "text"})

        response = await client.post(f"/api/receipts/{receipt_id}/process")

        assert_coded(response, 409, "receipt_already_read", "Receipt was already read")

    async def test_one_that_changed_in_between(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        receipt_id = await _receipt(test_db, "failed")
        refused = receipt_queue.NotEnqueueable(
            "Receipt is confirmed and cannot be queued"
        )

        with patch.object(receipt_queue, "enqueue", AsyncMock(side_effect=refused)):
            response = await client.post(f"/api/receipts/{receipt_id}/process")

        assert_coded(
            response,
            409,
            "receipt_changed",
            "Receipt is confirmed and cannot be queued",
        )


class TestReceiptConfirm:
    async def _confirm(
        self, client: AsyncClient, receipt_id: str, *items: dict[str, Any]
    ) -> httpx.Response:
        usual = {"quantity": 1, "unit": "pcs", "purchase_date": "2026-01-06"}
        return await client.post(
            f"/api/receipts/{receipt_id}/confirm",
            json={"items": [{**usual, **item} for item in items]},
        )

    async def test_twice(self, client: AsyncClient, test_db: AsyncSession) -> None:
        receipt_id = await _receipt(test_db, "confirmed")

        assert_coded(
            await self._confirm(client, receipt_id),
            409,
            "receipt_already_confirmed",
            "Receipt already confirmed",
        )

    async def test_before_it_is_read(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        receipt_id = await _receipt(test_db, "queued")

        assert_coded(
            await self._confirm(client, receipt_id),
            409,
            "receipt_not_reviewable",
            "Receipt is not ready to confirm (status queued)",
        )

    async def test_an_item_that_cannot_be_added(
        self, client: AsyncClient, test_db: AsyncSession, sample_category: Category
    ) -> None:
        receipt_id = await _receipt(test_db, ocr_structured={"lines": []})
        line_id = str(uuid4())

        assert_coded(
            await self._confirm(client, receipt_id, {"product_id": MISSING}),
            400,
            "product_not_found",
            f"Item 0: product '{MISSING}' not found",
        )
        assert_coded(
            await self._confirm(client, receipt_id, {"name": "Quince"}),
            400,
            "category_required",
            "Item 0: Category required for new product 'Quince'",
        )
        assert_coded(
            await self._confirm(
                client,
                receipt_id,
                {"name": "Quince", "category": "dairy", "line_id": line_id},
            ),
            400,
            "receipt_changed",
            f"Item 0: receipt has no line {line_id}",
        )
        assert_coded(
            await self._confirm(
                client, receipt_id, {"name": "Quince", "category": "dairy", "index": 4}
            ),
            400,
            "receipt_changed",
            "Item 0: receipt has no line 4",
        )


def _post_chat(answer: Callable[[], httpx.Response]) -> Any:
    async def fake(client: Any, payload: Any, *, budget: float) -> httpx.Response:
        return answer()

    return fake


class TestReanalyse:
    @pytest.fixture
    async def line_url(self, test_db: AsyncSession) -> str:
        line_id = str(uuid4())
        lines = {"lines": [{"name": "PESTO", "line_id": line_id}]}
        receipt_id = await _receipt(test_db, ocr_structured=lines)
        return f"/api/receipts/{receipt_id}/lines/{line_id}/reanalyse"

    async def test_a_line_that_is_gone(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        receipt_id = await _receipt(test_db, ocr_structured={"lines": []})

        response = await client.post(
            f"/api/receipts/{receipt_id}/lines/{MISSING}/reanalyse",
            json={"hint": None},
        )

        assert_coded(
            response, 404, "receipt_changed", f"Receipt has no line '{MISSING}'"
        )

    async def test_a_receipt_out_of_review(
        self, client: AsyncClient, test_db: AsyncSession
    ) -> None:
        receipt_id = await _receipt(test_db, "confirmed")

        response = await client.post(
            f"/api/receipts/{receipt_id}/lines/{MISSING}/reanalyse",
            json={"hint": None},
        )

        assert_coded(
            response,
            409,
            "receipt_not_reviewable",
            "Receipt is not reviewable (status confirmed)",
        )

    async def test_a_hint_that_is_too_long(
        self, client: AsyncClient, line_url: str
    ) -> None:
        response = await client.post(line_url, json={"hint": "x" * 201})

        assert_coded(
            response, 400, "hint_too_long", "The hint is longer than 200 characters"
        )

    async def test_the_model_failing(
        self, client: AsyncClient, line_url: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        request = httpx.Request("POST", "http://gateway.invalid")

        def unauthorised() -> httpx.Response:
            raise LLMAuthError(
                "auth failed", request=request, response=httpx.Response(401)
            )

        def slow() -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=request)

        def nonsense() -> httpx.Response:
            content = {"choices": [{"message": {"content": '{"c": null}'}}]}
            return httpx.Response(200, json=content, request=request)

        async def ask(answer: Callable[[], httpx.Response]) -> httpx.Response:
            monkeypatch.setattr(receipt_line_reanalyse, "post_chat", _post_chat(answer))
            return await client.post(line_url, json={"hint": None})

        assert_coded(await ask(unauthorised), 503, "model_unavailable", "auth failed")
        assert_coded(
            await ask(slow),
            504,
            "model_timeout",
            "The model did not answer in time; this line is unchanged",
        )
        assert_coded(
            await ask(nonsense),
            502,
            "model_answer_unusable",
            "The model did not return a usable name for this line",
        )


async def test_a_browser_on_another_origin_may_read_the_code(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`NEXT_PUBLIC_API_URL` points the app straight at the API, and a browser hides every
    header from a cross-origin page that CORS does not expose."""
    origin = settings.ALLOWED_ORIGINS[0]

    response = await client.get("/api/health/live", headers={"Origin": origin})

    assert HEADER in response.headers.get("Access-Control-Expose-Headers", "")
