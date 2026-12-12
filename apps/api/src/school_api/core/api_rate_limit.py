"""A ceiling on requests per minute for the whole API, kept in Valkey.

Feature limits (login, MFA, AI, billing and the rest) stay where they are; this one stops a
single client from flooding every other endpoint. A request with a bearer token is counted
under a hash of the token, so one person's tabs share a budget and the token itself never
reaches Valkey; any other request is counted under the client address (uvicorn's
--proxy-headers puts the real one there behind the edge).

It fails open: if Valkey cannot be reached the request goes through and a warning is logged,
because the readiness check already takes the API out of rotation when Valkey is down and a
limiter outage should not become an outage of the whole API.
"""

import asyncio
import hashlib
import json
import logging
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.types import ASGIApp, Receive, Scope, Send

from school_api.core.config import Settings
from school_api.core.context import get_correlation_id

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
# Health probes, the metrics scrape and webhooks that are signed and deduplicated by their
# own handlers. A provider retrying a burst of events must not be turned away.
EXEMPT_PREFIXES = (
    f"{API_PREFIX}/platform/health/",
    f"{API_PREFIX}/live/webhooks/",
    f"{API_PREFIX}/billing/stripe/webhook",
)
WINDOW_SECONDS = 60


def client_key(scope: Scope) -> tuple[str, str]:
    """('token', hash) for a bearer request, else ('ip', address)."""
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            scheme, _, credentials = value.partition(b" ")
            if scheme.lower() == b"bearer" and credentials.strip():
                return "token", hashlib.sha256(credentials.strip()).hexdigest()[:32]
    client = scope.get("client")
    return "ip", client[0] if client else "unknown"


class ApiRateLimitMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings, redis: Redis | None = None) -> None:
        self.app = app
        self.per_token = settings.api_rate_limit_per_minute
        self.per_ip = settings.api_rate_limit_anonymous_per_minute
        self._redis = redis
        self._redis_url = settings.redis_url
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def redis(self) -> Redis:
        # An asyncio client belongs to the loop that made it; a server runs one loop, but a
        # test harness may start a new loop per client, so make a fresh client per loop.
        loop = asyncio.get_running_loop()
        if self._redis is None or (self._loop is not None and self._loop is not loop):
            self._redis = Redis.from_url(
                self._redis_url, socket_timeout=1, socket_connect_timeout=1
            )
            self._loop = loop
        return self._redis

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = str(scope.get("path", ""))
        if (
            scope["type"] != "http"
            or not path.startswith(API_PREFIX)
            or path.startswith(EXEMPT_PREFIXES)
        ):
            await self.app(scope, receive, send)
            return
        kind, ident = client_key(scope)
        limit = self.per_token if kind == "token" else self.per_ip
        if limit == 0:
            await self.app(scope, receive, send)
            return
        now = time.time()
        window = int(now // WINDOW_SECONDS)
        key = f"rl:api:{kind}:{ident}:{window}"
        try:
            pipe = self.redis.pipeline(transaction=True)
            pipe.incr(key)
            pipe.expire(key, WINDOW_SECONDS + 10, nx=True)
            count, _ = await pipe.execute()
        except (RedisError, OSError):
            logger.warning("api_rate_limiter_unavailable")
            await self.app(scope, receive, send)
            return
        if int(count) <= limit:
            await self.app(scope, receive, send)
            return
        if int(count) == limit + 1:
            logger.warning("api_rate_limited", extra={"scope": kind})
        retry_after = max(1, int((window + 1) * WINDOW_SECONDS - now))
        body = json.dumps(
            {
                "error": {
                    "code": "rate_limited",
                    "message": "Too many requests. Try again shortly.",
                    "details": None,
                    "correlation_id": get_correlation_id(),
                }
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"retry-after", str(retry_after).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
