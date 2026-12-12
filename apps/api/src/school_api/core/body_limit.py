"""A ceiling on the size of every request body the API reads.

Neither uvicorn nor Starlette limits a body, and FastAPI reads a JSON body into memory whole
before validating it. Without this, anyone (no login needed: /auth/login, /public/leads and
/client-reports take JSON) could send a body of gigabytes and exhaust the API's memory.

Two ceilings:

- multipart/form-data (file uploads): the largest upload the settings allow, plus room for
  the form fields. Each upload route still checks its own, smaller limit per file.
- any other body (JSON, form posts): SCHOOL_API_MAX_BODY_KB.

A declared Content-Length above the ceiling is refused at once with 413, before anything is
read. A body without one (chunked) is counted as it streams and cut off with 413 when it passes
the ceiling. Webhooks keep their own, smaller limits in their handlers.
"""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from school_api.core.config import Settings
from school_api.core.context import get_correlation_id

MIB = 1024 * 1024
# Form fields and multipart boundaries around the files.
MULTIPART_OVERHEAD = 2 * MIB


class BodyTooLargeError(Exception):
    pass


def multipart_limit(settings: Settings) -> int:
    largest = max(
        settings.content_max_upload_mb,
        settings.assignment_max_upload_mb * settings.assignment_max_files,
        settings.ai_index_max_file_mb,
        settings.live_file_max_mb,
        settings.ai_media_max_mb,
    )
    return largest * MIB + MULTIPART_OVERHEAD


def _header(scope: Scope, name: bytes) -> bytes | None:
    for key, value in scope.get("headers", []):
        if key == name:
            return bytes(value)
    return None


async def _too_large(send: Send, limit: int) -> None:
    body = json.dumps(
        {
            "error": {
                "code": "payload_too_large",
                "message": "The request body is too large.",
                "details": {"max_bytes": limit},
                "correlation_id": get_correlation_id(),
            }
        }
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.default_limit = settings.api_max_body_kb * 1024
        self.multipart = multipart_limit(settings)

    def limit_for(self, scope: Scope) -> int:
        ctype = (_header(scope, b"content-type") or b"").split(b";")[0].strip().lower()
        return self.multipart if ctype == b"multipart/form-data" else self.default_limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self.limit_for(scope)
        declared = _header(scope, b"content-length")
        if declared is not None:
            try:
                size = int(declared)
            except ValueError:
                size = -1
            if size < 0 or size > limit:
                await _too_large(send, limit)
                return

        received = 0
        started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLargeError
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except BodyTooLargeError:
            if not started:
                await _too_large(send, limit)
