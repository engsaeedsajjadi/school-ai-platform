"""With the database down, the API answers 503 with Retry-After, never a 500 (core/errors.py)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from school_api.core.config import get_settings
from school_api.db.session import get_engine, get_sessionmaker
from school_api.main import create_app


def _clear() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.fixture
def no_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Nothing listens on port 1: every connection is refused, as when PostgreSQL is stopped.
    monkeypatch.setenv(
        "SCHOOL_DATABASE_URL", "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none"
    )
    _clear()
    try:
        with TestClient(create_app(), raise_server_exceptions=False) as c:
            yield c
    finally:
        _clear()


def test_a_request_that_needs_the_database_gets_503_not_500(no_database: TestClient) -> None:
    r = no_database.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": "long-enough-pass"}
    )
    assert r.status_code == 503
    assert r.headers["retry-after"] == "5"
    body = r.json()["error"]
    assert body["code"] == "service_unavailable"
    # Answered inside the request context: the client can quote the correlation id.
    assert body["correlation_id"] == r.headers["x-correlation-id"]


def test_readiness_reports_the_database(no_database: TestClient) -> None:
    r = no_database.get("/api/v1/platform/health/ready")
    assert r.status_code == 503
    assert r.json()["checks"]["database"] == "fail"
    assert no_database.get("/api/v1/platform/health/live").status_code == 200
