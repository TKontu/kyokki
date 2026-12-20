"""A gpuqueue broker and the GPU services behind it, inside the test process (GQ1).

`FakeBroker` answers the part of the broker's API that `app/services/gpuqueue.py` uses, as its
source (`gpuqueue/server.py`) does. `FakeGpuHost` stands in for every real HTTP connection the
code under test opens - the model gateway, MinerU, ComfyUI - and notes, for each request, which
claims were under a granted lease at that moment.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

REAL_KEY = "the-real-api-key"


@dataclass
class FakeBroker(httpx.AsyncBaseTransport):
    grant: bool = True  # grant new and waiting leases at once
    down: bool = False
    refuse: str | None = None
    refuse_beats: str | None = None  # answer every heartbeat with this 400
    model: str | None = None  # the id the lease names; None: the claimed one
    loads: dict[str, Any] = field(default_factory=lambda: {"loaded": True})
    predicted_start: float | None = None
    wait_scale: float = 0.001  # a 10 s long poll takes 10 ms
    leases: dict[str, dict[str, Any]] = field(default_factory=dict)
    calls: list[tuple[str, str, Any]] = field(default_factory=list)
    waits: list[float] = field(default_factory=list)  # the long polls, in seconds
    on_wait: Callable[[], None] | None = None

    # -- what the tests look at
    def states(self) -> list[str]:
        return [lease["state"] for lease in self.leases.values()]

    def granted_claims(self) -> list[str]:
        return [
            claim
            for lease in self.leases.values()
            if lease["state"] == "granted"
            for claim in lease["claims"]
        ]

    def nothing_left(self) -> bool:
        return not {"queued", "granted"} & set(self.states())

    def sent(self, method: str, suffix: str = "") -> list[Any]:
        return [b for m, p, b in self.calls if m == method and p.endswith(suffix)]

    def holders(self) -> list[dict[str, Any]]:
        return [body["holder"] for body in self.sent("POST", "/leases")]

    def passes(self) -> list[str]:
        return [lease["pass"] for lease in self.leases.values()]

    # -- what the tests make happen
    def end(self, state: str = "expired") -> None:
        for lease in self.leases.values():
            if lease["state"] in ("queued", "granted"):
                lease["state"] = state

    def forget(self) -> None:
        self.leases.clear()

    # -- the API
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body))
        if self.down:
            raise httpx.ConnectError("no route to the broker", request=request)
        parts = request.url.path.strip("/").split("/")
        if request.method == "POST" and parts == ["leases"]:
            return self._create(body)
        lease = self.leases.get(parts[1]) if len(parts) > 1 else None
        if lease is None:
            return httpx.Response(404, json={"error": "no such lease"})
        if parts[2:] == ["heartbeat"] and self.refuse_beats is not None:
            return httpx.Response(400, json={"error": self.refuse_beats})
        if parts[2:] == ["wait"]:
            self.waits.append(float(request.url.params["timeout"]))
            await self._wait(lease, self.waits[-1])
        elif request.method == "DELETE":
            if lease["state"] == "queued":
                lease["state"] = "cancelled"
            elif lease["state"] == "granted":
                lease["state"] = "released"
        if lease["id"] not in self.leases:
            return httpx.Response(404, json={"error": "no such lease"})
        return httpx.Response(200, json=self._view(lease))

    def _create(self, body: dict[str, Any]) -> httpx.Response:
        if self.refuse is not None:
            return httpx.Response(400, json={"error": self.refuse})
        number = len(self.leases) + 1
        lease = {
            "id": f"lease{number}",
            "pass": f"gqp_secret{number}",
            "state": "granted" if self.grant else "queued",
            "claims": body["claims"],
        }
        self.leases[lease["id"]] = lease
        return httpx.Response(201, json={**self._view(lease), "pass": lease["pass"]})

    async def _wait(self, lease: dict[str, Any], seconds: float) -> None:
        if self.on_wait is not None:
            self.on_wait()
        if lease["state"] == "queued" and not self.grant:
            await asyncio.sleep(min(seconds, 120) * self.wait_scale)
        if lease["state"] == "queued" and self.grant:
            lease["state"] = "granted"

    def _view(self, lease: dict[str, Any]) -> dict[str, Any]:
        granted = lease["state"] == "granted"
        models = [c[4:] for c in lease["claims"] if c.startswith("llm=")]
        names = {"mineru": "a2.mineru", "comfyui.a2000": "a4.comfyui"}
        return {
            "id": lease["id"],
            "state": lease["state"],
            "claims": lease["claims"],
            "predicted_start": None if granted else self.predicted_start,
            "models": [self.model or m for m in models] if granted else [],
            "model_loads": [
                {
                    "model": names.get(c, c.removeprefix("llm=")),
                    **self.loads.get(c, self.loads),
                }
                for c in lease["claims"]
            ],
        }


@dataclass
class Seen:
    """One request that reached a GPU service."""

    path: str
    claims: list[str]  # granted at that moment
    key: str | None
    model: str | None
    read_timeout: float | None


@dataclass
class FakeGpuHost:
    broker: FakeBroker | None = None
    seen: list[Seen] = field(default_factory=list)
    answer: str = "{}"  # the model's message content
    # Consulted first; None: the ordinary answer
    special: Callable[[httpx.Request], httpx.Response | None] | None = None
    delay: float = 0.0

    async def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body: dict[str, Any] = {}
        if path.endswith("/chat/completions") or path == "/prompt":
            body = json.loads(request.content)
        self.seen.append(
            Seen(
                path=path,
                claims=self.broker.granted_claims() if self.broker else [],
                key=request.headers.get("authorization"),
                model=body.get("model"),
                read_timeout=request.extensions["timeout"]["read"],
            )
        )
        if self.delay:
            await asyncio.sleep(self.delay)
        special = self.special(request) if self.special else None
        if special is not None:
            return special
        if path.endswith("/chat/completions"):
            message = {"message": {"content": self.answer}, "finish_reason": "stop"}
            return httpx.Response(200, json={"choices": [message]}, request=request)
        if path == "/file_parse":
            results = {"receipt": {"md_content": "MAITO 1,49"}}
            return httpx.Response(200, json={"results": results}, request=request)
        if path == "/prompt":
            return httpx.Response(200, json={"prompt_id": "p1"}, request=request)
        if path.startswith("/history/"):
            image = {"filename": "icon.png", "subfolder": "", "type": "output"}
            entry = {
                "status": {"completed": True},
                "outputs": {"1": {"images": [image]}},
            }
            return httpx.Response(200, json={"p1": entry}, request=request)
        if path == "/view":
            return httpx.Response(200, content=b"png", request=request)
        return httpx.Response(200, json={}, request=request)


async def until(happened: Callable[[], Any], seconds: float = 5.0) -> None:
    """Wait for something another task does; fail the test when it never happens."""
    async with asyncio.timeout(seconds):
        while not happened():  # noqa: ASYNC110 - it watches plain attributes
            await asyncio.sleep(0.001)
