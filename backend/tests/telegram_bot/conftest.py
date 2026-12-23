"""Fakes shared by the Telegram bot tests."""

import shutil
from typing import Any

import anyio
import pytest


class FakeTelegram:
    """Records calls instead of talking to Telegram; serves files from a dict."""

    def __init__(self, files: dict[str, tuple[bytes, int]] | None = None):
        self.files = files or {}
        self.sent: list[tuple[int, str]] = []
        self.sent_markups: list[dict[str, Any] | None] = []
        self.edited: list[tuple[int, int, str]] = []
        self.edited_markups: list[dict[str, Any] | None] = []
        self.answered_callbacks: list[tuple[str, str | None]] = []
        self.downloads: list[str] = []
        self._next_message_id = 100

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> int:
        self.sent.append((chat_id, text))
        self.sent_markups.append(reply_markup)
        self._next_message_id += 1
        return self._next_message_id

    async def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        self.edited.append((chat_id, message_id, text))
        self.edited_markups.append(reply_markup)

    async def answer_callback_query(
        self, callback_query_id: str, text: str | None = None
    ) -> None:
        self.answered_callbacks.append((callback_query_id, text))

    async def get_file(self, file_id: str) -> dict:
        content, size = self.files[file_id]
        return {"file_path": f"path/{file_id}", "file_size": size}

    async def download_file(self, file_path: str) -> bytes:
        self.downloads.append(file_path)
        return self.files[file_path.removeprefix("path/")][0]


@pytest.fixture(autouse=True)
async def _clean_receipt_files():
    yield
    receipts_dir = anyio.Path("data/receipts")
    if await receipts_dir.exists():
        shutil.rmtree(str(receipts_dir))
