"""Unit tests for the plain-Finnish shopping NL classifier (MS2)."""

import json
import logging
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.core.config import settings
from app.services import gpuqueue
from app.services.llm_http import LLMAuthError
from app.telegram_bot.nl_router import (
    MAX_NL_ITEMS,
    NL_TIMEOUT_SECONDS,
    NLClassifierUnavailable,
    ShoppingAddIntent,
    ShoppingIntent,
    build_payload,
    build_response_schema,
    classify_shopping_message,
    parse_intent,
)


def _ok_response(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}}]},
        request=httpx.Request("POST", f"{settings.LLM_BASE_URL}/chat/completions"),
    )


class TestSchemaAndPayload:
    def test_response_schema_is_strict_and_bounded(self):
        schema = build_response_schema()
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == {
            "action",
            "items",
            "targets",
            "query",
            "days",
            "reason",
        }
        assert schema["properties"]["action"]["enum"] == [
            "list",
            "add",
            "bought",
            "undo",
            "stock",
            "expiring",
            "unclear",
        ]
        assert schema["properties"]["items"]["maxItems"] == MAX_NL_ITEMS
        assert schema["properties"]["targets"]["maxItems"] == MAX_NL_ITEMS
        assert schema["properties"]["query"] == {"type": ["string", "null"]}
        assert schema["properties"]["days"] == {
            "type": ["integer", "null"],
            "minimum": 1,
            "maximum": 30,
        }

    def test_payload_uses_configured_model_and_json_schema(self):
        payload = build_payload("lisää maitoa ja leipää")
        assert payload["model"] == settings.LLM_MODEL
        assert payload["temperature"] == 0.0
        assert payload["response_format"]["type"] == "json_schema"
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert payload["messages"][-1] == {
            "role": "user",
            "content": "lisää maitoa ja leipää",
        }


class TestParseIntent:
    def test_valid_list_intent(self):
        raw = json.dumps({"action": "list", "items": [], "targets": [], "reason": None})
        assert parse_intent(raw) == ShoppingIntent(action="list")

    def test_valid_multi_item_add_normalizes_finnish_units(self):
        raw = json.dumps(
            {
                "action": "add",
                "items": [
                    {"name": "maito", "amount": 2, "unit": "l"},
                    {"name": "suola", "amount": 1, "unit": "tl"},
                    {"name": "öljy", "amount": 2, "unit": "rkl"},
                    {"name": "kananmuna", "amount": 6, "unit": "kpl"},
                    {"name": "leipä", "amount": None, "unit": "pussi"},
                ],
                "targets": [],
                "reason": None,
            }
        )
        intent = parse_intent(raw)
        assert intent.action == "add"
        assert intent.items == [
            ShoppingAddIntent(name="maito", amount=2.0, unit="l"),
            ShoppingAddIntent(name="suola", amount=1.0, unit="tsp"),
            ShoppingAddIntent(name="öljy", amount=2.0, unit="tbsp"),
            ShoppingAddIntent(name="kananmuna", amount=6.0, unit="pcs"),
            ShoppingAddIntent(name="leipä", amount=None, unit=None),
        ]

    def test_valid_bought_intent_with_names_and_numbers(self):
        raw = json.dumps(
            {
                "action": "bought",
                "items": [],
                "targets": ["maito", "2"],
                "reason": None,
            }
        )
        intent = parse_intent(raw)
        assert intent == ShoppingIntent(action="bought", targets=["maito", "2"])

    def test_valid_undo_intent(self):
        raw = json.dumps({"action": "undo", "items": [], "targets": [], "reason": None})
        assert parse_intent(raw) == ShoppingIntent(action="undo")

    def test_valid_stock_intent_with_and_without_query(self):
        with_query = json.dumps(
            {
                "action": "stock",
                "items": [{"name": "ignored", "amount": None, "unit": None}],
                "targets": ["ignored"],
                "query": "  maito  ",
                "days": 5,
                "reason": None,
            }
        )
        assert parse_intent(with_query) == ShoppingIntent(action="stock", query="maito")

        without_query = json.dumps(
            {
                "action": "stock",
                "items": [],
                "targets": [],
                "query": "   ",
                "days": None,
                "reason": None,
            }
        )
        assert parse_intent(without_query) == ShoppingIntent(action="stock", query=None)

    def test_valid_expiring_intent_with_and_without_days(self):
        with_days = json.dumps(
            {
                "action": "expiring",
                "items": [],
                "targets": ["ignored"],
                "query": "ignored",
                "days": 7,
                "reason": None,
            }
        )
        assert parse_intent(with_days) == ShoppingIntent(action="expiring", days=7)

        without_days = json.dumps(
            {
                "action": "expiring",
                "items": [],
                "targets": [],
                "query": None,
                "days": None,
                "reason": None,
            }
        )
        assert parse_intent(without_days) == ShoppingIntent(
            action="expiring", days=None
        )

    def test_fenced_json_is_accepted(self):
        fenced = '```json\n{"action": "list", "items": [], "targets": [], "reason": null}\n```'
        assert parse_intent(fenced) == ShoppingIntent(action="list")

    @pytest.mark.parametrize(
        "raw",
        [
            "not json at all",
            "{}",
            json.dumps(
                {"action": "delete_all", "items": [], "targets": [], "reason": None}
            ),
            json.dumps({"action": "add", "items": [], "targets": [], "reason": None}),
            json.dumps(
                {"action": "bought", "items": [], "targets": [], "reason": None}
            ),
            json.dumps(
                {
                    "action": "add",
                    "items": [{"name": "   ", "amount": None, "unit": None}],
                    "targets": [],
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "add",
                    "items": [{"name": "maito", "amount": -2, "unit": "l"}],
                    "targets": [],
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "add",
                    "items": [{"name": "maito", "amount": 0, "unit": "l"}],
                    "targets": [],
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "add",
                    "items": [
                        {"name": f"tuote {i}", "amount": None, "unit": None}
                        for i in range(MAX_NL_ITEMS + 1)
                    ],
                    "targets": [],
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "list",
                    "items": [],
                    "targets": [],
                    "reason": None,
                    "unexpected": True,
                }
            ),
            json.dumps(
                {
                    "action": "expiring",
                    "items": [],
                    "targets": [],
                    "query": None,
                    "days": 0,
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "expiring",
                    "items": [],
                    "targets": [],
                    "query": None,
                    "days": 31,
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "expiring",
                    "items": [],
                    "targets": [],
                    "query": None,
                    "days": True,
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "expiring",
                    "items": [],
                    "targets": [],
                    "query": None,
                    "days": "7",
                    "reason": None,
                }
            ),
            json.dumps(
                {
                    "action": "stock",
                    "items": [],
                    "targets": [],
                    "query": 123,
                    "days": None,
                    "reason": None,
                }
            ),
        ],
    )
    def test_malformed_or_invalid_output_maps_to_unclear(self, raw):
        intent = parse_intent(raw)
        assert intent.action == "unclear"


