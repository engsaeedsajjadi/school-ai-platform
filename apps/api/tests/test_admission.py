"""Admission control (core/admission.py): a bounded number of requests per process."""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

import httpx2 as httpx
from starlette.types import Receive, Scope, Send

from school_api.core.admission import AdmissionMiddleware
from school_api.core.api_rate_limit import ApiRateLimitMiddleware
from school_api.core.config import Settings, get_settings
from school_api.main import create_app

API = "/api/v1/things"


def _settings(limit: int, wait: float) -> Settings:
    return get_settings().model_copy(
        update={"api_max_in_flight": limit, "api_admission_wait_seconds": wait}
    )


def _slow_app(gate: asyncio.Event, started: list[str]) -> Callable[..., Awaitable[None]]:
    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        started.append(scope["path"])
        await gate.wait()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    return app


def _client(app: Callable[..., Awaitable[None]]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


def test_requests_past_the_limit_wait_then_get_a_quick_503() -> None:
    async def run() -> None:
        gate = asyncio.Event()
        started: list[str] = []
        mw = AdmissionMiddleware(_slow_app(gate, started), _settings(limit=2, wait=0.2))
        async with _client(mw) as c:
            first = [asyncio.create_task(c.get(API)) for _ in range(2)]
            await asyncio.sleep(0.05)
            refused = await c.get(API)  # no place frees within the wait
            assert refused.status_code == 503
            assert refused.headers["retry-after"] == "2"
            assert refused.json()["error"]["code"] == "service_busy"
            assert len(started) == 2  # the refused one never reached the app
            gate.set()
            assert [r.status_code for r in await asyncio.gather(*first)] == [200, 200]
            # Places are given back: the next ones go straight through.
            assert (await c.get(API)).status_code == 200

    asyncio.run(run())


def test_a_waiting_request_takes_a_place_as_soon_as_one_frees() -> None:
    async def run() -> None:
        gate = asyncio.Event()
        started: list[str] = []
        mw = AdmissionMiddleware(_slow_app(gate, started), _settings(limit=1, wait=2))
        async with _client(mw) as c:
            first = asyncio.create_task(c.get(API))
            await asyncio.sleep(0.05)
            second = asyncio.create_task(c.get(API))
            await asyncio.sleep(0.05)
            assert len(started) == 1
            gate.set()
            assert (await first).status_code == 200
            assert (await second).status_code == 200

    asyncio.run(run())


def test_a_streamed_body_does_not_hold_a_place_after_the_response_starts() -> None:
    async def run() -> None:
        finish = asyncio.Event()

        async def streaming(scope: Scope, receive: Receive, send: Send) -> None:
            await send({"type": "http.response.start", "status": 200, "headers": []})
            if scope["path"].endswith("/download"):
                await send({"type": "http.response.body", "body": b"a", "more_body": True})
                await finish.wait()
            await send({"type": "http.response.body", "body": b"z"})

        mw = AdmissionMiddleware(streaming, _settings(limit=1, wait=0.2))
        async with _client(mw) as c:
            download = asyncio.create_task(c.get(f"{API}/download"))
            await asyncio.sleep(0.05)
            assert (await c.get(API)).status_code == 200
            finish.set()
            assert (await download).content == b"az"

    asyncio.run(run())


def test_a_failing_request_gives_its_place_back() -> None:
    async def run() -> None:
        async def broken(scope: Scope, receive: Receive, send: Send) -> None:
            raise RuntimeError("boom")

        mw = AdmissionMiddleware(broken, _settings(limit=1, wait=0.1))
        for _ in range(3):
            with contextlib.suppress(RuntimeError):
                await mw({"type": "http", "path": API}, _no_body, _discard)
        assert not mw.slots.locked()

    asyncio.run(run())


def test_health_probes_webhooks_and_paths_outside_the_api_are_never_turned_away() -> None:
    async def run() -> None:
        gate = asyncio.Event()
        started: list[str] = []
        mw = AdmissionMiddleware(_slow_app(gate, started), _settings(limit=1, wait=0.05))
        async with _client(mw) as c:
            held = asyncio.create_task(c.get(API))
            await asyncio.sleep(0.05)
            others = [
                asyncio.create_task(c.get(p))
                for p in (
                    "/api/v1/platform/health/live",
                    "/api/v1/live/webhooks/livekit",
                    "/api/v1/billing/stripe/webhook",
                    "/metrics",
                )
            ]
            await asyncio.sleep(0.1)
            assert len(started) == 5  # every exempt one reached the app at once
            gate.set()
            assert all(r.status_code == 200 for r in await asyncio.gather(held, *others))

    asyncio.run(run())


def test_the_default_limit_is_the_database_pool_and_it_runs_inside_the_rate_limit() -> None:
    s = get_settings()
    mw = AdmissionMiddleware(_discard, s.model_copy(update={"api_max_in_flight": 0}))
    assert mw.limit == s.db_pool_size + s.db_max_overflow
    app = create_app()
    order: list[object] = [m.cls for m in app.user_middleware]
    # Starlette lists the outermost first.
    assert order.index(ApiRateLimitMiddleware) < order.index(AdmissionMiddleware)


async def _no_body() -> dict[str, object]:
    return {"type": "http.request", "body": b""}


async def _discard(*_: object) -> None:
    return None
