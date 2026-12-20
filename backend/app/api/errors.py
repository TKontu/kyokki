"""Stable, machine-readable errors, for agents (AG2) and for the app's own screens (FI2).

An agent branches on ``detail.code``; ``message`` is for a person reading the log. Raised as
an ordinary ``HTTPException``, so the response is ``{"detail": {"code": ..., ...}}`` with no
app-level handler. Pydantic's 422s are left exactly as FastAPI writes them.

The other routes answer a plain-string ``detail`` that the CLI and the bot read, so it never
changes. Where the reason decides what the cook does next, ``coded_error`` names it beside
the ``detail``, in the ``X-Kyokki-Error-Code`` header, and the app shows its own text for it
(``errors`` in ``frontend/lib/i18n``). ``ErrorCode`` is the whole list.
"""

from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from fastapi import HTTPException, status

from app.services.gpuqueue import GpuQueueError, GpuQueueRefused

AgentErrorCode = Literal[
    "not_found", "ambiguous", "insufficient_stock", "invalid", "conflict"
]

STATUS_FOR: dict[str, int] = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "ambiguous": status.HTTP_409_CONFLICT,
    "insufficient_stock": status.HTTP_409_CONFLICT,
    "invalid": status.HTTP_400_BAD_REQUEST,
    "conflict": status.HTTP_409_CONFLICT,
}


def _json(value: Any) -> Any:
    """Decimals as JSON numbers (DEC-2), everything else as given."""
    if isinstance(value, Decimal):
        return float(value)
    return value


class AgentError(HTTPException):
    """An HTTP error whose ``detail`` is ``{code, message, candidates?, hint?, ...}``."""

    def __init__(
        self,
        code: AgentErrorCode,
        message: str,
        *,
        candidates: list[dict[str, Any]] | None = None,
        hint: str | None = None,
        **extra: Any,
    ) -> None:
        detail: dict[str, Any] = {"code": code, "message": message}
        if candidates is not None:
            detail["candidates"] = candidates
        if hint is not None:
            detail["hint"] = hint
        detail.update({key: _json(value) for key, value in extra.items()})
        super().__init__(status_code=STATUS_FOR[code], detail=detail)
        self.code = code


ERROR_CODE_HEADER = "X-Kyokki-Error-Code"


class ErrorCode(StrEnum):
    """Why a request was refused. Every member needs a text in the app's catalogues."""

    # Shared with ``AgentErrorCode``, and meaning the same
    NOT_FOUND = "not_found"
    INSUFFICIENT_STOCK = "insufficient_stock"

    ALREADY_EXISTS = "already_exists"
    STILL_IN_USE = "still_in_use"
    ITEM_DISCARDED = "item_discarded"
    UNDO_STALE = "undo_stale"

    PRODUCT_NOT_FOUND = "product_not_found"
    CATEGORY_REQUIRED = "category_required"
    NAME_TOO_LONG = "name_too_long"
    ICON_GENERATION_OFF = "icon_generation_off"
    EMOJI_ALREADY_SHOWN = "emoji_already_shown"
    EMOJI_NOT_PROPOSED = "emoji_not_proposed"

    UNSUPPORTED_FILE_TYPE = "unsupported_file_type"
    FILE_TOO_LARGE = "file_too_large"
    RECEIPT_DUPLICATE = "receipt_duplicate"
    RECEIPT_BEING_READ = "receipt_being_read"
    RECEIPT_ALREADY_READ = "receipt_already_read"
    RECEIPT_ALREADY_CONFIRMED = "receipt_already_confirmed"
    RECEIPT_NOT_REVIEWABLE = "receipt_not_reviewable"
    RECEIPT_CHANGED = "receipt_changed"

    HINT_TOO_LONG = "hint_too_long"
    MODEL_UNAVAILABLE = "model_unavailable"
    MODEL_TIMEOUT = "model_timeout"
    MODEL_ANSWER_UNUSABLE = "model_answer_unusable"
    GPU_BUSY = "gpu_busy"
    GPU_QUEUE_REFUSED = "gpu_queue_refused"


def coded_error(status_code: int, detail: Any, code: ErrorCode) -> HTTPException:
    """The error as it always was, with its code in the header."""
    return HTTPException(
        status_code=status_code, detail=detail, headers={ERROR_CODE_HEADER: code.value}
    )


def gpu_queue_error(exc: GpuQueueError) -> HTTPException:
    """The 503 for a model call the GPU queue did not let through (GQ1). Nothing was run."""
    if isinstance(exc, GpuQueueRefused):
        return coded_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"The GPU queue refused the request: {exc}",
            ErrorCode.GPU_QUEUE_REFUSED,
        )
    return coded_error(
        status.HTTP_503_SERVICE_UNAVAILABLE, str(exc), ErrorCode.GPU_BUSY
    )