class TestClassifyShoppingMessage:
    async def test_posts_through_post_chat_and_never_logs_user_text(self, caplog):
        secret_text = "lisää salainen_maito_123 ja leipää"
        model_reply = json.dumps(
            {
                "action": "add",
                "items": [
                    {"name": "maito", "amount": None, "unit": None},
                    {"name": "leipä", "amount": None, "unit": None},
                ],
                "targets": [],
                "reason": None,
            }
        )
        post_mock = AsyncMock(return_value=_ok_response(model_reply))

        with (
            caplog.at_level(logging.INFO, logger="app.telegram_bot.nl_router"),
            patch("app.telegram_bot.nl_router.post_chat", post_mock),
        ):
            intent = await classify_shopping_message(secret_text)

        assert intent.action == "add"
        assert [item.name for item in intent.items] == ["maito", "leipä"]
        post_mock.assert_awaited_once()
        _, kwargs = post_mock.call_args
        assert kwargs["budget"] == NL_TIMEOUT_SECONDS
        sent_payload = post_mock.call_args.args[1]
        assert sent_payload["model"] == settings.LLM_MODEL
        assert sent_payload["response_format"]["type"] == "json_schema"
        assert secret_text not in caplog.text

    @pytest.mark.parametrize(
        "exc",
        [
            LLMAuthError(
                "401",
                request=httpx.Request("POST", "http://llm/v1/chat/completions"),
                response=httpx.Response(401),
            ),
            httpx.ReadTimeout("timed out"),
            httpx.ConnectError("connection refused"),
            gpuqueue.GpuBusy("busy"),
        ],
    )
    async def test_transport_auth_and_queue_errors_raise_unavailable(self, exc):
        with (
            patch(
                "app.telegram_bot.nl_router.post_chat",
                AsyncMock(side_effect=exc),
            ),
            pytest.raises(NLClassifierUnavailable),
        ):
            await classify_shopping_message("mitä kauppalistalla on?")

    async def test_http_500_raises_unavailable(self):
        err_resp = httpx.Response(
            500,
            text="server error",
            request=httpx.Request("POST", "http://llm/v1/chat/completions"),
        )
        with (
            patch(
                "app.telegram_bot.nl_router.post_chat",
                AsyncMock(return_value=err_resp),
            ),
            pytest.raises(NLClassifierUnavailable),
        ):
            await classify_shopping_message("mitä kauppalistalla on?")

    async def test_stock_classification_does_not_log_query_or_user_text(self, caplog):
        secret_text = "onko meillä salainen_juusto_99?"
        model_reply = json.dumps(
            {
                "action": "stock",
                "items": [],
                "targets": [],
                "query": "salainen_juusto_99",
                "days": None,
                "reason": None,
            }
        )
        post_mock = AsyncMock(return_value=_ok_response(model_reply))

        with (
            caplog.at_level(logging.INFO, logger="app.telegram_bot.nl_router"),
            patch("app.telegram_bot.nl_router.post_chat", post_mock),
        ):
            intent = await classify_shopping_message(secret_text)

        assert intent == ShoppingIntent(action="stock", query="salainen_juusto_99")
        assert secret_text not in caplog.text
        assert "salainen_juusto_99" not in caplog.text

    async def test_missing_content_returns_unclear(self):
        empty_resp = httpx.Response(
            200,
            json={"choices": [{"message": {"content": ""}}]},
            request=httpx.Request("POST", "http://llm/v1/chat/completions"),
        )
        with patch(
            "app.telegram_bot.nl_router.post_chat",
            AsyncMock(return_value=empty_resp),
        ):
            intent = await classify_shopping_message("jotain")

        assert intent.action == "unclear"
