"""The API-wide request ceiling (core/api_rate_limit.py), against real Valkey."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from school_api.core.config import get_settings
from school_api.core.redis import get_redis
from school_api.main import create_app

ME = "/api/v1/auth/me"


@pytest.fixture
def limited(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("SCHOOL_API_RATE_LIMIT_PER_MINUTE", "5")
    monkeypatch.setenv("SCHOOL_API_RATE_LIMIT_ANONYMOUS_PER_MINUTE", "3")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as c:
            yield c
    finally:
        get_settings.cache_clear()


def test_an_anonymous_client_is_turned_away_after_its_limit(limited: TestClient) -> None:
    for _ in range(3):
        assert limited.get(ME).status_code == 401
    r = limited.get(ME)
    assert r.status_code == 429
    assert 1 <= int(r.headers["retry-after"]) <= 60
    body = r.json()["error"]
    assert body["code"] == "rate_limited"
    # The outer middleware still runs: correlation id and security headers on the 429.
    assert body["correlation_id"] == r.headers["x-correlation-id"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_each_token_has_its_own_budget_apart_from_the_address(limited: TestClient) -> None:
    for _ in range(5):
        assert limited.get(ME, headers={"Authorization": "Bearer one"}).status_code == 401
    assert limited.get(ME, headers={"Authorization": "Bearer one"}).status_code == 429
    # Another token, and the address on its own, are counted apart.
    assert limited.get(ME, headers={"Authorization": "Bearer two"}).status_code == 401
    assert limited.get(ME).status_code == 401


def test_the_token_itself_never_reaches_valkey(limited: TestClient) -> None:
    secret = "a-very-recognisable-token-value"
    limited.get(ME, headers={"Authorization": f"Bearer {secret}"})
    keys = [k.decode() if isinstance(k, bytes) else k for k in get_redis().keys("rl:api:*")]
    assert keys
    assert not any(secret in k for k in keys)


def test_health_checks_and_paths_outside_the_api_are_exempt(limited: TestClient) -> None:
    for _ in range(10):
        assert limited.get("/api/v1/platform/health/live").status_code == 200
    for _ in range(10):
        assert limited.get("/metrics").status_code == 200  # open outside production
    assert limited.get(ME).status_code == 401


def test_signed_webhooks_are_exempt(limited: TestClient) -> None:
    for _ in range(6):
        # Rejected by the webhook's own signature check, never by the limiter.
        r = limited.post("/api/v1/live/webhooks/livekit", content=b"{}")
        assert r.status_code != 429


def test_it_fails_open_when_valkey_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCHOOL_API_RATE_LIMIT_ANONYMOUS_PER_MINUTE", "1")
    monkeypatch.setenv("SCHOOL_REDIS_URL", "redis://127.0.0.1:1/0")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as c:
            for _ in range(3):
                assert c.get("/api/v1/public/plans").status_code != 429
    finally:
        get_settings.cache_clear()


def test_a_zero_limit_turns_it_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCHOOL_API_RATE_LIMIT_ANONYMOUS_PER_MINUTE", "0")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as c:
            for _ in range(20):
                assert c.get(ME).status_code == 401
    finally:
        get_settings.cache_clear()
