"""Admission control: how many requests one API process works on at once.

Under overload a process that accepts everything gets slower for everyone: the phase 13
stress test (docs/operations/PERFORMANCE.md) saw throughput fall from 270 to 150 requests a
second and requests wait 40 to 120 seconds once more arrived than the processes could serve,
because every request queued for a database connection and many then failed after the pool
timeout anyway.

This middleware lets at most `limit` requests per process do their work. A request that finds
no free place waits up to `wait_seconds` for one, then gets a quick 503 with Retry-After, so
the edge, the browser or the app can try again instead of hanging. The limit defaults to the
database pool size plus its overflow, since almost every endpoint needs a connection.

A place is held until the response starts: what is streamed after that (a file download) no
longer holds the database, so it does not keep others out. Health probes and signed webhooks
are never turned away.
"""

import asyncio
import json
import logging

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from school_api.core.api_rate_limit import API_PREFIX, EXEMPT_PREFIXES
from school_api.core.config import Settings
from school_api.core.context import get_correlation_id

logger = logging.getLogger(__name__)

RETRY_AFTER_SECONDS = 2


class AdmissionMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.limit = settings.api_max_in_flight or (
            settings.db_pool_size + settings.db_max_overflow
        )
        self.wait_seconds = settings.api_admission_wait_seconds
        self._slots: asyncio.Semaphore | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def slots(self) -> asyncio.Semaphore:
        # A semaphore belongs to one event loop; a test harness may start several.
        loop = asyncio.get_running_loop()
        if self._slots is None or self._loop is not loop:
            self._slots = asyncio.Semaphore(self.limit)
            self._loop = loop
        return self._slots

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = str(scope.get("path", ""))
        if (
            scope["type"] != "http"
            or not path.startswith(API_PREFIX)
            or path.startswith(EXEMPT_PREFIXES)
        ):
            await self.app(scope, receive, send)
            return
        slots = self.slots
        try:
            await asyncio.wait_for(slots.acquire(), timeout=self.wait_seconds)
        except TimeoutError:
            logger.warning("api_admission_refused", extra={"limit": self.limit})
            await _busy(send)
            return
        held = True

        def release() -> None:
            nonlocal held
            if held:
                held = False
                slots.release()

        async def sending(message: Message) -> None:
            if message["type"] == "http.response.start":
                release()
            await send(message)

        try:
            await self.app(scope, receive, sending)
        finally:
            release()


async def _busy(send: Send) -> None:
    body = json.dumps(
        {
            "error": {
                "code": "service_busy",
                "message": "The service is busy. Try again shortly.",
                "details": None,
                "correlation_id": get_correlation_id(),
            }
        }
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 503,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"retry-after", str(RETRY_AFTER_SECONDS).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
